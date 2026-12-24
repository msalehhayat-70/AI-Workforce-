"""PDF renderer (reportlab). Report English-only hai, is liye PDF ke built-in fonts (Helvetica, Courier) kaafi hain: koi font file nahi chahiye.
Text english_doc se guzarta hai, jo sirf wohi characters chhorta hai jo ye fonts dikha sakte hain. Word file mein bhi yahi text hota hai."""
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, KeepTogether, ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table as RLTable, TableStyle

from app.reports.blocks import Bullets, Code, Heading, Note, Para, Pairs, ReportDoc, Table, english_doc

REG, BOLD, MONO = "Helvetica", "Helvetica-Bold", "Courier"
INK, MUTED, LINE, WARN_BG, WARN_BAR, INFO_BG, CODE_BG = "#1a2233", "#566176", "#d5dbe6", "#fff4e0", "#b36b00", "#eef2fb", "#f3f5f9"


def _markup(s: str) -> str:
    """Untrusted text kabhi reportlab ka markup nahi banta."""
    return escape(s).replace("\n", "<br/>")


def render_pdf(doc: ReportDoc) -> bytes:
    doc = english_doc(doc)
    st = {
        "title": ParagraphStyle("t", fontName=BOLD, fontSize=22, leading=27, textColor=colors.HexColor(INK), spaceAfter=2),
        "sub": ParagraphStyle("s", fontName=REG, fontSize=11, leading=14, textColor=colors.HexColor(MUTED), spaceAfter=10),
        "h1": ParagraphStyle("h1", fontName=BOLD, fontSize=15, leading=19, textColor=colors.HexColor(INK), spaceBefore=14, spaceAfter=5, keepWithNext=1),
        "h2": ParagraphStyle("h2", fontName=BOLD, fontSize=12.5, leading=16, textColor=colors.HexColor(INK), spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "h3": ParagraphStyle("h3", fontName=BOLD, fontSize=11, leading=14, textColor=colors.HexColor(MUTED), spaceBefore=8, spaceAfter=3, keepWithNext=1),
        "p": ParagraphStyle("p", fontName=REG, fontSize=10, leading=14.5, textColor=colors.HexColor(INK), spaceAfter=6, alignment=TA_LEFT),
        "cell": ParagraphStyle("c", fontName=REG, fontSize=9, leading=12, textColor=colors.HexColor(INK)),
        "cellh": ParagraphStyle("ch", fontName=BOLD, fontSize=9, leading=12, textColor=colors.HexColor(INK)),
        "code": ParagraphStyle("code", fontName=MONO, fontSize=8, leading=10.5, textColor=colors.HexColor(INK), backColor=colors.HexColor(CODE_BG), borderPadding=6, leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=10),
        "note": ParagraphStyle("n", fontName=REG, fontSize=10, leading=14, textColor=colors.HexColor(INK)),
    }
    width = A4[0] - 40 * mm
    story: list = [Paragraph(_markup(doc.title), st["title"]), Paragraph(_markup(doc.subtitle), st["sub"]), HRFlowable(width="100%", thickness=0.7, color=colors.HexColor(LINE), spaceAfter=8)]

    def wrap_code(text: str, cols: int = 92) -> str:
        lines = []
        for ln in text.expandtabs(4).split("\n"):
            while len(ln) > cols:
                lines.append(ln[:cols] + "\\")  # lambi line toot kar agli line par jari
                ln = "  " + ln[cols:]
            lines.append(ln)
        return "\n".join(lines)

    for b in doc.blocks:
        if isinstance(b, Heading):
            story.append(Paragraph(_markup(b.text), st[f"h{min(3, max(1, b.level))}"]))
        elif isinstance(b, Para):
            story.append(Paragraph(_markup(b.text), st["p"]))
        elif isinstance(b, Bullets):
            story.append(ListFlowable([ListItem(Paragraph(_markup(i), st["p"]), leftIndent=14) for i in b.items], bulletType="bullet", start="\u2022", leftIndent=14, bulletFontName=REG))
            story.append(Spacer(1, 4))
        elif isinstance(b, Pairs):
            rows = [[Paragraph(_markup(k), st["cellh"]), Paragraph(_markup(v), st["cell"])] for k, v in b.items]
            t = RLTable(rows, colWidths=[32 * mm, width - 32 * mm])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor(LINE)), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
            story += [t, Spacer(1, 8)]
        elif isinstance(b, Table):
            n = max(1, len(b.header))
            weights = [1.0] * n if n < 3 else [0.6, 2.0, 2.0] + [1.0] * (n - 3)
            widths = [width * w / sum(weights[:n]) for w in weights[:n]]
            rows = [[Paragraph(_markup(h), st["cellh"]) for h in b.header]] + [[Paragraph(_markup(c), st["cell"]) for c in r] for r in b.rows]
            t = RLTable(rows, colWidths=widths, repeatRows=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(CODE_BG)), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(LINE)), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            story += [t, Spacer(1, 8)]
        elif isinstance(b, Code):
            story.append(Preformatted(wrap_code(b.text), st["code"]))
        elif isinstance(b, Note):
            bar, bg = (WARN_BAR, WARN_BG) if b.kind == "warning" else (MUTED, INFO_BG)
            t = RLTable([[Paragraph(("<b>Warning.</b> " if b.kind == "warning" else "<b>Note.</b> ") + _markup(b.text), st["note"])]], colWidths=[width])
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)), ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(bar)), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            story += [KeepTogether([t]), Spacer(1, 8)]

    def footer(canvas, d) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFont(REG, 8)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(20 * mm, 11 * mm, "Generated by AI Workforce")
        canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Page {d.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                      title=doc.title[:200], author="AI Workforce", subject=doc.subtitle).build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
