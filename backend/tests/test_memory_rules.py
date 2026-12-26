import pytest

from app.memory.rules import MAX_CONTENT, MemoryRuleError, check_kind, clean_content


def test_clean_trims_and_normalises():
    assert clean_content("  Reply  in   Urdu \r\n\r\n\r\n\r\nplease  ") == "Reply in Urdu\n\nplease"


def test_control_and_bidi_characters_removed():
    assert clean_content("a\x00b\u202ec\u2066d\x7f") == "abcd"


@pytest.mark.parametrize("bad", [None, 5, [], "", "   ", "\x00\x01", "\u202e"])
def test_empty_or_wrong_type_rejected(bad):
    with pytest.raises(MemoryRuleError) as e:
        clean_content(bad)
    assert e.value.code == "MEMORY_INVALID"


def test_length_limit_counts_after_cleaning():
    assert clean_content("x" * MAX_CONTENT) == "x" * MAX_CONTENT
    with pytest.raises(MemoryRuleError) as e:
        clean_content("x" * (MAX_CONTENT + 1))
    assert e.value.code == "MEMORY_TOO_LONG"
    assert len(clean_content("a" + "\x00" * 100 + "b" * (MAX_CONTENT - 1))) == MAX_CONTENT


def test_html_is_kept_as_plain_text_not_stripped():
    assert clean_content("<b>hi</b> & <script>") == "<b>hi</b> & <script>"


def test_kind_must_be_known():
    assert check_kind("note") == "note" and check_kind("preference") == "preference"
    for bad in ("", "Note", None, "task", 3):
        with pytest.raises(MemoryRuleError):
            check_kind(bad)
