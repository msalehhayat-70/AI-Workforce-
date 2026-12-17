"""CSV attach ke pure hisse: safe naam, safe parhai, file-aware planning, handler. DB/FastAPI wala hissa Postgres harness mein."""
import pytest

from app.agents.analyst import DataAnalystAgent
from app.data.disk import BadFileName, FileUnavailable, clean_filename, safe_read
from app.llm.gateway import LLMGateway
from app.llm.models import LLMRequest
from app.llm.pricing import PriceTable
from app.llm.providers.fake import FakeProvider
from app.manager.handler import make_manager_handler
from app.manager.planner import PlanError, Planner
from app.manager.plan import PlanStep
from app.manager.rules import rule_based_plan
from tests.test_manager_handler import Store
from tests.test_manager_planner import Scripted, Store as UsageStore

from tests.test_worker_runner import FakeQueue, claim, worker


# ---- naam
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("sales.csv", "sales.csv"),
        ("Sales Q1 (final).CSV", "Sales Q1 (final).csv"),
        ("../../etc/passwd.csv", "passwd.csv"),
        ("C:\\Users\\a\\data.csv", "data.csv"),
        ("  my<>file|name?.csv ", "myfilename.csv"),
        ("...hidden.csv", "hidden.csv"),
    ],
)
def test_clean_filename(raw, expected):
    assert clean_filename(raw) == expected


@pytest.mark.parametrize("raw", [".csv", "data.xlsx", "data.csv.exe", "data", "", "notes.txt"])
def test_only_csv_names_pass(raw):
    with pytest.raises(BadFileName):
        clean_filename(raw)


def test_very_long_name_is_cut_but_stays_csv():
    out = clean_filename("a" * 500 + ".csv")
    assert out.endswith(".csv") and len(out) <= 80


# ---- disk
def test_safe_read_reads_inside(tmp_path):
    (tmp_path / "a.csv").write_bytes(b"x,y\n1,2\n")
    assert safe_read(tmp_path, "a.csv") == b"x,y\n1,2\n"


@pytest.mark.parametrize("rel", ["../secret.csv", "/etc/passwd", "sub/../../x.csv"])
def test_safe_read_refuses_escape(tmp_path, rel):
    (tmp_path.parent / "secret.csv").write_bytes(b"top")
    with pytest.raises(FileUnavailable):
        safe_read(tmp_path, rel)


def test_safe_read_refuses_symlink_out(tmp_path):
    outside = tmp_path.parent / "outside.csv"
    outside.write_bytes(b"x")
    root = tmp_path / "up"
    root.mkdir()
    (root / "l.csv").symlink_to(outside)
    with pytest.raises(FileUnavailable):
        safe_read(root, "l.csv")


def test_safe_read_missing_and_too_big(tmp_path):
    with pytest.raises(FileUnavailable):
        safe_read(tmp_path, "nope.csv")
    (tmp_path / "big.csv").write_bytes(b"0" * 50)
    with pytest.raises(FileUnavailable):
        safe_read(tmp_path, "big.csv", max_bytes=10)


def test_file_unavailable_is_an_oserror_so_the_analyst_handles_it():
    assert issubclass(FileUnavailable, OSError)


# ---- rules
def agents(plan):
    return [s.agent for s in plan.steps]


def test_attached_file_forces_an_analyst_step():
    p = rule_based_plan("Write a short note for my boss about last month", has_data_file=True)
    assert "data_analyst" in agents(p) and "content" in agents(p)
    ids = {s.agent: s.id for s in p.steps}
    content = next(s for s in p.steps if s.agent == "content")
    assert ids["data_analyst"] in content.depends_on  # writer analysis ka intezar karta hai


def test_without_a_file_nothing_changes():
    q = "Write a short note for my boss about last month"
    assert agents(rule_based_plan(q)) == agents(rule_based_plan(q, has_data_file=False))
    assert "data_analyst" not in agents(rule_based_plan(q))


def test_analyst_not_duplicated_when_already_chosen():
    p = rule_based_plan("Analyse the data and write a report", has_data_file=True)
    assert agents(p).count("data_analyst") == 1


# ---- planner
def make_gateway(replies):
    p = Scripted(replies)
    return Planner(LLMGateway(p, UsageStore(), PriceTable(), default_model="fake-1", sleep=lambda s: None)), p


PLAN_NO_ANALYST = '{"goal":"Summarise the numbers","deliverable":"d","success_criteria":["c"],"steps":[{"id":"s1","agent":"research","instruction":"Do the work for this step","depends_on":[],"expected_output":"Findings"}]}'
PLAN_WITH = '{"goal":"Summarise the numbers","deliverable":"d","success_criteria":["c"],"steps":[{"id":"s1","agent":"data_analyst","instruction":"Do the work for this step","depends_on":[],"expected_output":"Findings"}]}'


def test_llm_plan_without_analyst_is_repaired_when_file_attached():
    planner, prov = make_gateway([PLAN_NO_ANALYST, PLAN_WITH])
    plan = planner.plan("Summarise my numbers please", task_id="t", has_data_file=True)
    assert [s.agent for s in plan.steps] == ["data_analyst"]
    assert "CSV" in prov.calls[0][0].messages[0].content and "data_analyst" in prov.calls[1][0].messages[-1].content


def test_llm_plan_keeps_ignoring_the_file_then_fails():
    planner, _ = make_gateway([PLAN_NO_ANALYST, PLAN_NO_ANALYST])
    planner.max_repairs = 1
    with pytest.raises(PlanError):
        planner.plan("Summarise my numbers please", task_id="t", has_data_file=True)


def test_prompt_has_no_file_note_without_a_file():
    planner, prov = make_gateway([PLAN_NO_ANALYST])
    planner.plan("Research the solar market", task_id="t")
    assert "CSV" not in prov.calls[0][0].messages[0].content


# ---- handler
class Planner_:
    def __init__(self):
        self.calls = []

    def plan(self, request, *, task_id, has_data_file=False):
        self.calls.append(has_data_file)
        return rule_based_plan(request, has_data_file=has_data_file)


class OldPlanner:
    """Purana planner jis ke plan() mein has_data_file nahi: bina file ke chalna chahiye."""

    def plan(self, request, *, task_id):
        return rule_based_plan(request)


class Files:
    def __init__(self, f):
        self.f = f

    def for_task(self, task_id):
        return self.f


def test_handler_passes_flag_only_when_a_file_exists():
    p = Planner_()
    worker(FakeQueue([claim()]), make_manager_handler(p, Store(), files=Files(object()))).run_once()
    worker(FakeQueue([claim()]), make_manager_handler(p, Store(), files=Files(None))).run_once()
    worker(FakeQueue([claim()]), make_manager_handler(p, Store())).run_once()
    assert p.calls == [True, False, False]


def test_old_planner_still_works_without_a_file():
    q = FakeQueue([claim()])
    worker(q, make_manager_handler(OldPlanner(), Store(), files=Files(None))).run_once()
    assert q.log[-1][0] == "complete"
