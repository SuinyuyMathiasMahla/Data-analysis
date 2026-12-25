"""PDF and Word report builders (reportlab / python-docx) over shared display blocks."""
import io
from datetime import datetime
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from .display import (demographic_block, descriptive_blocks, table as mk_table, test_display)

RED, GREY = "#b42318", "#555555"


# ------------------------------------------------------------------ block assembly
def assemble(project, sections: dict, data: dict) -> list:
    """Return an ordered list of blocks for the report."""
    b = [("title", project.name)]
    if project.description:
        b.append(("p", project.description))
    b.append(("meta", f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC"))
    if project.research_question:
        b += [("h2", "Research question"), ("p", project.research_question)]
    if project.hypothesis:
        b += [("h2", "Hypothesis"), ("p", project.hypothesis)]
    if sections.get("demographic") and data.get("demographic"):
        b += [("h1", "Demographic Characteristics"), ("table", demographic_block(data["demographic"]))]
        if data["demographic"].get("note"):
            b.append(("meta", data["demographic"]["note"]))
    if sections.get("descriptive") and data.get("descriptive"):
        b.append(("h1", "Descriptive Analysis"))
        for blk in descriptive_blocks(data["descriptive"]):
            b.append(("table", blk))
        for title, png in data.get("descriptive_charts", []):
            b.append(("h3", title))
            b.append(("image", png))
    if sections.get("tests") and data.get("tests"):
        b.append(("h1", "Inferential Tests"))
        for i, t in enumerate(data["tests"], 1):
            b += test_blocks(i, t)
    if sections.get("charts") and data.get("charts"):
        b.append(("h1", "Visualizations"))
        for title, png in data["charts"]:
            b += [("h3", title), ("image", png)]
    return b


def test_blocks(i, t):
    r = t["result"]
    d = test_display(r)
    out = [("h2", f"Test {i}: {r['label']}"),
           ("p", f"Variables: {r['dv']} (outcome) and {r['iv']} (grouping/predictor). "
                 f"Significance level alpha = {r['alpha']:g}. Run on {t['created_at']:%Y-%m-%d %H:%M} UTC."),
           ("p", "H0: " + r["h0"]), ("p", "H1: " + r["h1"]), ("h3", "1. Calculated values")]
    out += [("table", blk) for blk in d["numbers"]]
    out.append(("h3", "2. Assumption checks"))
    for c in d["assumptions"]:
        out.append(("p", f"[{c['status']}] {c['name']}: {c['text']}"))
    if d.get("recommendation"):
        out.append(("p", d["recommendation"]["text"]))
    for n in d["notes"]:
        out.append(("meta", n))
    out.append(("h3", "3. Decision"))
    out.append(("decision", d["decision"]))
    for blk in d["post_hoc"]:
        out.append(("table", blk))
    for line in d["post_hoc_lines"]:
        out.append(("p", line))
    return out


# ------------------------------------------------------------------ PDF
def _pdf_styles():
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], fontSize=20, alignment=0, spaceAfter=6),
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, spaceBefore=14, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4),
        "h3": ParagraphStyle("h3", parent=ss["Heading3"], fontSize=10, spaceBefore=6, spaceAfter=3),
        "p": ParagraphStyle("p", parent=ss["BodyText"], fontSize=9.5, leading=13),
        "meta": ParagraphStyle("m", parent=ss["BodyText"], fontSize=8, textColor=colors.HexColor(GREY)),
        "cell": ParagraphStyle("c", parent=ss["BodyText"], fontSize=7.5, leading=9.5),
        "cellb": ParagraphStyle("cb", parent=ss["BodyText"], fontSize=7.5, leading=9.5, fontName="Helvetica-Bold"),
        "th": ParagraphStyle("th", parent=ss["BodyText"], fontSize=7.5, leading=9.5, fontName="Helvetica-Bold",
                             textColor=colors.white),
    }


def _pdf_table(blk, st, width):
    ncols = len(blk["header"])
    data = [[Paragraph(escape(h), st["th"]) for h in blk["header"]]]
    for i, row in enumerate(blk["rows"]):
        style = st["cellb"] if i in blk["bold_rows"] else st["cell"]
        cells = []
        for j, c in enumerate(row):
            txt = escape(c)
            if j == 0 and i in blk["indent_rows"]:
                txt = "&nbsp;&nbsp;&nbsp;&nbsp;" + txt
            cells.append(Paragraph(txt, style))
        data.append(cells)
    first = min(width * 0.28, 5.2 * cm) if ncols > 3 else width / ncols
    rest = (width - first) / max(ncols - 1, 1)
    t = Table(data, colWidths=[first] + [rest] * (ncols - 1), repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#33475b")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8c8c8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fa")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    parts = []
    if blk.get("title"):
        parts.append(Paragraph(escape(blk["title"]), st["h3"]))
    parts.append(t)
    parts.append(Spacer(1, 6))
    return parts


def _pdf_decision(d, st, width):
    color = RED if d["significant"] else GREY
    badge = Paragraph(f'<font color="white"><b>{escape(d["badge"])}</b></font>',
                      ParagraphStyle("b", parent=st["p"], fontSize=10, alignment=1))
    t1 = Table([[badge]], colWidths=[6 * cm])
    t1.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(color)),
                            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    stmt = Paragraph(escape(d["statement"]), st["p"])
    box = Table([[t1], [stmt]], colWidths=[width])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, colors.HexColor(color)),
                             ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff5f4" if d["significant"] else "#f3f3f3")),
                             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return [KeepTogether([box]), Spacer(1, 8)]


def _png_size(png, max_w):
    from PIL import Image as PILImage
    w, h = PILImage.open(io.BytesIO(png)).size
    return max_w, max_w * (h / w if w else 0.6)


def build_pdf(blocks, landscape_mode=False) -> bytes:
    buf = io.BytesIO()
    page = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm, title="Statistical report")
    width = page[0] - 3.2 * cm
    st = _pdf_styles()
    story = []
    for kind, val in blocks:
        if kind in ("title", "h1", "h2", "h3", "p", "meta"):
            story.append(Paragraph(escape(val), st[kind]))
            if kind == "h1":
                pass
        elif kind == "table":
            story += _pdf_table(val, st, width)
        elif kind == "image":
            w, h = _png_size(val, min(width, 13 * cm))
            story += [Image(io.BytesIO(val), width=w, height=h), Spacer(1, 8)]
        elif kind == "decision":
            story += _pdf_decision(val, st, width)
        elif kind == "pagebreak":
            story.append(PageBreak())
    doc.build(story)
    return buf.getvalue()


# ------------------------------------------------------------------ DOCX
def _shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill.lstrip("#"))
    tcPr.append(shd)


def _docx_table(doc, blk):
    if blk.get("title"):
        doc.add_heading(blk["title"], level=3)
    t = doc.add_table(rows=1, cols=len(blk["header"]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(blk["header"]):
        c = t.rows[0].cells[j]
        c.text = ""
        run = c.paragraphs[0].add_run(h)
        run.bold, run.font.size, run.font.color.rgb = True, Pt(8.5), RGBColor(255, 255, 255)
        _shade(c, "#33475b")
    for i, row in enumerate(blk["rows"]):
        cells = t.add_row().cells
        for j, v in enumerate(row):
            cells[j].text = ""
            p = cells[j].paragraphs[0]
            if j == 0 and i in blk["indent_rows"]:
                p.paragraph_format.left_indent = Inches(0.2)
            run = p.add_run(v)
            run.font.size = Pt(8.5)
            run.bold = i in blk["bold_rows"]
    doc.add_paragraph()


def build_docx(blocks) -> bytes:
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Inches(0.8)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    for kind, val in blocks:
        if kind == "title":
            doc.add_heading(val, level=0)
        elif kind in ("h1", "h2", "h3"):
            doc.add_heading(val, level=int(kind[1]))
        elif kind == "p":
            doc.add_paragraph(val)
        elif kind == "meta":
            p = doc.add_paragraph()
            r = p.add_run(val)
            r.italic, r.font.size, r.font.color.rgb = True, Pt(8.5), RGBColor(0x55, 0x55, 0x55)
        elif kind == "table":
            _docx_table(doc, val)
        elif kind == "image":
            doc.add_picture(io.BytesIO(val), width=Inches(5.6))
        elif kind == "decision":
            t = doc.add_table(rows=2, cols=1)
            t.style = "Table Grid"
            sig = val["significant"]
            c0, c1 = t.rows[0].cells[0], t.rows[1].cells[0]
            _shade(c0, RED if sig else GREY)
            run = c0.paragraphs[0].add_run(val["badge"])
            run.bold, run.font.color.rgb = True, RGBColor(255, 255, 255)
            _shade(c1, "#fff5f4" if sig else "#f3f3f3")
            c1.paragraphs[0].add_run(val["statement"])
            doc.add_paragraph()
        elif kind == "pagebreak":
            doc.add_page_break()
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def simple_table_pdf(title, blk) -> bytes:
    n = len(blk["header"])
    return build_pdf([("title", title), ("table", blk)], landscape_mode=n > 5)
