import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.delivery.message import validate_email

TaskStatus = Literal[
    "queued", "planning", "waiting_input", "running", "waiting_approval",
    "needs_review", "completed", "failed", "cancelled",
]  # fmt: skip

TERMINAL_STATUSES = ("completed", "failed", "cancelled")
TITLE_MAX = 120


def derive_title(request: str) -> str:
    """Title na diya ho to request ki pehli line se banao (ek line, TITLE_MAX tak)."""
    first = " ".join(request.split())
    return first if len(first) <= TITLE_MAX else first[: TITLE_MAX - 1].rstrip() + "…"


class DeliverySpec(BaseModel):
    """Task khatam hone par natija kahan bhejna hai. Bhejna sirf user ke approve karne ke baad hota hai."""

    channel: Literal["email", "webhook"]
    to: str | None = None  # email ke liye lazmi; webhook ka URL server config se aata hai, user se nahi

    @model_validator(mode="after")
    def _check(self) -> "DeliverySpec":
        if self.channel == "email":
            self.to = validate_email(self.to or "")
        elif self.to:
            raise ValueError("A webhook does not take a recipient.")
        return self


class RetryRequest(BaseModel):
    """Failed task dobara chalane ke liye. `budget_usd`: budget khatam hone se fail hua ho to naya (barha hua) budget. Ghatane ka asar nahi hota."""

    budget_usd: Decimal | None = Field(default=None, gt=0, le=20, max_digits=10, decimal_places=4)


class TaskCreate(BaseModel):
    file_id: uuid.UUID | None = None  # pehle POST /files se upload ki hui CSV (apni, aur kisi task se juri na ho)
    request: str = Field(min_length=10, max_length=5000)
    title: str | None = Field(default=None, max_length=TITLE_MAX)
    budget_usd: Decimal = Field(default=Decimal("0.50"), gt=0, le=20, max_digits=10, decimal_places=4)
    delivery: DeliverySpec | None = None  # optional: natija approve hone ke baad email/webhook se bhejna

    @field_validator("request")
    @classmethod
    def clean_request(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("request kam az kam 10 characters ki honi chahiye")
        return v

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str | None) -> str | None:
        v = " ".join(v.split()) if v else None
        return v or None

    @model_validator(mode="after")
    def fill_title(self) -> "TaskCreate":
        if self.title is None:
            self.title = derive_title(self.request)
        return self


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    request: str
    status: TaskStatus
    budget_usd: float
    created_at: datetime
    completed_at: datetime | None = None
    delivery: dict[str, Any] | None = None


class StepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_key: str
    agent: str
    instruction: str
    status: str
    depends_on: list[Any]
    output: dict[str, Any] | None = None  # agent ka natija (research: summary, findings, sources); sirf task ke malik ko dikhta hai
    error: str | None = None  # failed/skipped step ki saaf wajah


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    message: str
    created_at: datetime
    step_id: uuid.UUID | None = None  # step ka event ho to; frontend ki timeline isi se step jodti hai


class EventList(BaseModel):
    items: list[EventOut]


class UsageOut(BaseModel):
    """Is task ki AI calls ka hisaab (llm_usage se)."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class FileRef(BaseModel):
    """Task se juri file ka chhota naqsha (path kabhi bahar nahi jata)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    size_bytes: int


class ColumnOut(BaseModel):
    name: str
    type: str


class FileUploaded(FileRef):
    rows: int
    columns: list[ColumnOut]


class FileCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=2_100_000)  # asli hadd service mein bytes mein check hoti hai


class TaskDetail(TaskOut):
    file: FileRef | None = None
    plan: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    steps: list[StepOut] = []
    usage: UsageOut = UsageOut()


class TaskList(BaseModel):
    items: list[TaskOut]
    total: int
    page: int
    page_size: int
