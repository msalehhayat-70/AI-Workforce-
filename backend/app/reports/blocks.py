"""Report ka neutral dhancha: build.py ise banata hai, pdf.py aur word.py ise draw karte hain. Yahan koi I/O ya library nahi.

English-only policy bhi yahin hai, taake PDF aur Word dono mein bilkul ek jaisa text aaye:
- to_english / english_text: aam text. Accents saada harf bante hain (cafe), doosri scripts hat jati hain.
- code_text: source code. Kuch hataya nahi jata; jo character font mein nahi wo \\uXXXX escape ban jata hai.
- english_doc: dono renderers draw karne se pehle ise chalate hain (aakhri hifazat).
Ye file jaan boojh kar sirf ASCII hai (\\u escapes), taake galat encoding mein khulne par bhi kharab na ho."""
import re
import unicodedata
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Union

MAX_TEXT = 20_000  # ek paragraph/cell ki hadd
MAX_CODE_LINES = 250
MAX_TABLE_ROWS = 30
MAX_BLOCKS = 600
MAX_TOTAL_CHARS = 400_000

# XML 1.0 mein na-jaiz characters (Word file toot jati hai) + bidi override (text ulta dikhane ka dhoka) + BOM
_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\u202a-\u202e\u2066-\u2069\ufeff\ufffe\uffff]")


def clean_text(value: object, limit: int = MAX_TEXT, *, keep_newlines: bool = True, strip: str | None = None) -> str:
    s = value if isinstance(value, str) else ("" if value is None else str(value))
    s = _BAD.sub("", s.replace("\r\n", "\n").replace("\r", "\n"))
    if not keep_newlines:
        s = " ".join(s.split())
    s = s.strip(strip)
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "\u2026"


# --- English-only text -------------------------------------------------------------------------------------------------
# ASCII ke ilawa ye symbols rehte hain. Sab cp1252 mein hain, is liye PDF ke built-in fonts (Helvetica, Courier) inhe dikha sakte hain.
_SYMBOLS = (
    "\u20ac\u00a3\u00a5\u00a2\u00a9\u00ae\u2122\u00b0\u00b1\u00d7\u00f7\u00b5\u00a7\u00b6\u00ac\u00bc\u00bd\u00be\u00b9\u00b2\u00b3"  # currency, legal, math
    "\u00b7\u2022\u2026\u2013\u2014\u2018\u2019\u201c\u201d\u201a\u201e\u00ab\u00bb\u2039\u203a\u2020\u2021\u2030"  # punctuation
)
_OTHER = re.compile(f"[^\t\n\x20-\x7e{_SYMBOLS}]")
_GONE = "\x00"  # hataye gaye text ki jagah ka aarzi nishan; _BAD asli NUL pehle hi hata deta hai
_DECOR = "\x01"  # emoji/sajawat ki jagah: aas paas ki punctuation asli jumle ki hai, bachi rehti hai

_MAP = {
    # Latin harf jo NFKD se nahi toot-te
    "\u00df": "ss", "\u1e9e": "SS", "\u00e6": "ae", "\u00c6": "AE", "\u0153": "oe", "\u0152": "OE", "\u00f8": "o", "\u00d8": "O",
    "\u0142": "l", "\u0141": "L", "\u0111": "d", "\u0110": "D", "\u00f0": "d", "\u00d0": "D", "\u00fe": "th", "\u00de": "Th",
    "\u0131": "i", "\u0127": "h", "\u0126": "H", "\u014b": "ng", "\u014a": "Ng", "\u0259": "e", "\u018f": "E",
    # dashes, quotes, punctuation
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-", "\u2015": "\u2014", "\u2032": "'", "\u2033": '"', "\u02bc": "'", "\u02bb": "'", "\u201b": "'",
    "\u2044": "/", "\u2215": "/", "\u3002": ".", "\u3001": ",", "\u060c": ",", "\u061b": ";", "\u061f": "?", "\u06d4": ".", "\u0964": ".",
    "\u066a": "%", "\u066b": ".", "\u066c": ",", "\u3010": "[", "\u3011": "]", "\u300c": "\u201c", "\u300d": "\u201d", "\u300a": "\u201c", "\u300b": "\u201d",
    "\u00a1": "", "\u00bf": "",
    # math aur arrows: chup chaap hatane se matlab ulta ho sakta hai, is liye ASCII shakl
    "\u2264": "<=", "\u2265": ">=", "\u2260": "!=", "\u2248": "~", "\u2261": "==", "\u2192": "->", "\u2190": "<-", "\u2194": "<->", "\u21d2": "=>", "\u21d4": "<=>",
}
# Lafz ban-ne wale symbols: saath harf ya hindsa ho to beech mein space
_WORDS = {
    "\u221e": "infinity", "\u221a": "sqrt", "\u2211": "sum", "\u2191": "up", "\u2193": "down",
    "\u2713": "[yes]", "\u2714": "[yes]", "\u2705": "[yes]", "\u2717": "[no]", "\u2718": "[no]", "\u274c": "[no]",
    "\u20b9": "INR", "\u20a9": "KRW", "\u20bd": "RUB", "\u20ba": "TRY", "\u20a6": "NGN", "\u20ab": "VND", "\u20b4": "UAH", "\u20aa": "ILS", "\u20b1": "PHP", "\u20bf": "BTC",
}
# Akela Greek harf English mein symbol hai (beta = 0.5); Greek lafz nahi
_GREEK = {
    "\u03b1": "alpha", "\u03b2": "beta", "\u03b3": "gamma", "\u03b4": "delta", "\u03b5": "epsilon", "\u03b8": "theta", "\u03bb": "lambda", "\u03bc": "\u00b5",
    "\u03c0": "pi", "\u03c1": "rho", "\u03c3": "sigma", "\u03c4": "tau", "\u03c6": "phi", "\u03c7": "chi", "\u03c8": "psi", "\u03c9": "omega",
    "\u0394": "Delta", "\u03a3": "Sigma", "\u03a6": "Phi", "\u03a8": "Psi", "\u03a9": "Omega", "\u0398": "Theta", "\u039b": "Lambda", "\u0393": "Gamma",
}
_GREEK_WORD = re.compile("[\u0370-\u03ff\u1f00-\u1fff]{2}")
_WORD_RE = re.compile("[" + "".join(_WORDS) + "]")
_GREEK_RE = re.compile("[" + "".join(_GREEK) + "]")
_URL = re.compile(r"https?://[^\s<>\"]+")
_SUPER = re.compile("[\u00b9\u00b2\u00b3\u2070\u2071\u2074-\u207f]+")
_FRACTION = re.compile("(?<=[0-9])(?=[\u2150-\u215e\u2189])")

# _GONE ke aas paas ki safai (sirf wahan jahan kuch hataya gaya ho)
_P = r",.;:!?\u2013\u2014\u2026\-"
_GONE_RUN = re.compile(f"\x00(?:[ \t\x01{_P}'\"\u2018\u2019\u201c\u201d]*\x00)+")
_GONE_QUOTED = re.compile("([\"'])\x00[,.;:!?]*\\1|[\u201c\u2018\u00ab]\x00[,.;:!?]*[\u201d\u2019\u00bb]")
_GONE_BRACKETED = re.compile(f"[(\\[{{][ \t]*[\x00\x01][ \t\x01{_P}]*[)\\]}}]")
_GONE_COMMA = re.compile("[,;][ \t]*\x00(?=[ \t]*(?:[.!?;:]|$))", re.M)
_GONE_PUNCT = re.compile(f"(^|[.!?:;,])[ \t]*\x00[ \t]*[{_P}]+(?=\\s|$)", re.M)
_GONE_GAP = re.compile("[ \t]*[\x00\x01][ \t\x00\x01]*")


@lru_cache(maxsize=4096)
def _fold(ch: str) -> str:
    """Ek ghair-ASCII character ki English shakl; na ho to _GONE."""
    if ch in _MAP:
        return _MAP[ch]
    if not _OTHER.match(ch):
        return ch
    cat = unicodedata.category(ch)
    if cat == "Zs":
        return " "
    if cat in ("Zl", "Zp") or ch == "\x85":
        return "\n"
    if cat[0] == "M" or cat in ("Cc", "Cf"):
        return ""  # accent ka nishan, zero-width, soft hyphen
    digit = unicodedata.decimal(ch, None)
    if digit is not None:
        return str(digit)
    parts = unicodedata.normalize("NFKD", ch)
    return _GONE if parts == ch else "".join(_fold(c) for c in parts)


def _is_text(ch: str) -> bool:
    """Harf, hindsa, math ya currency: iska hatna bataya jana chahiye. Emoji aur sajawat nahi."""
    cat = unicodedata.category(ch)
    return cat[0] in "LN" or cat in ("Sm", "Sc")


def _spaced(m: "re.Match[str]", word: str) -> str:
    before, after = m.string[m.start() - 1: m.start()], m.string[m.end(): m.end() + 1]
    return (" " if before.isalnum() else "") + word + (" " if after.isalnum() else "")


def _greek(m: "re.Match[str]") -> str:
    word = _GREEK[m.group()]
    if word == "\u00b5":
        return word  # micro sign: "5 um" juda rehta hai
    if word == "Omega" and re.search(r"[0-9][ kM]{0,2}$", m.string[max(0, m.start() - 4): m.start()]):
        word = "ohm"
    return _spaced(m, word)


def _superscript(m: "re.Match[str]") -> str:
    run = m.group()
    if not _OTHER.search(run):
        return run
    return "^" + "".join(_fold(c) for c in unicodedata.normalize("NFKD", run))  # 10^4, kabhi 104 nahi


def _gap(m: "re.Match[str]") -> str:
    before, after = m.string[m.start() - 1: m.start()], m.string[m.end(): m.end() + 1]
    if not before or before in "\n([{\u201c\u2018" or not after or after in "\n,.;:!?)]}%\u201d\u2019\u2026":
        return ""
    return " "


def to_english(value: str) -> tuple[str, bool]:
    """(English-only text, kya koi text hataya gaya). Jo text pehle se theek ho wo jun ka tun wapas aata hai."""
    s = _BAD.sub("", value)
    if not _OTHER.search(s):
        return s, False
    # Address ka hissa hatane se link kahin aur chala jata hai, is liye percent-encoding
    s = _URL.sub(lambda m: "".join("".join(f"%{b:02X}" for b in c.encode()) if c > "\x7f" and unicodedata.category(c)[0] in "LMN" else c for c in m.group()), s)
    s = _SUPER.sub(_superscript, _FRACTION.sub(" ", s))
    s = _WORD_RE.sub(lambda m: _spaced(m, _WORDS[m.group()]), s.replace("\u2126", "\u03a9"))
    if not _GREEK_WORD.search(s):
        s = _GREEK_RE.sub(_greek, s)
    lost = False

    def one(m: "re.Match[str]") -> str:
        nonlocal lost
        new = _fold(m.group())
        if _GONE not in new:
            return new
        if not _is_text(m.group()):
            return _DECOR
        lost = True
        return new

    s = _OTHER.sub(one, s)
    if _GONE not in s and _DECOR not in s:
        return s, lost
    s = _GONE_RUN.sub(_GONE, s)
    s = _GONE_BRACKETED.sub(_GONE, _GONE_QUOTED.sub(_GONE, s))
    s = _GONE_RUN.sub(_GONE, s)
    s = _GONE_PUNCT.sub(lambda m: m.group(1) + _GONE, _GONE_COMMA.sub(_GONE, s))
    s = _GONE_GAP.sub(_gap, s).strip()
    return (s if re.search("[A-Za-z0-9]", s) else ""), lost  # sirf bachi hui punctuation bekaar hai


def english_text(value: str) -> str:
    return to_english(value)[0]


def code_text(value: str) -> tuple[str, bool]:
    """(code, kya kuch escape hua). Code se kuch hataya ya badla nahi jata: jo character PDF font mein nahi, wo \\uXXXX ban kar dikhta hai."""
    escaped = False
    out = []
    for ch in _BAD.sub("", value):
        if ch > "\x7e":
            try:
                ch.encode("cp1252")
                ok = ch != "\xad"  # soft hyphen nazar nahi aata
            except UnicodeEncodeError:
                ok = False
            if not ok:
                escaped = True
                ch = f"\\u{ord(ch):04x}" if ord(ch) <= 0xFFFF else f"\\U{ord(ch):08x}"
        out.append(ch)
    return "".join(out), escaped


@dataclass
class Heading:
    text: str
    level: int = 1  # 1..3


@dataclass
class Para:
    text: str


@dataclass
class Bullets:
    items: list[str]


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]


@dataclass
class Code:
    text: str
    label: str = ""


@dataclass
class Note:
    text: str
    kind: str = "info"  # "info" | "warning"


@dataclass
class Pairs:
    items: list[tuple[str, str]]


Block = Union[Heading, Para, Bullets, Table, Code, Note, Pairs]


@dataclass
class ReportDoc:
    title: str
    subtitle: str = ""
    blocks: list[Block] = field(default_factory=list)
    filename_stem: str = "report"
    truncated: bool = False


def english_doc(doc: ReportDoc) -> ReportDoc:
    """Poori report English-only. PDF aur Word dono isi ka nateeja draw karte hain. Saaf report par koi asar nahi."""
    e = english_text

    def one(b: Block) -> Block:
        if isinstance(b, Code):
            return replace(b, text=code_text(b.text)[0], label=e(b.label))
        if isinstance(b, Bullets):
            return Bullets([e(i) for i in b.items])
        if isinstance(b, Pairs):
            return Pairs([(e(k), e(v)) for k, v in b.items])
        if isinstance(b, Table):
            return Table([e(h) for h in b.header], [[e(c) for c in r] for r in b.rows])
        return replace(b, text=e(b.text))

    return replace(doc, title=e(doc.title), subtitle=e(doc.subtitle), blocks=[one(b) for b in doc.blocks])


def slug(title: str, fallback: str = "report") -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    return s or fallback
