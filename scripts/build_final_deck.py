#!/usr/bin/env python3
"""Builds the FINAL capstone presentation on the Walsh final-presentation template.
Run from run_setup (needs python-pptx):  python scripts\\build_final_deck.py
Output: ..\\QM640_SideChannel_Capstone_Final_v9.pptx

Main section follows the template order (Executive Summary -> Gap Analysis -> Research Questions ->
Data Description and EDA -> Architecture -> Model Building -> Results -> Implementation and User Benefit ->
Conclusion -> Bibliography) and the 15-minute presentation rubric. Explanation slides from v5 are kept
as a Backup section after the bibliography.
"""
import copy, os, json
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from lxml import etree

BASE = os.path.abspath("..")
TEMPLATE = os.path.join(BASE, "Walsh Capstone Final Presentation Template.pptx")
ASSETS = os.path.join(BASE, "slides_assets")
OUT = os.path.join(BASE, "QM640_SideChannel_Capstone_Final_v9.pptx")
GITHUB = "https://github.com/jackfroooot/MScapstone-side-channel-security-research"

# template theme ("Streamline"): dk1 teal, dk2 ink, lt2 band grey, accent3 orange, accent5 navy
TEAL = RGBColor(0x1A, 0x99, 0x88)
INK = RGBColor(0x1A, 0x1A, 0x1A)
NAVY = RGBColor(0x1C, 0x36, 0x78)
RUST = RGBColor(0xEB, 0x56, 0x00)      # orange accent; used for "unprotected" / attacks
BLUE = RGBColor(0x6A, 0xA4, 0xC8)
BAND = RGBColor(0xE9, 0xED, 0xEE)
PALE = RGBColor(0xF3, 0xF6, 0xF7)
GREY = RGBColor(0x59, 0x59, 0x59)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
UNP_TINT = RGBColor(0xFF, 0xE6, 0xD9)
UNTESTED = RGBColor(0xDD, 0xE2, 0xE7)
TITLE_FONT, BODY_FONT = "Raleway", "Lato"

prs = Presentation(TEMPLATE)
# keep template slide 1 (title); drop the instruction slides, keep masters/layouts/theme/fonts
for sld in list(prs.slides._sldIdLst)[1:]:
    prs.part.drop_rel(sld.get(qn("r:id")))
    prs.slides._sldIdLst.remove(sld)
L_BLANK = prs.slide_layouts.get_by_name("BLANK")
L_SECTION = prs.slide_layouts.get_by_name("SECTION_HEADER")
_body_layout = prs.slide_layouts.get_by_name("TITLE_AND_BODY")
_band_xml = _accent_xml = None
for _sh in _body_layout.shapes:
    if _sh.shape_type == 1 and _sh.top == 0 and _band_xml is None:
        _band_xml = _sh._element
    if _sh.shape_type == 6:
        _accent_xml = _sh._element
DY = 0.23            # content y offset: content coordinates start at 1.22 -> 1.45 in on the slide
SNIP = json.load(open(os.path.join(ASSETS, "data_snippets.json")))
_id_counter = [5000]


# ------------------------------------------------------------------ helpers
def font(run, size, color=INK, bold=False, name=BODY_FONT, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = name
    run.font.color.rgb = color


def rich(paragraph, text, size, color=INK, name=BODY_FONT):
    """'**bold**' and '__italic__' markup -> runs."""
    for i, seg in enumerate(text.split("**")):
        for j, sub in enumerate(seg.split("__")):
            if sub:
                r = paragraph.add_run()
                r.text = sub
                font(r, size, color, bold=(i % 2 == 1), name=name, italic=(j % 2 == 1))


def bullet(paragraph, level=0, char="•", typeface="Arial"):
    pPr = paragraph._p.get_or_add_pPr()
    mar = 230000 + level * 230000
    pPr.set("marL", str(mar))
    pPr.set("indent", str(-180000))
    for tag in ("a:buNone", "a:buChar", "a:buFont", "a:buClr"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    bc_ = etree.SubElement(pPr, qn("a:buClr"))
    clr = etree.SubElement(bc_, qn("a:srgbClr")); clr.set("val", "1A9988")
    bf = etree.SubElement(pPr, qn("a:buFont"))
    bf.set("typeface", typeface)
    bc = etree.SubElement(pPr, qn("a:buChar"))
    bc.set("char", char if level == 0 else "–")


def textbox(slide, x, y, w, h, items, size=12, space=5, anchor=MSO_ANCHOR.TOP, bullets=True, color=INK,
            align=PP_ALIGN.LEFT):
    """items: list of str | (str, level) | (str, None) for a plain (unbulleted) line."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y + DY), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Inches(0.04))
    first = True
    for it in items:
        text, level = (it, 0) if isinstance(it, str) else it
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(space)
        p.alignment = align
        rich(p, text, size if level in (0, None) else size - 1, color)
        if bullets and level is not None:
            bullet(p, level)
    return tb


def _clone_into(slide, el, top_in=None):
    e = copy.deepcopy(el)
    for c in e.iter(qn("p:cNvPr")):
        _id_counter[0] += 1
        c.set("id", str(_id_counter[0]))
    if top_in is not None:
        off = e.find(qn("p:grpSpPr")).find(qn("a:xfrm")).find(qn("a:off"))
        off.set("y", str(int(Inches(top_in))))
    slide.shapes._spTree.insert(2, e)


def content_slide(title, n=None, notes="", title_size=None, section="Backup", takeaway=None):
    """Template look: grey band, three-colour accent bar, Raleway title; optional teal takeaway line."""
    s = prs.slides.add_slide(L_BLANK)
    _clone_into(s, _accent_xml, top_in=0.66)
    _clone_into(s, _band_xml)
    tag = s.shapes.add_textbox(Inches(0.8), Inches(0.13), Inches(6.5), Inches(0.28))
    tag.text_frame.margin_left = Inches(0.05)
    tag.text_frame.word_wrap = True
    tag.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    r = tag.text_frame.paragraphs[0].add_run(); r.text = section.upper()
    font(r, 9, GREY, bold=True)
    r.font._rPr.set("spc", "120")
    tb = s.shapes.add_textbox(Inches(0.8), Inches(0.72), Inches(8.6), Inches(0.42))
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.05); tf.margin_top = tf.margin_bottom = Inches(0)
    size = 20 if len(title) <= 55 else (18 if len(title) <= 62 else 16)
    tf.paragraphs[0].alignment = PP_ALIGN.LEFT
    r = tf.paragraphs[0].add_run(); r.text = title
    font(r, size, INK, bold=True, name=TITLE_FONT)
    if takeaway:
        tk = s.shapes.add_textbox(Inches(0.8), Inches(1.12), Inches(8.7), Inches(0.3))
        tk.text_frame.word_wrap = True
        tk.text_frame.margin_left = Inches(0.05); tk.text_frame.margin_top = Inches(0)
        tk.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
        rich(tk.text_frame.paragraphs[0], takeaway, 11.5, TEAL)
    num = s.shapes.add_textbox(Inches(9.0), Inches(5.27), Inches(0.85), Inches(0.28))
    q = num.text_frame.paragraphs[0]; q.alignment = PP_ALIGN.RIGHT
    rr = q.add_run(); rr.text = str(len(prs.slides)); font(rr, 9, GREY)
    s.notes_slide.notes_text_frame.text = notes
    return s


def picture(slide, name, x, y, w=None, h=None):
    path = os.path.join(ASSETS, name)
    kw = {}
    if w: kw["width"] = Inches(w)
    if h: kw["height"] = Inches(h)
    return slide.shapes.add_picture(path, Inches(x), Inches(y + DY), **kw)


def table(slide, x, y, w, rows, col_w, size=10, header_fill=NAVY, row_h=0.3, highlight_col=None, left=False,
          row_heights=None, highlight_row=None):
    nr, nc = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nr, nc, Inches(x), Inches(y + DY), Inches(w), Inches(row_h * nr))
    tbl = gt.table
    tblPr = tbl._tbl.tblPr
    style = tblPr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # 'No Style, Table Grid'
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_heights[i] if row_heights else row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.05)
            c.margin_top = c.margin_bottom = Inches(0.025)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            fill = header_fill if i == 0 else (PALE if i % 2 == 0 else WHITE)
            if highlight_row is not None and i == highlight_row:
                fill = RGBColor(0xDF, 0xF2, 0xEF)
            c.fill.fore_color.rgb = fill
            p = c.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if (j == 0 or left) else PP_ALIGN.CENTER
            col = WHITE if i == 0 else INK
            if i > 0 and highlight_col is not None and j == highlight_col:
                col = TEAL
            rich(p, str(val), size, col)
            if i == 0:
                for r in p.runs:
                    r.font.bold = True
    return gt


def callout(slide, x, y, w, h, text, fill=NAVY, size=12, color=WHITE):
    b = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + DY), Inches(w), Inches(h))
    b.fill.solid(); b.fill.fore_color.rgb = fill
    b.line.fill.background(); b.shadow.inherit = False
    tf = b.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.12)
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.LEFT
    rich(p, text, size, color)
    return b


def hyp(slide, x, y, w, h0, h1, size=12):
    return textbox(slide, x, y, w, 0.9, [f"**H0:** {h0}", f"**H1:** {h1}"], size=size, space=3, bullets=False)


def card(slide, x, y, w, h, heading, body, accent=NAVY, size=11, head_size=12.5, fill=PALE, bullets=False):
    """Card with a coloured heading strip."""
    b = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + DY), Inches(w), Inches(h))
    b.fill.solid(); b.fill.fore_color.rgb = fill
    b.line.color.rgb = accent; b.line.width = Pt(1.0); b.shadow.inherit = False
    strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + DY), Inches(w), Inches(0.38))
    strip.fill.solid(); strip.fill.fore_color.rgb = accent
    strip.line.fill.background(); strip.shadow.inherit = False
    tf = strip.text_frame; tf.margin_left = Inches(0.1); tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    rich(tf.paragraphs[0], heading, head_size, WHITE)
    for r in tf.paragraphs[0].runs:
        r.font.bold = True
    items = body if isinstance(body, list) else [body]
    textbox(slide, x + 0.05, y + 0.43, w - 0.1, h - 0.46,
            [(t, 0 if bullets else None) for t in items], size=size, space=4, bullets=bullets)
    return b


def node(slide, x, y, w, h, text, fill=NAVY, color=WHITE, size=10.5, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
         line=None, dash=False):
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    b = slide.shapes.add_shape(shape, Inches(x), Inches(y + DY), Inches(w), Inches(h))
    if fill is None:
        b.fill.background()
    else:
        b.fill.solid(); b.fill.fore_color.rgb = fill
    if line is None:
        b.line.fill.background()
    else:
        b.line.color.rgb = line; b.line.width = Pt(1.25)
        if dash:
            b.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    b.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        b.adjustments[0] = 0.12
    tf = b.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, ln in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        rich(p, ln, size if i == 0 else size - 1.5, color)
        if i == 0:
            for r_ in p.runs:
                r_.font.bold = True
    return b


def _arrowhead(line_shape):
    ln = line_shape.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd")); tail.set("type", "triangle"); tail.set("w", "med"); tail.set("len", "med")


def arrow(slide, x1, y1, x2, y2, color=GREY, width=1.75, dash=False):
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1 + DY), Inches(x2), Inches(y2 + DY))
    c.line.color.rgb = color; c.line.width = Pt(width)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    _arrowhead(c)
    return c


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, dash=False):
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    b = slide.shapes.add_shape(shape, Inches(x), Inches(y + DY), Inches(w), Inches(h))
    if fill is None:
        b.fill.background()
    else:
        b.fill.solid(); b.fill.fore_color.rgb = fill
    if line is None:
        b.line.fill.background()
    else:
        b.line.color.rgb = line; b.line.width = Pt(1.25)
        if dash:
            b.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    b.shadow.inherit = False
    return b


def dashed(slide, x1, y1, x2, y2, color=GREY):
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1 + DY), Inches(x2), Inches(y2 + DY))
    c.line.color.rgb = color; c.line.width = Pt(1.0); c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    return c


def polyline(slide, pts, color=TEAL, width=1.5, head=False):
    """pts in content coordinates (DY applied)"""
    fb = slide.shapes.build_freeform(Inches(pts[0][0]), Inches(pts[0][1] + DY), scale=1.0)
    fb.add_line_segments([(Inches(x), Inches(y + DY)) for x, y in pts[1:]], close=False)
    s = fb.convert_to_shape()
    s.fill.background(); s.line.color.rgb = color; s.line.width = Pt(width); s.shadow.inherit = False
    if head:
        _arrowhead(s)
    return s


def laptop(slide, x, y):
    rect(slide, x, y, 0.8, 0.52, NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    rect(slide, x + 0.06, y + 0.06, 0.68, 0.38, RGBColor(0xC4, 0xD9, 0xEF))
    rect(slide, x - 0.1, y + 0.54, 1.0, 0.09, GREY, shape=MSO_SHAPE.ROUNDED_RECTANGLE)


def chip(slide, x, y, s=0.62, label="ML-KEM"):
    pin = 0.07
    for k in range(4):
        off = 0.08 + k * (s - 0.16 - 0.05) / 3
        rect(slide, x - pin, y + off, pin, 0.05, GREY)
        rect(slide, x + s, y + off, pin, 0.05, GREY)
        rect(slide, x + off, y - pin, 0.05, pin, GREY)
        rect(slide, x + off, y + s, 0.05, pin, GREY)
    node(slide, x, y, s, s, label, fill=RGBColor(0x23, 0x2B, 0x33), size=8, shape=MSO_SHAPE.RECTANGLE)


def scope(slide, x, y):
    rect(slide, x, y, 1.15, 0.7, GREY, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    rect(slide, x + 0.07, y + 0.08, 0.72, 0.54, RGBColor(0x10, 0x1C, 0x26))
    import math
    pts = [(x + 0.1 + i * 0.66 / 40, y + 0.38 - 0.12 * math.exp(-((i - 22) / 3.5) ** 2) - 0.03 * math.sin(i * 1.7))
           for i in range(41)]
    polyline(slide, pts, color=RGBColor(0x3D, 0xD6, 0xC4), width=1.25)
    for k in range(3):
        rect(slide, x + 0.88, y + 0.12 + k * 0.17, 0.12, 0.1, RGBColor(0xEE, 0xF0, 0xF2), shape=MSO_SHAPE.OVAL)


def twin(slide, x, y, w, h, text, size=10.5):
    """a tested block: masked copy (teal) behind the unprotected copy (orange)"""
    node(slide, x + 0.08, y + 0.08, w, h, "", fill=TEAL)
    return node(slide, x, y, w, h, text, fill=RUST, size=size)


def mono(slide, x, y, w, h, text, size=10.5):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y + DY), Inches(w), Inches(h))
    tb.fill.solid(); tb.fill.fore_color.rgb = RGBColor(0xF4, 0xF6, 0xF8)
    tb.line.color.rgb = RGBColor(0xC8, 0xCE, 0xD4)
    tf = tb.text_frame; tf.word_wrap = False
    tf.margin_left = tf.margin_right = Inches(0.12); tf.margin_top = Inches(0.08)
    for i, ln in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r = p.add_run(); r.text = ln; font(r, size, INK, name="Consolas")
    return tb


# ================================================================== MAIN SECTION (template order)
# ------------------------------------------------------------------ M1 title (template slide 1)
s = prs.slides[0]
boxes = [sh for sh in s.shapes if sh.has_text_frame]
tbox = [b for b in boxes if "Topic" in b.text_frame.text][0]
nbox = [b for b in boxes if "Name" in b.text_frame.text][0]
tp = tbox.text_frame.paragraphs
def _set(par, text, size=None):
    runs = par.runs
    runs[0].text = text
    for r_ in runs[1:]:
        par._p.remove(r_._r)
    if size:
        runs[0].font.size = Pt(size)
_set(tp[0], "Can a Chip Leak Its Secret Key? Side-Channel Leakage Analysis of Hardware ML-KEM-512", 21)
_set(tp[1], "Final Presentation  |  QM640 Data Analytics Capstone", 16)
npars = nbox.text_frame.paragraphs
_set(npars[0], "Sandeep Jain, MS AIML (Mar26 Term), Walsh College")
_set(npars[1], "Mentor: Smitraj Raut")
gh = s.shapes.add_textbox(Inches(0.8), Inches(4.45), Inches(8.6), Inches(0.35))
r = gh.text_frame.paragraphs[0].add_run(); r.text = "Code and results: " + GITHUB
font(r, 11, NAVY)
r.hyperlink.address = GITHUB
s.notes_slide.notes_text_frame.text = (
    "Opening (20 s). Topic, student, mentor. One sentence: this capstone checks, with a public dataset of real power "
    "measurements, whether a post-quantum (ML-KEM-512) hardware design leaks secret-dependent information, whether "
    "that leakage can be exploited, whether machine learning helps, and how well masking works. All code is on "
    "GitHub (link on slide).")

# ------------------------------------------------------------------ M2 executive summary
s = content_slide("Executive Summary", 0, (
    "45 s. Five pillars: problem, data and N, tech stack, results, usage. If the audience reads only this slide, "
    "they get the whole study. Key numbers: 10,000 traces per group unprotected, up to 1,000,000 masked; max |t| 90.4; "
    "perceived information at or below 0; zero flagged points after masking."),
    section="Executive Summary",
    takeaway="Unprotected hardware leaks; tested attacks could not exploit it; masking removes all detected leakage.")
rows = [
    ("Problem", TEAL, "Does design type (unprotected vs. masked hardware) (ML-KEM-512) change measurable power leakage "
     "and attack success? Masking costs chip area and speed, so need to establish evidence"),
    ("Data and N", NAVY, "Public power traces on FPGA implementation of post-quantum crypto algo (8 HDF5 files, "
     "published 2026), 4 hardware blocks. **10,000** traces/group unprotected; **100,000+** for masked, above the "
     "power-analysis minimums (7,553 and 30,209 per group)."),
    ("Tech stack", BLUE, "Python 3.11, h5py, NumPy/SciPy (Welch TVLA, 1st and 2nd order), scikit-learn "
     "(template = LDA, MLP), Matplotlib, Git/GitHub; CPU only, fixed seeds, MD5-verified data."),
    ("Results", RUST, "All 4 unprotected blocks leak (max |t| = **90.4**, comparison block). No model recovers the "
     "secret byte (perceived information <= 0). Neither the MLP nor 6 further MLP configurations beats the template. Masking: **0** flagged "
     "points at 1st and 2nd order with up to 1M traces."),
    ("Usage", INK, "Mask the comparison block and decoder first; reuse the open, validated pipeline as a pre-"
     "certification leak check (ISO/IEC 17825-style)."),
]
y = 1.22
for label, col, text in rows:
    node(s, 0.6, y, 1.5, 0.6, label, fill=col, size=12, shape=MSO_SHAPE.RECTANGLE)
    textbox(s, 2.2, y - 0.02, 7.25, 0.66, [(text, None)], size=10.5, bullets=False, anchor=MSO_ANCHOR.MIDDLE)
    y += 0.68
textbox(s, 0.6, 4.62, 8.8, 0.25, [("GitHub: " + GITHUB, None)], size=10, bullets=False, color=NAVY)

# ------------------------------------------------------------------ M3 problem X -> Y
s = content_slide("Gap Analysis: Problem Statement (X → Y)", 0, (
    "45 s. Read the X -> Y line. X are the things we vary: the design type and the attack method. Y are the things we "
    "measure: leakage (TVLA |t| and the number of leaking clock cycles) and attack success (accuracy against the "
    "baseline and perceived information). Why it matters: ML-KEM is now a federal standard, real implementations "
    "have leaked (KyberSlash, EUCLEAK), and masking is expensive, so designers need evidence of where it pays off."),
    section="Gap Analysis",
    takeaway="X (design type, attack method) → Y (measured leakage, attack success).")
node(s, 0.6, 1.25, 3.6, 1.35, "X: what changes\nDesign type: unprotected vs. masked\nAttack method: template vs. MLP",
     fill=NAVY, size=13)
arrow(s, 4.3, 1.92, 5.1, 1.92, color=TEAL, width=3)
node(s, 5.2, 1.25, 4.2, 1.35, "Y: what is measured\nLeakage: max |t|, flagged clock cycles (1st and 2nd order)\n"
     "Attack success: accuracy vs. baseline, perceived information", fill=TEAL, size=13)
callout(s, 0.6, 2.75, 8.8, 0.7,
        "**Problem statement:** In ML-KEM-512 hardware implementation on an FPGA, how do **design type** and **attack "
        "method (X)** change **power leakage and secret-recovery success (Y)**, measured on the same public traces?",
        fill=PALE, size=12, color=INK)
textbox(s, 0.6, 3.55, 8.8, 1.3, [
    "**Controlled:** hardware block (full, decoder, CBD sampler, comparison), traces per group, test order, random seed",
    "**Why it matters:** real-world side-channel leaks that broke deployed crypto: KyberSlash (Bernstein et al., "
    "2025) and EUCLEAK (Roche, 2024)",
    "**Cost of the defence:** masking adds area, delay and design effort, so it should go where leakage is proven",
], size=11, space=4)

# ------------------------------------------------------------------ M4 literature matrix
s = content_slide("Gap Analysis: Literature Matrix", 0, (
    "50 s. The matrix runs from the first power attack to the newest ML-KEM hardware. Read down the last column: "
    "each work leaves a gap. The key one: the only published analysis of this exact dataset is the authors' own "
    "first-order TVLA. Nobody has independently tested second order, run profiled or machine-learning attacks, or "
    "ranked the blocks for masking. That is the gap this capstone fills."),
    section="Gap Analysis",
    takeaway="From DPA (1999) to masked ML-KEM hardware (2026): detection, attacks and masking rarely tested together.")
table(s, 0.5, 1.2, 9.0, [
    ["Source", "Target", "Method", "Key finding", "Gap left"],
    ["Kocher et al. (1999)", "DES smart card", "Differential power analysis", "Power use reveals secret keys", "Classical ciphers only"],
    ["Chari et al. (2003)", "RC4 smart card", "Gaussian template attack", "Strongest classical profiled attack", "Pre-PQC targets"],
    ["Brier et al. (2004)", "Block ciphers", "Correlation power analysis", "HW model recovers keys", "Needs a correct model"],
    ["Goodwill et al. (2011)", "AES", "TVLA, fixed vs. random", "|t| > 4.5 leak test, two data sets", "Detection is not an attack"],
    ["Schneider & Moradi (2015)", "Masked AES", "Higher-order TVLA", "Centred-moment 2nd-order test", "Not applied to PQC"],
    ["Prouff et al. (2018)", "Masked AES (ASCAD)", "MLP and CNN attacks", "DL competitive with templates", "AES software only"],
    ["Standaert (2019)", "Masked designs", "Critique of t-test use", "A pass is not a security level", "Pair TVLA with attacks"],
    ["Camacho-Ruiz et al. (2026)", "ML-KEM hardware", "1st / high-order TVLA, 1M traces", "Protected design within ±4.5", "Own design; no ML attacks"],
    ["Dobias et al. (2026a)", "ML-KEM/ML-DSA FPGA", "1st-order TVLA (10k / 100k)", "No 1st-order leak when masked", "No 2nd order, attacks, ranking"],
    ["**This study**", "Same public traces", "TVLA 1st + 2nd, template, MLP", "4 unmasked blocks leak;  masked: none", "See limitations"],
], [1.8, 1.45, 1.95, 2.0, 1.8], size=8.5, row_h=0.28, left=True, highlight_row=10)
callout(s, 0.5, 4.36, 9.0, 0.5,
        "**Content gap:** the only published analysis of these traces is first-order TVLA (Dobias et al., 2026a). "
        "No independent 2nd-order test, profiled or ML attack, or per-block masking priority exists.",
        fill=NAVY, size=10.5)

# ------------------------------------------------------------------ M5 research questions
s = content_slide("Research Questions and Hypotheses", 0, (
    "60 s. Four questions, each with a null and an alternative hypothesis, the test, the result and the sources it "
    "builds on (12 different sources). RQ1 and RQ4 use TVLA, so the per-point false-alarm rate is about 6.8 x 10^-6 "
    "(|t| = 4.5). RQ2 and RQ3 use alpha = 0.05. RQ1 rejects H0; RQ2, RQ3 and RQ4 do not."),
    section="Research Questions",
    takeaway="RQ1 rejects H0 (leakage found); RQ2–RQ4 fail to reject (no exploitation, no ML gain, no leakage after masking).")
table(s, 0.5, 1.2, 9.0, [
    ["RQ", "H0 (null)", "Ha (alternative)", "Test", "Result", "Grounded in"],
    ["**RQ1** Where does the unprotected design leak?", "Traces from fixed and random data have equal mean power at every point",
     "|t| > 4.5 at one or more points, in both halves", "Welch t-test (1st-order TVLA)", "**Reject H0** in 4 / 4 blocks (max |t| = 90.4)",
     "Goodwill et al. (2011); ISO (2016); Dobias et al. (2026a)"],
    ["**RQ2** Can secret-dependent values be recovered?", "Models predict HW(secret byte) no better than its prior (PI <= 0)",
     "PI > 0 on held-out traces", "Template (LDA), MLP; PI 95% CI; permutation test", "**Fail to reject** in 4 / 4 (PI <= 0; p = 1.00)",
     "Kocher et al. (1999); Chari et al. (2003); Brier et al. (2004); Standaert (2019)"],
    ["**RQ3** Does ML beat the classical template attack?", "MLP and template are equally accurate on the same traces",
     "Accuracies differ", "McNemar test, 2,000 paired traces", "**Fail to reject** in 3 / 4; full design p = .021 favours template",
     "Prouff et al. (2018); McNemar (1947)"],
    ["**RQ4** How well does masking work?", "Masked traces show no leakage at 1st or 2nd order (|t| <= 4.5)",
     "|t| > 4.5 at either order", "1st- and 2nd-order TVLA, 100k–1M traces/group", "**Fail to reject** in 4 / 4 (0 flagged points)",
     "Ishai et al. (2003); Schneider & Moradi (2015); Camacho-Ruiz et al. (2026)"],
], [1.55, 1.65, 1.35, 1.45, 1.45, 1.55], size=8.5, row_h=0.72, left=True, row_heights=[0.32, 0.76, 0.76, 0.76, 0.76])
textbox(s, 0.5, 4.65, 9.0, 0.3, [("Alpha: |t| = 4.5 corresponds to about 6.8 × 10⁻⁶ per point (RQ1, RQ4); "
        "α = .05 for RQ2 and RQ3. HW = Hamming weight; PI = perceived information.", None)],
        size=9, bullets=False, color=GREY)

# ------------------------------------------------------------------ M6 data description
s = content_slide("Data Description: Source, Dictionary and Reproducibility", 0, (
    "50 s. Source: a public Zenodo record from the hardware designers (Dobias et al., 2026b), CC BY 4.0. Eight HDF5 "
    "files, one per hardware block and design. Each file holds a fixed group (same secret) and a random group (new "
    "secret each run), with the input bytes stored for every trace, so labels can be computed. The dictionary on the "
    "right lists every field and its role. Reproducibility: code, checksums and run order are on GitHub."),
    section="Data Description and EDA",
    takeaway="8 public HDF5 files (23.6 GB), every trace stored with its inputs, so every label and test can be recomputed.")
card(s, 0.5, 1.2, 3.55, 1.55, "Source", [
    "Dobias et al. (2026b), Zenodo, DOI 10.5281/zenodo.19688865, CC BY 4.0",
    "FPGA at 3 MHz; scope at 200 MS/s; 10 samples per clock cycle",
], accent=TEAL, size=9.5)
table(s, 0.5, 2.85, 3.55, [
    ["Block", "Unprot. / group", "Masked / group", "Samples"],
    ["Full ML-KEM-512", "10,000", "100,000", "28,600 / 41,800"],
    ["Decoder", "10,000", "1,000,000", "2,640"],
    ["CBD sampler", "10,000", "1,000,000", "587"],
    ["Comparison", "10,000", "1,000,000", "3,667"],
], [1.05, 0.8, 0.85, 0.85], size=8.5, row_h=0.27)
table(s, 4.2, 1.2, 5.3, [
    ["Field", "Type", "Shape / unit", "Role"],
    ["traces", "int8", "n × T;  5 ns per sample", "Features (X)"],
    ["group", "category", "fixed / random secret", "TVLA groups"],
    ["inputs", "uint8 bytes", "n × 12 (secret, ciphertext)", "Label source"],
    ["design", "category", "unprotected / masked", "Independent variable"],
    ["block", "category", "full, decoder, CBD, comparison", "Control"],
    ["HW(byte)", "integer", "0–8, derived from inputs", "Attack target (RQ2–3)"],
    ["|t|, d, flagged cycles", "float / count", "per sample point, derived", "Leakage outcome"],
    ["accuracy, PI", "float", "per model, derived", "Attack outcome"],
], [1.25, 0.8, 1.95, 1.3], size=8.5, row_h=0.27, left=True)
callout(s, 4.2, 3.75, 5.3, 1.1,
        "**Reproducibility:** public GitHub repo (code, results, MD5 list); download script fetches the exact Zenodo "
        "files; requirements.txt; fixed seeds; run order: inspect → TVLA → attacks → figures; TVLA code matches "
        "SciPy to 1e-11.", fill=PALE, size=9.5, color=INK)

# ------------------------------------------------------------------ M7 power analysis
s = content_slide("Data Description: Power Analysis Justifies N", 0, (
    "50 s. Picture first: if there is no leak, t sits around 0 (navy curve); a real leak of size d shifts it to the teal curve. We flag a leak beyond 4.5, so the orange sliver is the 5% chance of missing a real leak and the teal area is the 95% power. More traces push the curves apart (distance d times root n over 2), which is where the formula comes from. Before any test we computed how many traces are needed to catch a leak of a given size. For TVLA the "
    "significance is set by |t| = 4.5, so z = 4.5; power 0.95 gives z = 1.645. RQ4 needs the most traces because "
    "leakage left after masking is expected to be small (d = 0.05): 30,209 per group. The data hold 1,000,000 per "
    "group for masked components, so we can detect effects down to d = 0.0087. The unprotected files hold 10,000 "
    "per group, which covers RQ1; the masked files were also re-tested at a matched 10,000."),
    section="Data Description and EDA",
    takeaway="Every RQ has more data than the a-priori minimum; masked tests can detect leaks as small as d = 0.0087.")
picture(s, "fig_power_analysis.png", 0.45, 1.15, w=3.9)
textbox(s, 0.5, 3.9, 3.85, 0.95, [
    ("**TVLA (RQ1, RQ4):** n = 2 (z₁₋α/₂ + z₁₋β)² / d²", None),
    ("RQ4: 2 × 6.145² / 0.05² = **30,209** per group", None),
    ("**Detectable with available n:** d = 6.145 √(2 / n)", None),
], size=9.5, space=2, bullets=False)
table(s, 4.45, 1.2, 5.05, [
    ["RQ", "Planning inputs", "Required", "Available", "Check"],
    ["RQ1", "α ≈ 6.8e-6, power .95, d = 0.1", "7,553 / group", "10,000 / group", "✓ d ≥ 0.087"],
    ["RQ2", "95% CI, e = 0.05, p = .5", "385 trials", "2,000 test traces", "✓ ±0.022"],
    ["RQ3", "α = .05, power .80, d_z = 0.2", "197 pairs", "2,000 pairs", "✓"],
    ["RQ4", "α ≈ 6.8e-6, power .95, d = 0.05", "30,209 / group", "1,000,000 / group*", "✓ d ≥ 0.0087"],
], [0.45, 1.65, 0.95, 1.1, 0.9], size=8.5, row_h=0.42, left=True)
callout(s, 4.45, 3.45, 5.05, 1.4,
        "**Paired (RQ3):** (1.96 + 0.842)² / 0.2² = **197** pairs.  **Proportion (RQ2):** 1.96² × 0.25 / 0.05² = "
        "**385** trials.  *Full design masked: 100,000 / group (d ≥ 0.027). Unprotected files hold 10,000 / group, so "
        "masked files were also re-tested at a matched 10,000 (still 0 flagged). Effect sizes: Cohen (1988).",
        fill=PALE, size=9.5, color=INK)

# ------------------------------------------------------------------ X1 sample-size experiment (faculty feedback)
s = content_slide("Sample Size: Empirical Check of the Power Analysis", 0, (
    "Faculty feedback: explain sample sizing and test it. We repeated the study's TVLA rule on random subsets of "
    "the unprotected traces, 50 subsets for each N from 25 to 10,000 traces per group. Left: the share of subsets "
    "that detect the leak. The dotted lines are the power-analysis predictions, n = 2 x 2 x 6.145^2 / d_max^2 (the "
    "extra 2 because each half of the both-halves rule needs n). Detection reaches 95% at about the predicted N in "
    "every block, and the same rule on random-vs-random splits, where there is no leak by construction, raised 0 "
    "false alarms. Right: max |t| grows as d times root(N/2), as the theory says. Note: d_max here is on raw counts "
    "(0.47 for the decoder); the EDA slide's 0.39 used per-trace z-scores."),
    section="Data Description and EDA",
    takeaway="Detection reaches 95% at about the N the power analysis predicts, with 0 false alarms: the formula holds on our data.")
picture(s, "fig_sample_size_experiment.png", 1.0, 1.1, w=8.0)
table(s, 0.5, 3.9, 9.0, [
    ["Block", "Largest effect d", "Predicted N / group (95%)", "Observed N at ≥ 95% detection", "False alarms (random vs. random)"],
    ["Decoder", "0.47", "679", "750 (84% at 500)", "0 / 50 at every N"],
    ["CBD sampler", "0.25", "2,487", "2,000 (34% at 1,000)", "0 / 50 at every N"],
    ["Comparison", "1.28", "93", "≈ 100 (94% at 100)", "0 / 50 at every N"],
], [1.4, 1.35, 1.95, 2.2, 2.1], size=9, row_h=0.25)


# ------------------------------------------------------------------ M8 EDA plot -> insight -> decision
s = content_slide("EDA: Plot → Insight → Decision", 0, (
    "50 s. Left panel: the total energy of each trace for the fixed group (blue) and the random group (orange), "
    "decoder block. The fixed group is shifted and narrower, so the two groups differ in mean AND spread. Right "
    "panel: energy in acquisition order; there is no trend over 10,000 runs, so there is no drift to correct. "
    "Decisions: Welch's t-test (does not assume equal variances), no detrending, and every flagged leak must "
    "replicate in both halves of the recording."),
    section="Data Description and EDA",
    takeaway="The fixed and random groups differ in spread, and the recording is stable, so Welch's t-test with a both-halves rule.")
picture(s, "fig_energy_drift.png", 0.5, 1.2, w=5.4)
cards = [
    ("Plot", NAVY, "Trace energy per group (left) and energy vs. acquisition order (right); decoder, 10,000 traces per group."),
    ("Insight", TEAL, "Fixed group is shifted and narrower: means **and** variances differ. No trend across runs: no drift."),
    ("Decision", RUST, "Use **Welch's** t-test, not Student's (Welch, 1947); no detrending; flag a leak only if it repeats in both halves."),
]
y = 1.2
for head, col, body in cards:
    card(s, 6.05, y, 3.45, 1.15, head, body, accent=col, size=9.5, head_size=11)
    y += 1.22
textbox(s, 0.5, 3.5, 5.4, 0.28, [("**Other EDA-driven decisions**", None)], size=10, bullets=False)
textbox(s, 0.5, 3.78, 5.4, 1.1, [
    "Byte HW explains < 1% of variance (|r| <= 0.11) → model-free TVLA, not CPA",
    "Fixed group holds one secret → attacks scored on held-out random-group traces",
    "Information at few points (max SNR 0.043) → 40 POIs chosen on training data only",
], size=9.5, space=2)

# ------------------------------------------------------------------ N9 pipeline + experimental setup (merged)
s = content_slide("Data Pipeline and Experimental Setup", 0, (
    "25 s (skim). Left: data rules. Broken traces are removed, never imputed; 3 outliers were kept because removing "
    "them did not change the result; scaling only for the attack models, fitted on training data only. Right: one "
    "fixed-seed 80/20 split for the attacks, and two acquisition-order halves for TVLA replication. Full detail in "
    "the backup slides."),
    section="Data Description and EDA",
    takeaway="Remove, don't impute; scale only for the attack models; one fixed-seed 80/20 split; TVLA in two halves.")
table(s, 0.5, 1.2, 4.75, [
    ["Step", "Rule", "Result"],
    ["Missing / non-finite", "Drop trace; never impute", "0 found"],
    ["Duplicates, clipping", "MD5 per trace; ADC-limit check", "0 found"],
    ["Outliers", "Robust z (median, MAD) > 5 on trace energy", "3 (0.03%), kept: result unchanged"],
    ["Scaling: TVLA", "None (t is unit-free); 2nd order = centred square", "n/a"],
    ["Scaling: attacks", "StandardScaler fitted on training set only", "No test-set leakage"],
    ["Large files", "h5py chunks, one-pass running sums", "1–9 GB streamed"],
], [1.3, 2.05, 1.4], size=9, row_h=0.47, left=True, row_heights=[0.32] + [0.5] * 6)
textbox(s, 5.45, 1.15, 4.1, 0.28, [("**Attack split (random group, per block)**", None)], size=10, bullets=False)
rect(s, 5.45, 1.5, 2.55, 0.5, NAVY); rect(s, 8.0, 1.5, 0.35, 0.5, BLUE); rect(s, 8.35, 1.5, 1.15, 0.5, RUST)
textbox(s, 5.45, 1.6, 2.55, 0.3, [("Train 7,200", None)], size=10, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 7.95, 1.6, 0.45, 0.3, [("Val", None)], size=8.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 8.35, 1.6, 1.15, 0.3, [("Test 2,000", None)], size=9.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 5.45, 2.05, 4.05, 0.5, [("Fixed seed; POIs, scaler and models fitted on training data only; MLP uses "
        "the 10% validation part for early stopping", None)], size=9, bullets=False, color=GREY)
textbox(s, 5.45, 2.7, 4.1, 0.28, [("**TVLA split (fixed vs. random)**", None)], size=10, bullets=False)
rect(s, 5.45, 3.05, 2.0, 0.45, TEAL); rect(s, 7.45, 3.05, 2.05, 0.45, RGBColor(0x5F, 0xBF, 0xB2))
textbox(s, 5.45, 3.12, 2.0, 0.3, [("Half A", None)], size=9.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 7.45, 3.12, 2.05, 0.3, [("Half B", None)], size=9.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 5.45, 3.58, 4.05, 1.3, [
    "A point counts only if |t| > 4.5 with the same sign in both halves",
    "RQ1: 10,000 / group; RQ4: 100k–1M / group (+ matched 10k)",
    "Python 3.11, CPU only, fixed seeds",
], size=9.5, space=3)

# ------------------------------------------------------------------ M11 architecture diagram
s = content_slide("Architecture / Workflow: End-to-End Pipeline", 0, (
    "50 s. Left column: data comes from Zenodo, is streamed and verified with MD5, and passes the quality rules. "
    "Then two lanes. Lane A (teal) is leak detection for RQ1 and RQ4: first- and second-order TVLA with the both-"
    "halves rule. Lane B (orange) is the attack lane for RQ2 and RQ3: an 80/20 split, points of interest and scaling "
    "fitted on training data only, the template and MLP models, and the evaluation. The dashed box is the negative "
    "control. Both lanes feed the results and the mask-first ranking, published on GitHub."),
    section="Architecture / Workflow",
    takeaway="Two lanes from one verified data source: leak detection (RQ1, RQ4) and attacks (RQ2, RQ3).")
GDATA, GPREP, GOUT = GREY, NAVY, INK
node(s, 0.5, 1.2, 1.75, 0.62, "Zenodo HDF5\n8 files · 23.6 GB", fill=GDATA, size=10)
node(s, 0.5, 2.1, 1.75, 0.62, "Ingest and verify\nh5py chunks · MD5", fill=GPREP, size=10)
node(s, 0.5, 3.0, 1.75, 0.8, "Quality control\nmissing · duplicates · clipping · outliers · drift", fill=GPREP, size=10)
arrow(s, 1.375, 1.82, 1.375, 2.08); arrow(s, 1.375, 2.72, 1.375, 2.98)
tb = textbox(s, 2.7, 1.12, 6.7, 0.25, [("**Lane A · Leak detection → RQ1, RQ4**", None)], size=9.5, bullets=False, color=TEAL)
tb = textbox(s, 2.7, 2.37, 6.7, 0.25, [("**Lane B · Attacks → RQ2, RQ3**", None)], size=9.5, bullets=False, color=RUST)
xs = [2.7, 4.43, 6.16, 7.89]
A = ["Fixed vs. random\nsplit into halves A / B", "TVLA 1st order\nWelch t per point",
     "TVLA 2nd order\ncentred square", "Flag leak\n|t| > 4.5 in both halves"]
B = ["Random group\n80 / 20 split, fixed seed", "40 POIs (SNR)\n+ StandardScaler, train only",
     "Models\nTemplate (LDA) · MLP", "Evaluate\naccuracy · PI · permutation · McNemar"]
for i, x in enumerate(xs):
    node(s, x, 1.4, 1.5, 0.72, A[i], fill=TEAL, size=9.5)
    node(s, x, 2.65, 1.5, 0.72, B[i], fill=RUST if i < 3 else BLUE, size=9.5)
    if i:
        arrow(s, xs[i - 1] + 1.5, 1.76, x - 0.02, 1.76)
        arrow(s, xs[i - 1] + 1.5, 3.01, x - 0.02, 3.01)
polyline(s, [(2.25, 3.3), (2.47, 3.3), (2.47, 1.76), (2.68, 1.76)], color=GREY, width=1.75, head=True)
polyline(s, [(2.47, 3.01), (2.68, 3.01)], color=GREY, width=1.75, head=True)
node(s, 6.16, 3.6, 1.5, 0.55, "Negative control\nshuffled labels · 100 refits", fill=None, color=INK, size=9,
     line=BLUE, dash=True)
arrow(s, 7.66, 3.88, 8.4, 3.39, color=BLUE, width=1.25, dash=True)
node(s, 7.89, 4.25, 1.5, 0.6, "Results\nmask-first ranking", fill=GOUT, size=9.5)
node(s, 6.16, 4.25, 1.5, 0.6, "Deliverables\nreport · deck · GitHub", fill=GOUT, size=9.5)
arrow(s, 8.64, 3.37, 8.64, 4.23)
polyline(s, [(9.39, 1.76), (9.6, 1.76), (9.6, 4.55), (9.41, 4.55)], color=GREY, width=1.75, head=True)
arrow(s, 7.89, 4.55, 7.68, 4.55)
# legend
rect(s, 0.5, 4.0, 5.45, 0.88, PALE, line=RGBColor(0xC8, 0xCE, 0xD4))
textbox(s, 0.58, 4.02, 1.0, 0.25, [("**Legend**", None)], size=9, bullets=False)
leg = [(GDATA, "Data source"), (GPREP, "Preparation"), (TEAL, "Leak detection"),
       (RUST, "Attack modelling"), (BLUE, "Evaluation / control"), (GOUT, "Output")]
for k, (col, lab) in enumerate(leg):
    lx = 0.6 + (k % 3) * 1.78
    ly = 4.3 + (k // 3) * 0.27
    rect(s, lx, ly + 0.04, 0.16, 0.14, col)
    textbox(s, lx + 0.2, ly - 0.02, 1.5, 0.25, [(lab, None)], size=8.5, bullets=False)
textbox(s, 1.6, 4.02, 4.3, 0.25, [("solid arrow = data flow · dashed = validation / control", None)],
        size=8.5, bullets=False, color=GREY)

# ------------------------------------------------------------------ N11 model choice + math + complexity (merged)
s = content_slide("Model Building: Model Choice, Math and Complexity", 0, (
    "40 s. One row per model. TVLA is the standard model-free leak test; its t-statistic is the gap between the "
    "group means in standard errors, computed in one pass. The template attack is the strongest classical profiled "
    "attack; a pooled covariance makes it LDA. The MLP is the standard machine-learning baseline with about 14 "
    "thousand weights. McNemar compares the two attacks on the same traces. Rejected alternatives are listed at the "
    "bottom; details in backup."),
    section="Model Building",
    takeaway="Each model is the literature standard for its question; all are cheap enough to run on a CPU.")
table(s, 0.5, 1.2, 9.0, [
    ["Model (RQ)", "Why chosen (literature)", "Core math", "Complexity"],
    ["**Welch TVLA**, 1st + 2nd order (RQ1, RQ4)", "Model-free; unequal variances (EDA); standard leak test "
     "(Goodwill et al., 2011; Schneider & Moradi, 2015)", "t = (μ_F − μ_R) / √(s_F²/n_F + s_R²/n_R); 2nd order "
     "uses (x − μ_group)²", "O(N·T) time, O(T) memory; one pass over 1M traces"],
    ["**Template**, pooled Σ = LDA (RQ2)", "Strongest classical profiled attack (Chari et al., 2003); pooled Σ "
     "stable for rare HW classes", "score_c = log π_c − ½ (x − μ_c)ᵀ Σ⁻¹ (x − μ_c); 9 classes, 40 POIs",
     "Fit O(N·P²); predict O(K·P²); 0.2 s"],
    ["**MLP (128, 64)** (RQ2, RQ3)", "Learns nonlinear and 2nd-order POI combinations (Prouff et al., 2018)",
     "40 → 128 → 64 → 9, ReLU, softmax, cross-entropy; 14,089 weights", "O(epochs · N · W); 3.8 s"],
    ["**McNemar test** (RQ3)", "Both models scored on the same 2,000 traces (McNemar, 1947)",
     "χ² = (|b − c| − 1)² / (b + c)", "O(n)"],
], [2.0, 2.75, 2.65, 1.6], size=9, row_h=0.6, left=True, row_heights=[0.32, 0.78, 0.7, 0.62, 0.55])
callout(s, 0.5, 4.3, 9.0, 0.55, "**Rejected:** CPA (needs a leakage model; byte HW |r| <= 0.11) · per-class covariance "
        "(only ≈ 31 traces for HW 0 or 8) · CNN (needs long aligned raw traces; future work)",
        fill=PALE, size=10, color=INK)

# ------------------------------------------------------------------ N12 tuning + edge cases + metrics (merged)
s = content_slide("Model Building: Tuning, Edge Cases and Metrics", 0, (
    "25 s (skim). Settings were fixed in advance, not tuned on test data; each trades a little flexibility for "
    "robustness. Edge cases: class imbalance, the single fixed secret and very large files. Right: what each metric "
    "means. Leakage metrics ask 'does it leak?'; attack metrics ask 'can it be exploited?'."),
    section="Model Building",
    takeaway="Settings fixed in advance; leakage metrics ask 'does it leak?', attack metrics 'can it be exploited?'.")
table(s, 0.5, 1.2, 4.6, [
    ["Choice", "Setting", "Trade-off / reason"],
    ["Leak threshold", "|t| > 4.5, both halves", "p < .05 would give ≈ 132 false alarms per trace"],
    ["Points of interest", "40 = 20 + 20 (1st / 2nd-order SNR)", "More POIs add noise dimensions"],
    ["Template Σ", "Pooled (LDA)", "Stable; loses class-specific noise shape"],
    ["MLP", "(128, 64), Adam, early stopping", "14k weights for 7,200 training traces"],
    ["Edge: imbalance", "Majority baseline 27%, PI", "Guessing HW = 4 already scores 27%"],
    ["Edge: one fixed secret", "Counted as one trial", "Avoids false '100% success'"],
], [1.15, 1.6, 1.85], size=8.5, row_h=0.47, left=True, row_heights=[0.32] + [0.52] * 6)
table(s, 5.25, 1.2, 4.25, [
    ["Metric", "Formula", "Meaning"],
    ["|t| (Welch)", "(μ_F − μ_R) / SE", "Mean gap in standard errors; > 4.5 = leak"],
    ["Effect size d", "(μ_F − μ_R) / s_pooled", "Leak size, independent of N"],
    ["Accuracy vs. baseline", "correct / n vs. largest class", "Beats always guessing HW = 4?"],
    ["Perceived information", "H(Y) + (1/n) Σ log₂ p̂(yᵢ | xᵢ)", "Bits learned per trace; > 0 = learning"],
    ["Permutation p", "(1 + #{PI_null ≥ PI}) / (1 + B)", "Chance level with shuffled labels"],
    ["McNemar χ²", "(|b − c| − 1)² / (b + c)", "Two models differ on the same traces?"],
], [1.1, 1.65, 1.5], size=8.5, row_h=0.47, left=True, row_heights=[0.32] + [0.52] * 6)

# ------------------------------------------------------------------ X2 MLP configuration sweep (faculty feedback)
s = content_slide("Model Building: MLP Configuration Experiments", 0, (
    "Faculty feedback: try more MLP configurations. Seven configurations, from 3 thousand to 186 thousand weights, "
    "with different regularisation, activation and learning rate, each trained with 3 seeds on the three unprotected "
    "component blocks: 63 runs, same split and points of interest as the main study. None of the 63 runs beats the "
    "majority baseline significantly and none has perceived information above zero. The biggest network comes "
    "closest to zero but only matches the baseline (best accuracy 0.280 vs 0.279, p = .45). The learning curve "
    "shows more profiling data only moves the models from over-confident towards zero. Conclusion: model capacity "
    "is not the bottleneck; the byte-level label is."),
    section="Model Building",
    takeaway="7 MLP configurations × 3 seeds × 3 blocks = 63 runs: none beats the baseline or reaches PI > 0.")
picture(s, "fig_mlp_sweep.png", 0.45, 1.1, w=5.55)
table(s, 6.2, 1.15, 3.3, [
    ["Config", "Weights", "Acc. − base", "Mean PI"],
    ["Template", "—", "−0.010", "−0.068"],
    ["A (64)", "3,209", "−0.022", "−0.081"],
    ["B (128,64)*", "14,089", "−0.023", "−0.113"],
    ["C (256,128)", "44,553", "−0.014", "−0.062"],
    ["D (512,256,128)", "186,377", "−0.013", "−0.048"],
    ["E B + L2 1e-2", "14,089", "−0.021", "−0.096"],
    ["F B + tanh", "14,089", "−0.019", "−0.054"],
    ["G C + lr 1e-4", "44,553", "−0.016", "−0.072"],
], [1.15, 0.7, 0.75, 0.7], size=8, row_h=0.25)
textbox(s, 6.2, 3.45, 3.3, 0.3, [("*B = main-study model. Means over 3 blocks × 3 seeds.", None)],
        size=8, bullets=False, color=GREY)
callout(s, 0.5, 3.95, 9.0, 0.92,
        "**Result:** 0 of 63 runs beats the majority baseline (p < .05) and 0 of 63 has PI > 0. The largest network "
        "comes closest (best PI −0.013) but only matches the baseline (0.280 vs. 0.279, p = .45). Seed-to-seed spread "
        "(up to ±0.02 accuracy) exceeds the effect of network size. **Capacity is not the bottleneck; the byte-level "
        "label is.**", fill=PALE, size=10, color=INK)

# ------------------------------------------------------------------ M17 results RQ1 + RQ4
s = content_slide("Results: Leakage Before and After Masking (RQ1, RQ4)", 0, (
    "60 s. Orange bars: unprotected design, 10,000 traces per group. Every block crosses the 4.5 line; the "
    "comparison block reaches |t| = 90 at first order and 179 at second order. Teal bars: masked design with 10 to "
    "100 times more traces; every block stays below 4.5 at both orders. The table gives the exact numbers. The test "
    "could detect an effect as small as d = 0.0087, and the same result holds at a matched 10,000 traces."),
    section="Results",
    takeaway="Every unprotected block leaks (up to |t| = 90.4); after masking, 0 points cross 4.5 at either order.")
picture(s, "fig_rq4_unprot_vs_masked.png", 0.4, 1.2, w=5.1)
table(s, 5.6, 1.2, 3.9, [
    ["Block", "Unprot. max |t| 1st / 2nd", "Leaking cycles", "Masked max |t| 1st / 2nd", "Masked flagged"],
    ["Full design", "17.9 / 5.7", "41 / 2,860", "3.4 / 4.3", "0"],
    ["Decoder", "33.4 / 10.5", "116 / 264", "2.6 / 2.8", "0"],
    ["CBD sampler", "17.4 / 5.7", "39 / 59", "3.6 / 4.0", "0"],
    ["Comparison", "90.4 / 178.6", "169 / 367", "3.5 / 2.8", "0"],
], [0.85, 0.85, 0.75, 0.85, 0.6], size=8.5, row_h=0.36, row_heights=[0.55, 0.36, 0.36, 0.36, 0.36])
textbox(s, 5.6, 3.3, 3.9, 1.6, [
    "**RQ1:** H0 rejected in 4 / 4 blocks; leaks replicate in both halves (not drift)",
    "**RQ4:** fail to reject H0 in 4 / 4; masked traces/group: 100k (full), 1M (blocks)",
    "Sensitive to d ≥ 0.0087; also 0 flagged at a matched 10,000",
], size=9.5, space=3)
textbox(s, 0.4, 3.6, 5.1, 0.3, [("Log scale; dashed line = |t| = 4.5. Orange = unprotected, teal = masked.", None)],
        size=8.5, bullets=False, color=GREY)

# ------------------------------------------------------------------ M18 results RQ2 + RQ3
s = content_slide("Results: Attack Success (RQ2, RQ3)", 0, (
    "60 s. On 2,000 held-out traces no model beats always guessing the most common Hamming weight, and perceived "
    "information is at or below zero for every block, with permutation p = 1.00. The MLP never beats the template; "
    "the one significant McNemar result (full design) favours the template, and both models are at chance there. "
    "Reason: one byte's Hamming weight explains under 1% of the power variance, so leakage that TVLA sees clearly is "
    "not enough for single-trace byte recovery."),
    section="Results",
    takeaway="Leakage did not become an attack: PI <= 0 everywhere, and the MLP never beats the template.")
picture(s, "fig_rq2_perceived_information.png", 0.4, 1.2, w=4.35)
table(s, 4.85, 1.2, 4.65, [
    ["Block (byte)", "Templ. acc.", "MLP acc.", "Base-line", "Template PI [95% CI]", "Perm. p", "McN. p"],
    ["Full (767)", ".278", ".258", ".280", "−0.037 [−0.091, 0.012]", "1.00", ".021"],
    ["Decoder (0)", ".262", ".253", ".279", "−0.053 [−0.101, −0.003]", "1.00", ".363"],
    ["CBD (0)", ".273", ".260", ".271", "−0.092 [−0.154, −0.034]", "1.00", ".235"],
    ["Comparison (12)", ".255", ".252", ".269", "−0.058 [−0.116, −0.007]", "1.00", ".768"],
], [0.9, 0.5, 0.45, 0.45, 1.35, 0.5, 0.5], size=8.5, row_h=0.36, row_heights=[0.5, 0.36, 0.36, 0.36, 0.36])
textbox(s, 4.85, 3.2, 4.65, 1.7, [
    "**RQ2:** fail to reject H0 in 4 / 4 (PI <= 0, both models)",
    "**RQ3:** fail to reject in 3 / 4; full design p = .021 favours the template, both at chance",
    "**Why:** byte Hamming weight explains < 1% of power variance (max |r| = 0.11)",
], size=9.5, space=3)

# ------------------------------------------------------------------ M19 implementation: deployment + stakeholders
s = content_slide("Implementation and User Benefit: Deployment and Stakeholders", 0, (
    "70 s. How it is used: the scripts become a leakage-check job in a hardware team's build process. After a design "
    "change, traces are captured from an FPGA prototype with fixed and random inputs, the job runs quality control, "
    "first- and second-order TVLA and the attack checks, and produces a report with a pass/fail gate and a mask-first "
    "ranking. The scripts exist today; packaging them as a CI job is the proposed next step. Five stakeholder groups "
    "benefit, from designers to certification labs and buyers of PQC IP."),
    section="Implementation and User Benefit",
    takeaway="Packaged as an automated leak gate in the hardware build flow, serving five stakeholder groups.")
steps = [("1  Design change", "RTL / IP commit", GREY),
         ("2  Capture traces", "FPGA prototype, fixed + random, interleaved", NAVY),
         ("3  Pipeline job (CLI / CI)", "QC → TVLA 1st + 2nd → attack checks", TEAL),
         ("4  Leakage report", "pass/fail gate, t-plots, mask-first ranking", RUST),
         ("5  Act", "designer fixes; lab pre-assesses", INK)]
y = 1.2
for i, (h, sub, col) in enumerate(steps):
    node(s, 0.5, y, 3.3, 0.55, h + "\n" + sub, fill=col, size=10)
    if i < 4:
        arrow(s, 2.15, y + 0.55, 2.15, y + 0.68)
    y += 0.7
textbox(s, 0.5, 4.72, 3.3, 0.25, [("Scripts exist today; CI packaging = proposed next step", None)],
        size=8.5, bullets=False, color=GREY)
table(s, 4.0, 1.2, 5.5, [
    ["Stakeholder", "Uses it for", "Value"],
    ["Hardware designers", "Per-block mask-first ranking", "Spend masking area where leaks are (comparison, decoder)"],
    ["Product security / CI engineers", "Automatic leak gate on each build", "Regressions caught before tape-out"],
    ["Evaluation and certification labs", "ISO/IEC 17825-style 1st + 2nd-order evidence with N and controls",
     "Faster, reproducible pre-assessment"],
    ["Researchers and educators", "Open, validated scripts on public data", "Baseline to extend (coefficient models, CNN)"],
    ["Managers and buyers of PQC IP", "Independent check of vendor claims", "Evidence for go / no-go on masking cost"],
], [1.45, 2.0, 2.05], size=9, row_h=0.58, left=True, row_heights=[0.32, 0.62, 0.58, 0.75, 0.62, 0.62])

# ------------------------------------------------------------------ M20 real-world use case + impact
s = content_slide("Implementation and User Benefit: Real-World Use Case", 0, (
    "60 s. Use case: a secure-element vendor adding ML-KEM to a smart-card or IoT chip. They prototype on an FPGA, "
    "capture traces, run this pipeline, and read the report: here, the comparison block and decoder leak most, and "
    "the masked build shows nothing at first or second order. They mask those blocks first and hand the evidence to "
    "the evaluation lab. Impact: leaks of the KyberSlash or EUCLEAK kind are caught before shipping, masking cost "
    "goes where it is needed, and anyone can re-check vendor claims independently."),
    section="Implementation and User Benefit",
    takeaway="A secure-element vendor uses the pipeline to find, fix and document leaks before shipping ML-KEM.")
callout(s, 0.5, 1.2, 9.0, 0.48, "**Scenario:** a secure-element vendor adds FIPS 203 ML-KEM (NIST, 2024) to a smart-card / IoT chip "
        "and must show side-channel resistance before release.", fill=PALE, size=11, color=INK)
flow = [("Prototype and capture", "10k traces/group unprotected; up to 1M masked"),
        ("Run the pipeline", "QC, TVLA 1st + 2nd order, template and MLP checks"),
        ("Read the report", "Comparison and decoder leak most; masked build: 0 flagged"),
        ("Act", "Mask those blocks first; give evidence to the lab")]
for i, (h, sub) in enumerate(flow):
    x = 0.5 + i * 2.3
    node(s, x, 1.85, 2.05, 0.85, h + "\n" + sub, fill=[NAVY, TEAL, RUST, INK][i], size=10)
    if i < 3:
        arrow(s, x + 2.05, 2.27, x + 2.28, 2.27)
card(s, 0.5, 2.9, 2.9, 1.3, "Risk reduced", [
    "Catches leaks of the kind behind KyberSlash and EUCLEAK before release (Bernstein et al., 2025; Roche, 2024)"],
    accent=RUST, size=10)
card(s, 3.55, 2.9, 2.9, 1.3, "Cost focused", [
    "Masking adds area and delay (Camacho-Ruiz et al., 2026); the |t| ranking shows which blocks need it first"],
    accent=TEAL, size=10)
card(s, 6.6, 2.9, 2.9, 1.3, "Trust built", [
    "Independent, reproducible evidence: this study adds 2nd-order tests and attacks to the published 1st-order "
    "evaluation (Dobias et al., 2026a)"], accent=NAVY, size=10)
callout(s, 0.5, 4.32, 9.0, 0.53, "**Measured impact on this design:** leaking clock cycles 41–169 per block → 0; "
        "max |t| 90.4 → 3.6; leaks as small as d = 0.0087 would have been detected.", fill=NAVY, size=10.5)

# ------------------------------------------------------------------ N17 conclusion + reliability (merged)
s = content_slide("Conclusion: Answers, Reliability and Future Work", 0, (
    "45 s. One line per research question. Then why the results can be trusted (replication, validated code, "
    "negative and positive controls, N above the power-analysis minimum), the main limits (one FPGA design, "
    "ML-KEM-512 only, byte-level labels) and future work. Close with: mask the comparison block and decoder first."),
    section="Conclusion",
    takeaway="Leakage is real, not exploitable at byte level, and removed by masking: mask comparison and decoder first.")
table(s, 0.5, 1.2, 9.0, [
    ["RQ", "Decision", "Answer"],
    ["RQ1 Where does it leak?", "Reject H0", "All 4 unprotected blocks leak; comparison block most (|t| = 90.4)"],
    ["RQ2 Can the secret be recovered?", "Fail to reject", "No: PI <= 0 on held-out traces (permutation p = 1.00)"],
    ["RQ3 Does ML beat classical?", "Fail to reject", "No: 7 MLP configs (63 runs) never beat template or baseline"],
    ["RQ4 Does masking work?", "Fail to reject", "Yes: 0 flagged points at 1st and 2nd order, up to 1M traces / group"],
], [2.45, 1.3, 5.25], size=9, row_h=0.3, left=True, highlight_col=1)
card(s, 0.5, 2.9, 2.9, 1.35, "Reliability", [
    "Leaks replicate in both halves; code = SciPy",
    "Negative + positive controls; N above minimum",
], accent=TEAL, size=9, head_size=11, bullets=True)
card(s, 3.55, 2.9, 2.9, 1.35, "Generalizability limits", [
    "One FPGA design; ML-KEM-512 only",
    "Byte labels; a TVLA pass ≠ proof (Standaert, 2019)",
], accent=RUST, size=9, head_size=11, bullets=True)
card(s, 6.6, 2.9, 2.9, 1.35, "Future work", [
    "Coefficient-level labels; NLP-style sequence models (CNN / LSTM / Transformer)",
    "Large-file runs (full design, masked 1M; scripts ready); PQC test vectors (Keysight Technologies, 2025)",
], accent=NAVY, size=9, head_size=11, bullets=True)
callout(s, 0.5, 4.33, 9.0, 0.55, "**Self-review gaps:** content: RQ3 moved from guessing entropy to McNemar (documented "
        "deviation) · APA: 2018 ASCAD paper corrected to Prouff et al.  ·  Code: " + GITHUB, fill=PALE, size=9, color=INK)

# ------------------------------------------------------------------ M23-24 bibliography (APA 7)
REFS = [
    "Bernstein, D. J., Bhargavan, K., Bhasin, S., Chattopadhyay, A., Chia, T. K., Kannwischer, M. J., Kiefer, F., "
    "Paiva, T. B., Ravi, P., & Tamvada, G. (2025). KyberSlash: Exploiting secret-dependent division timings in Kyber "
    "implementations. __IACR Transactions on Cryptographic Hardware and Embedded Systems, 2025__(2), 209–234. "
    "https://doi.org/10.46586/tches.v2025.i2.209-234",
    "Bisheh-Niasar, M., Karabulut, E., Upadhyayula, K., Norris, M., & Pillilli, B. (2026). __Adams Bridge (V2.0) "
    "accelerator: Bridging the post-quantum transition__ (Cryptology ePrint Archive, Paper 2026/256). "
    "https://eprint.iacr.org/2026/256",
    "Brier, E., Clavier, C., & Olivier, F. (2004). Correlation power analysis with a leakage model. In M. Joye & "
    "J.-J. Quisquater (Eds.), __Cryptographic hardware and embedded systems – CHES 2004__ (pp. 16–29). Springer. "
    "https://doi.org/10.1007/978-3-540-28632-5_2",
    "Buschkowski, F., Höher, N., Sasdrich, P., & Güneysu, T. (2026). __A billion hard CRYSTALS: Automated design "
    "space exploration of mixed-domain masking for PQC in hardware__ (Cryptology ePrint Archive, Paper 2026/1265). "
    "https://eprint.iacr.org/2026/1265",
    "Camacho-Ruiz, E., Navarro-Torrero, P., & Cabrera Aldaya, A. (2026). A framework for designing high-order "
    "side-channel protected hardware implementations of ML-KEM. __IACR Transactions on Cryptographic Hardware and "
    "Embedded Systems, 2026__(2), 272–295. https://doi.org/10.46586/tches.v2026.i2.272-295",
    "Chari, S., Rao, J. R., & Rohatgi, P. (2003). Template attacks. In B. S. Kaliski Jr., Ç. K. Koç, & C. Paar "
    "(Eds.), __Cryptographic hardware and embedded systems – CHES 2002__ (pp. 13–28). Springer. "
    "https://doi.org/10.1007/3-540-36400-5_3",
    "Cohen, J. (1988). __Statistical power analysis for the behavioral sciences__ (2nd ed.). Lawrence Erlbaum "
    "Associates.",
    "Dobias, P., Aikata, A., Rezaeezade, A., Batina, L., Malina, L., & Gerlich, T. (2026a). Two birds, one mask: "
    "Side-channel-resistant unified hardware for ML-DSA and ML-KEM. __PeerJ Computer Science, 12__, Article e4003. "
    "https://doi.org/10.7717/peerj-cs.4003",
    "Dobias, P., Aikata, A., Rezaeezade, A., Batina, L., Malina, L., & Gerlich, T. (2026b). __Two birds, one mask: "
    "Side-channel-resistant unified hardware for ML-DSA and ML-KEM (source code and datasets)__ (Version 3) "
    "[Data set]. Zenodo. https://doi.org/10.5281/zenodo.19688865",
    "Goodwill, G. (2017, May). __Avoiding falsely passing a device in TVLA testing__ [Conference presentation]. "
    "International Cryptographic Module Conference. https://icmconference.org/wp-content/uploads/A32c-Goodwill-1.pdf",
    "Goodwill, G., Jun, B., Jaffe, J., & Rohatgi, P. (2011, September). __A testing methodology for side-channel "
    "resistance validation__ [Paper presentation]. NIST Non-Invasive Attack Testing Workshop, Nara, Japan.",
    "He, M., Park, J., Nahiyan, A., Vassilev, A., Jin, Y., & Tehranipoor, M. (2019). RTL-PSC: Automated power "
    "side-channel leakage assessment at register-transfer level. In __2019 IEEE 37th VLSI Test Symposium (VTS)__. "
    "IEEE.",
    "International Organization for Standardization. (2016). __Information technology — Security techniques — "
    "Testing methods for the mitigation of non-invasive attack classes against cryptographic modules__ (ISO/IEC "
    "Standard No. 17825:2016).",
    "International Organization for Standardization. (2024). __Information technology — Security techniques — "
    "Testing methods for the mitigation of non-invasive attack classes against cryptographic modules__ (ISO/IEC "
    "Standard No. 17825:2024). https://www.iso.org/standard/82422.html",
    "Ishai, Y., Sahai, A., & Wagner, D. (2003). Private circuits: Securing hardware against probing attacks. In "
    "D. Boneh (Ed.), __Advances in cryptology – CRYPTO 2003__ (pp. 463–481). Springer. "
    "https://doi.org/10.1007/978-3-540-45146-4_27",
    "Keysight Technologies. (2025, July 22). Rethinking TVLA for post-quantum cryptography: Toward meaningful leakage "
    "detection. __Keysight Blogs__. https://www.keysight.com/blogs/en/tech/nwvs/2025/07/22/rethinking-tvla-for-post-"
    "quantum-cryptography-toward-meaningful-leakage-detection",
    "Kocher, P., Jaffe, J., & Jun, B. (1999). Differential power analysis. In M. Wiener (Ed.), __Advances in "
    "cryptology – CRYPTO '99__ (pp. 388–397). Springer. https://doi.org/10.1007/3-540-48405-1_25",
    "McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. "
    "__Psychometrika, 12__(2), 153–157. https://doi.org/10.1007/BF02295996",
    "National Institute of Standards and Technology. (2024). __Module-lattice-based key-encapsulation mechanism "
    "standard__ (Federal Information Processing Standards Publication 203). U.S. Department of Commerce. "
    "https://doi.org/10.6028/NIST.FIPS.203",
    "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., "
    "Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, É. "
    "(2011). Scikit-learn: Machine learning in Python. __Journal of Machine Learning Research, 12__, 2825–2830.",
    "Prouff, E., Strullu, R., Benadjila, R., Cagli, E., & Dumas, C. (2018). __Study of deep learning techniques for "
    "side-channel analysis and introduction to ASCAD database__ (Cryptology ePrint Archive, Paper 2018/053). "
    "https://eprint.iacr.org/2018/053",
    "Ranney, D., Makaram, Y. I., Ding, A. A., & Fei, Y. (2026). __Exploring side-channel protections in hardware "
    "implementations of PQC ML-KEM verification__ (arXiv:2606.31681). arXiv. https://doi.org/10.48550/arXiv.2606.31681",
    "Roche, T. (2024). __EUCLEAK: Side-channel attack on the YubiKey 5 series__ (Cryptology ePrint Archive, Paper "
    "2024/1380). https://eprint.iacr.org/2024/1380",
    "Schneider, T., & Moradi, A. (2015). Leakage assessment methodology: A clear roadmap for side-channel "
    "evaluations. In T. Güneysu & H. Handschuh (Eds.), __Cryptographic hardware and embedded systems – CHES 2015__ "
    "(pp. 495–513). Springer. https://doi.org/10.1007/978-3-662-48324-4_25",
    "Standaert, F.-X. (2019). How (not) to use Welch's t-test in side-channel security evaluations. In B. Bilgin & "
    "J.-B. Fischer (Eds.), __Smart card research and advanced applications: CARDIS 2018__ (pp. 65–79). Springer. "
    "https://doi.org/10.1007/978-3-030-15462-2_5",
    "Welch, B. L. (1947). The generalization of \"Student's\" problem when several different population variances "
    "are involved. __Biometrika, 34__(1–2), 28–35. https://doi.org/10.1093/biomet/34.1-2.28",
]
assert REFS == sorted(REFS, key=lambda r: r.replace("__", "").lower()), "references must be alphabetical"
chunks = [REFS[:9], REFS[9:18], REFS[18:]]
for k, chunk in enumerate(chunks, 1):
    s = content_slide(f"Bibliography ({k} / {len(chunks)})", 0,
                      "APA 7 reference list, alphabetical, hanging indent. All sources are cited in the slides.",
                      section="Bibliography")
    tb = textbox(s, 0.5, 1.0, 9.0, 4.0, [(r, None) for r in chunk], size=9, space=4, bullets=False)
    for p in tb.text_frame.paragraphs:
        p._p.get_or_add_pPr().set("marL", "320000")
        p._p.get_or_add_pPr().set("indent", "-320000")

# ================================================================== BACKUP SECTION
s = prs.slides.add_slide(L_SECTION)
for ph in s.placeholders:
    if ph.placeholder_format.idx == 0:
        ph.text_frame.text = "Backup Slides"
        r_ = ph.text_frame.paragraphs[0].runs[0]; r_.font.name = TITLE_FONT
tb = s.shapes.add_textbox(Inches(0.8), Inches(3.3), Inches(8.4), Inches(0.9))
tb.text_frame.word_wrap = True
rich(tb.text_frame.paragraphs[0], "Detailed explanations, per-RQ slides, decision log and glossary, for questions "
     "after the 15-minute talk.", 13, WHITE)
s.notes_slide.notes_text_frame.text = "Backup material for Q&A."


# ================= BACKUP: Q&A explanations (prepared for the 29 Nov presentation)
s = content_slide("Q&A: Power-Analysis Terms in Plain Words", 0, (
    "Reference for questions on slide 7. Fail to reject is not proof of H0; the power analysis is what makes a "
    "'no leak' result meaningful."))
table(s, 0.5, 1.2, 9.0, [
    ["Term", "Plain meaning", "Value in this study"],
    ["H0 / Ha", "'Nothing is happening' vs. what we conclude if evidence is strong", "H0: equal mean power (no leak)"],
    ["α (alpha)", "False-alarm rate: rejecting H0 when it is true", "≈ 6.8 × 10⁻⁶ per point (|t| = 4.5); .05 for RQ2–RQ3"],
    ["β (beta)", "Chance of missing a real effect (Type II error)", "0.05"],
    ["Power (1 − β)", "Chance of detecting an effect that really exists", "0.95 (TVLA), 0.80 (RQ3)"],
    ["Effect size d", "Mean gap ÷ standard deviation; unit-free leak size", "0.1 (RQ1), 0.05 (RQ4); observed up to 1.28"],
    ["z-values", "Points on the normal curve for α and power", "4.5 (α) and 1.645 (power .95)"],
    ["Detectable effect", "Smallest d the available N can catch", "d = 6.145 √(2/n): 0.087 at 10k, 0.0087 at 1M"],
    ["Fail to reject H0", "No evidence found; not proof of no effect", "RQ4: meaningful because d ≥ 0.0087 would be seen"],
], [1.6, 4.1, 3.3], size=9.5, row_h=0.42, left=True)

s = content_slide("Q&A: Drift Check and Negative / Positive Controls", 0, (
    "Energy in acquisition order: each trace's total energy plotted against when it was recorded; a flat band means "
    "the setup did not drift, so flagged leaks are not caused by the equipment changing over time. Controls: "
    "shuffled labels show what chance looks like; the unprotected design shows the pipeline can see a real leak."))
card(s, 0.5, 1.2, 4.4, 3.65, "Energy in acquisition order (EDA)", [
    "**Trace energy:** one number per trace: the mean squared deviation from the trace's own average, i.e. its variance (log scale in the plot)",
    "**Acquisition order:** the order traces were recorded, 1 … 10,000",
    "**Why:** boards warm up and probes shift; drift could fake a fixed-vs-random difference",
    "**Result:** flat band for both groups, so no detrending; both-halves rule as extra guard",
    "Different heights of the two clouds = the leak itself (fixed traces repeat one secret)",
], accent=TEAL, size=10.5, bullets=True)
card(s, 5.1, 1.2, 4.4, 3.65, "Controls used", [
    "**Permutation test (RQ2):** template refitted 100 times on shuffled labels; real PI not better (p = 1.00)",
    "**Fixed-group check:** rank of the true class, real vs. shuffled labels; exposed the first pipeline's "
    "false '100% success' (one secret = one trial)",
    "**False alarms (new):** random-vs-random splits gave 0 detections in 50 subsets at every N",
    "**Positive control:** same pipeline flags |t| = 90 on the unprotected design, so 'no leak' after masking is "
    "not a blind setup",
], accent=NAVY, size=10.5, bullets=True)

s = content_slide("Q&A: The Models and the 40 Points of Interest", 0, (
    "Both models are standard: model types from the side-channel literature, off-the-shelf scikit-learn "
    "implementations, settings fixed in advance. POIs are selected by signal-to-noise ratio on training traces only."))
card(s, 0.5, 1.2, 4.4, 3.65, "Template and MLP are standard", [
    "**Template attack** (Chari et al., 2003): per-class mean at the POIs, Gaussian likelihood; one pooled "
    "covariance = LDA (scikit-learn LinearDiscriminantAnalysis)",
    "Pooled covariance is common practice: rare classes (HW 0 or 8, ≈ 31 traces) cannot support their own Σ",
    "**MLP:** scikit-learn MLPClassifier, 40 → 128 → 64 → 9, ReLU, Adam, early stopping; MLPs are a standard "
    "side-channel baseline (Prouff et al., 2018)",
    "Settings chosen in advance; 6 further MLP configurations tested later (63 runs, none better)",
], accent=RUST, size=10.5, bullets=True)
card(s, 5.1, 1.2, 4.4, 3.65, "How the 40 POIs are chosen", [
    "Sort the 8,000 training traces into 9 classes by HW of the target byte",
    "**1st-order SNR** at each sample: Var(class means) ÷ mean within-class variance; keep top 20",
    "**2nd-order SNR:** same on centred squares (x − mean)²; keep top 20 not already chosen (variance leaks, as in "
    "masking)",
    "40 features → StandardScaler fitted on training data only; test traces never used",
    "Why SNR, not PCA: SNR uses the label; PCA keeps high-variance points that may be pure noise",
], accent=TEAL, size=10.5, bullets=True)

# ================= BACKUP: full detail slides moved from the main section
# ------------------------------------------------------------------ M9 EDA-driven decisions
s = content_slide("EDA: Why Each Decision Was Made", 0, (
    "45 s. Every major analysis decision traces back to something we saw in the data. Two matter most: the byte "
    "Hamming weight explains less than 1% of the power variance, which is why we detect leakage with model-free TVLA "
    "instead of CPA; and the fixed group contains a single secret, which is why attacks are scored on held-out "
    "random-group traces instead of the fixed group."),
    section="Backup",)
table(s, 0.5, 1.2, 9.0, [
    ["EDA observation", "Evidence", "Decision"],
    ["Single traces are noisy; the group gap is small", "Mean-trace gap ≈ ±0.1 SD; max |d| = 0.39",
     "Use group statistics over thousands of traces; N from power analysis"],
    ["Groups differ in spread", "Energy histograms (previous slide)", "Welch t-test, not Student t-test"],
    ["Byte Hamming weight explains little variance", "Max |r| = 0.11 (comparison), 0.05 (full design)",
     "Model-free TVLA for detection (RQ1, RQ4); CPA not used as the leak test"],
    ["Fixed group holds a single secret", "The same 12 input bytes in all 10,000 fixed traces",
     "Score attacks on held-out random-group traces; fixed group = one trial only"],
    ["Information sits at a few points", "Max SNR = 0.043 across 28,600 samples (full design)",
     "40 points of interest (20 by 1st-order + 20 by 2nd-order SNR), chosen on profiling data only"],
    ["Data are clean and stable", "0 missing / duplicate / clipped; 3 energy outliers (0.03%); no drift",
     "Keep all traces in final TVLA; require replication in both halves"],
], [2.6, 2.95, 3.45], size=9.5, row_h=0.5, left=True, row_heights=[0.32, 0.55, 0.45, 0.55, 0.55, 0.55, 0.55])

# ------------------------------------------------------------------ M10 pipeline logic
s = content_slide("Data Pipeline: Missing Values, Outliers and Scaling", 0, (
    "45 s. Missing or broken traces are removed, never imputed, because an imputed power trace would invent signal. "
    "Duplicates are found by hashing each trace. Outliers are flagged with a robust z-score on trace energy; the three "
    "flagged decoder traces were kept because removing them did not change the result. Scaling: none for TVLA (the "
    "t-statistic does not depend on units); for the attacks a StandardScaler is fitted on the profiling set only, so "
    "no information from the test set leaks into training."),
    section="Backup",)
table(s, 0.5, 1.2, 9.0, [
    ["Step", "Rule", "Result", "Rationale"],
    ["Missing / non-finite", "Drop trace if any NaN, Inf or constant", "0 found", "Imputing a power trace would invent signal"],
    ["Clipping", "Drop if > 1% of samples at the ADC limit", "0 found", "Clipped peaks bias the means"],
    ["Duplicates", "MD5 hash per trace; keep the first", "0 found", "Duplicates inflate N and the t-statistic"],
    ["Outliers", "Robust z on trace energy (median, MAD); flag if > 5", "3 traces (decoder, 0.03%)",
     "Kept: decoder leaks with or without them (116 vs. 114 leaking cycles)"],
    ["Scaling: TVLA", "None: raw int8 counts; 2nd order = centred square per group", "n/a",
     "t is unit-free; centring is part of the 2nd-order test"],
    ["Scaling: attacks", "StandardScaler fitted on the profiling set only", "Applied to the test set",
     "Avoids test-set leakage; equal ranges for LDA and MLP"],
    ["Large files", "h5py chunks; one-pass running sums (Welford)", "1–9 GB files streamed", "O(T) memory; same result as SciPy"],
], [1.45, 2.85, 1.65, 3.05], size=9.5, row_h=0.42, left=True, row_heights=[0.32] + [0.45] * 7)
textbox(s, 0.5, 4.62, 9.0, 0.28, [("Drift: trace energy vs. acquisition order shows no trend (EDA slide); "
        "both-halves replication guards against any residual drift.", None)], size=9, bullets=False, color=GREY)

# ------------------------------------------------------------------ M12 model selection
s = content_slide("Model Building: Model Selection and Justification", 0, (
    "50 s. Each model answers one research question and is backed by the literature. TVLA is the standard, model-free "
    "leak test. The Gaussian template attack is the strongest classical profiled attack; we use a pooled covariance, "
    "which is the same as LDA, because rare Hamming-weight classes have too few traces for their own covariance. The "
    "MLP is the standard machine-learning baseline in side-channel work. McNemar compares two models on the same "
    "traces."),
    section="Backup",)
table(s, 0.5, 1.2, 9.0, [
    ["Task (RQ)", "Model chosen", "Why it fits our data", "Literature support", "Alternative rejected"],
    ["Leak detection (RQ1, RQ4)", "Welch TVLA, 1st + 2nd order", "Model-free; unequal variances (EDA); one pass over 1M traces",
     "Goodwill et al. (2011); Schneider & Moradi (2015)", "CPA: needs a leakage model; byte HW r <= 0.11"],
    ["Classical profiled attack (RQ2)", "Gaussian template, pooled covariance (= LDA)",
     "Optimal under Gaussian noise; pooled Σ stable with 8,000 training traces", "Chari et al. (2003)",
     "Per-class Σ: HW 0 or 8 has only ≈ 31 training traces"],
    ["Machine-learning attack (RQ2, RQ3)", "MLP (128, 64)", "Learns nonlinear and 2nd-order combinations of the 40 POIs",
     "Prouff et al. (2018); Pedregosa et al. (2011)", "CNN: needs long aligned raw traces; left to future work"],
    ["Compare two attacks (RQ3)", "McNemar test", "Both models scored on the same 2,000 traces (paired)",
     "McNemar (1947)", "Two-proportion z-test assumes independence"],
    ["Attack evidence (RQ2)", "Perceived information + permutation test", "Sample-level evidence beyond accuracy; "
     "guards against chance", "Standaert (2019): detection is not exploitation",
     "Guessing entropy on fixed group: one secret = one trial"],
], [1.5, 1.6, 2.2, 1.85, 1.85], size=8.5, row_h=0.6, left=True, row_heights=[0.32, 0.66, 0.66, 0.66, 0.6, 0.66])

# ------------------------------------------------------------------ M13 model math
s = content_slide("Model Building: Math, Logic and Complexity", 0, (
    "50 s. TVLA: the t-statistic is the gap between the group means divided by its standard error; second order "
    "first replaces each reading by its squared distance from the group mean. It is computed with running sums, so "
    "time grows linearly with traces times samples and memory only with samples. Template attack: each class has a "
    "mean vector and all share one covariance; the score is a log-likelihood. MLP: 40 inputs, two hidden layers, 9 "
    "outputs, about 14 thousand weights, trained with cross-entropy."),
    section="Backup",)
card(s, 0.5, 1.2, 2.9, 3.65, "TVLA (Welch t)", [
    "t = (μ_F − μ_R) / √(s_F²/n_F + s_R²/n_R)",
    "2nd order: x → (x − μ_group)², then the same t",
    "Leak if |t| > 4.5 (α ≈ 6.8 × 10⁻⁶ per point)",
    "**Complexity:** O(N·T) time, O(T) memory (running sums)",
    "1,000,000 × 2,640 = 2.6 × 10⁹ updates, one pass",
], accent=TEAL, size=11)
card(s, 3.55, 1.2, 2.9, 3.65, "Template attack (LDA)", [
    "score_c(x) = log π_c − ½ (x − μ_c)ᵀ Σ⁻¹ (x − μ_c)",
    "9 classes (HW 0–8); P = 40 POIs; one pooled 40 × 40 Σ",
    "Guess = argmax_c score; probabilities via softmax",
    "**Complexity:** fit O(N·P²); predict O(K·P²) per trace",
    "Fit time 0.2 s (full design)",
], accent=RUST, size=11)
card(s, 6.6, 1.2, 2.9, 3.65, "MLP (128, 64)", [
    "40 → 128 → 64 → 9; ReLU; softmax output",
    "Loss: cross-entropy −Σ log p̂(y | x); Adam optimiser",
    "Weights: 40·128+128 + 128·64+64 + 64·9+9 = **14,089**",
    "**Complexity:** O(epochs · N · W) training",
    "Fit time 3.8 s (full design), early stopping",
], accent=NAVY, size=11)

# ------------------------------------------------------------------ M14 experimental setup
s = content_slide("Model Building: Experimental Setup (Split, Training)", 0, (
    "45 s. For the attacks we use only the random group, where the secret changes on every trace. 10,000 traces are "
    "split once with a fixed seed: 8,000 for profiling and 2,000 held-out test traces. Inside the profiling set the "
    "MLP keeps 10% for early stopping. Points of interest and the scaler are fitted on profiling data only. TVLA uses "
    "all traces of both groups, split into two halves in acquisition order for the replication rule."),
    section="Backup",)
textbox(s, 0.5, 1.15, 4.3, 0.28, [("**Attack data split (random group, per block)**", None)], size=10.5, bullets=False)
rect(s, 0.5, 1.5, 3.1, 0.55, NAVY); rect(s, 3.6, 1.5, 0.35, 0.55, BLUE); rect(s, 3.95, 1.5, 0.85, 0.55, RUST)
textbox(s, 0.5, 1.6, 3.1, 0.35, [("Train 7,200", None)], size=10, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 3.55, 1.6, 0.45, 0.35, [("Val", None)], size=8.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 3.95, 1.6, 0.85, 0.35, [("Test 2,000", None)], size=9, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 0.5, 2.1, 4.3, 0.55, [("Profiling 8,000 (MLP: 10% validation for early stopping) · held-out test 2,000; "
        "fixed group used only as a one-trial sanity check", None)], size=9, bullets=False, color=GREY)
textbox(s, 0.5, 2.75, 4.3, 0.28, [("**TVLA data split (fixed vs. random)**", None)], size=10.5, bullets=False)
rect(s, 0.5, 3.1, 2.15, 0.45, TEAL); rect(s, 2.65, 3.1, 2.15, 0.45, RGBColor(0x5F, 0xBF, 0xB2))
textbox(s, 0.5, 3.17, 2.15, 0.3, [("Half A (first half)", None)], size=9.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 2.65, 3.17, 2.15, 0.3, [("Half B (second half)", None)], size=9.5, bullets=False, color=WHITE, align=PP_ALIGN.CENTER)
textbox(s, 0.5, 3.6, 4.3, 1.2, [
    "Each group split in acquisition order; a point counts only if flagged with the same sign in A and B",
    "Environment: Python 3.11, CPU only, fixed seeds; files streamed in chunks",
], size=9.5, space=3)
table(s, 5.0, 1.2, 4.5, [
    ["RQ", "Data used", "Procedure"],
    ["RQ1", "Unprotected, 10,000 / group, 4 blocks", "1st (+2nd) order TVLA; both-halves rule"],
    ["RQ2", "Unprotected random group; target byte: full 767, decoder 0, CBD 0, comparison 12",
     "Fit on 8,000; PI with 95% CI on 2,000; 100-permutation null"],
    ["RQ3", "The same 2,000 test traces", "McNemar on paired right / wrong outcomes"],
    ["RQ4", "Masked, 100k–1M / group (+ matched 10k)", "1st + 2nd-order TVLA, same rule"],
], [0.5, 1.95, 2.05], size=9, row_h=0.6, left=True, row_heights=[0.32, 0.62, 0.95, 0.55, 0.62])

# ------------------------------------------------------------------ M15 tuning, edge cases, trade-offs
s = content_slide("Model Building: Hyperparameters, Edge Cases and Trade-offs", 0, (
    "45 s. Settings were fixed before testing, not tuned on the test set. The threshold of 4.5 trades a little "
    "sensitivity for almost no false alarms. Forty points of interest balance information and noise. Pooled "
    "covariance trades flexibility for stability. The MLP is deliberately small with early stopping. Edge cases: class "
    "imbalance (always guessing Hamming weight 4 already gives 27%), the single fixed secret, and files too large "
    "for memory."),
    section="Backup",)
table(s, 0.5, 1.2, 9.0, [
    ["Choice", "Setting", "Justification and trade-off"],
    ["Leak threshold", "|t| > 4.5 and both halves", "α ≈ 6.8 × 10⁻⁶ per point; p < .05 would give ≈ 132 false alarms per 2,640-point trace"],
    ["Points of interest", "40 = 20 (1st-order SNR) + 20 (2nd-order SNR)", "More POIs add noise dimensions; 2nd-order SNR captures variance (masking-type) leaks"],
    ["Template covariance", "Pooled across classes (LDA)", "Lower variance than per-class Σ; loses class-specific noise shape"],
    ["MLP architecture", "(128, 64), ReLU, Adam, ≤ 200 iterations, early stopping (10%)", "14k weights for 7,200 training traces; early stopping limits overfitting"],
    ["Edge case: class imbalance", "Report majority baseline (27–28%), balanced accuracy, PI", "Accuracy alone looks good by always guessing HW = 4"],
    ["Edge case: one fixed secret", "Treated as one trial; ranked against shuffled labels", "Avoids the false '100% success' of the first pipeline"],
    ["Optimisation: large files", "Chunked h5py, one-pass running sums", "9 GB files on modest hardware; verified against SciPy (Δ <= 1e-11)"],
], [1.75, 3.0, 4.25], size=9, row_h=0.42, left=True, row_heights=[0.32] + [0.47] * 7)

# ------------------------------------------------------------------ M16 metrics
s = content_slide("Model Building: Metrics, Formulas and Meaning", 0, (
    "40 s. Leakage metrics answer 'does it leak?': the t-statistic, the effect size and the number of leaking cycles. "
    "Attack metrics answer 'can it be exploited?': accuracy against the majority baseline, perceived information in "
    "bits per trace, a permutation p-value, and McNemar for comparing two models on the same traces."),
    section="Backup",)
table(s, 0.5, 1.2, 9.0, [
    ["Metric", "Formula", "Meaning", "Null / good value"],
    ["|t| (Welch)", "(μ_F − μ_R) / √(s_F²/n_F + s_R²/n_R)", "Gap between group means in standard errors", "> 4.5 = leak"],
    ["Effect size d", "(μ_F − μ_R) / s_pooled", "Size of the leak, independent of N", "Detectable ≥ 0.0087"],
    ["Flagged cycles", "# clock cycles with |t| > 4.5 in both halves", "How much of the computation leaks", "0 = no detected leak"],
    ["Accuracy vs. baseline", "correct / n vs. share of the largest class", "Beats always guessing HW = 4?", "Baseline ≈ 0.27"],
    ["Perceived information", "H(Y) + (1/n) Σ log₂ p̂(yᵢ | xᵢ)", "Bits learned about the secret per trace", "> 0 learning; <= 0 none"],
    ["Permutation p", "(1 + #{PI_null ≥ PI}) / (1 + B), B = 100", "Chance of the result with shuffled labels", "p < .05"],
    ["McNemar χ²", "(|b − c| − 1)² / (b + c)", "Do two models differ on the same traces? (b, c = disagreements)", "p < .05"],
], [1.6, 3.0, 2.8, 1.6], size=9, row_h=0.42, left=True, row_heights=[0.32] + [0.45] * 7)
textbox(s, 0.5, 4.65, 9.0, 0.28, [("Suitability: PI and the permutation test avoid the single-trial trap of guessing "
        "entropy on one fixed secret; McNemar fits paired outcomes.", None)], size=9, bullets=False, color=GREY)

# ------------------------------------------------------------------ M21 conclusion
s = content_slide("Conclusion: Results Tied to the Research Questions", 0, (
    "45 s. One line per research question: RQ1 leakage found in all four blocks; RQ2 no secret recovered on "
    "independent test traces; RQ3 machine learning did not beat the template attack; RQ4 masking removed all "
    "detectable first- and second-order leakage. Practical message: mask the comparison block and decoder first; "
    "this masking scheme works for this design."),
    section="Backup",)
table(s, 0.5, 1.2, 9.0, [
    ["RQ", "Decision", "Answer"],
    ["RQ1 Where does it leak?", "Reject H0", "All 4 unprotected blocks leak; comparison block most (|t| = 90.4; 169 of 367 cycles)"],
    ["RQ2 Can the secret be recovered?", "Fail to reject H0", "No model recovered HW(secret byte) on held-out traces (PI <= 0; p = 1.00)"],
    ["RQ3 Does ML beat classical?", "Fail to reject H0", "The MLP did not beat the template attack; both at chance level"],
    ["RQ4 Does masking work?", "Fail to reject H0", "0 flagged points at 1st and 2nd order, up to 1,000,000 traces / group"],
], [2.4, 1.5, 5.1], size=10, row_h=0.5, left=True, highlight_col=1)
callout(s, 0.5, 3.85, 9.0, 0.6, "**Method lesson:** re-ordering one fixed secret's traces is one trial, so negative "
        "controls and held-out evaluation are essential before claiming an attack works.", fill=NAVY, size=11)
textbox(s, 0.5, 4.55, 9.0, 0.3, [("Code, results and checksums: " + GITHUB, None)], size=10, bullets=False, color=NAVY)

# ------------------------------------------------------------------ M22 reliability, generalizability, future work
s = content_slide("Conclusion: Reliability, Generalizability and Future Work", 0, (
    "50 s. Why the results can be trusted: replication in both halves, code checked against SciPy, a negative and a "
    "positive control, and N above the power-analysis minimum. Limits: one FPGA design and board, ML-KEM-512 only, "
    "byte-level labels, one fixed secret per block, and a TVLA pass is not proof of security. Future work follows "
    "from those limits. Finally, two gaps found in self-review: one content deviation and one citation fix."),
    section="Backup",)
card(s, 0.5, 1.2, 2.9, 2.5, "Reliability (why trust it)", [
    "Leaks replicate in both halves",
    "TVLA code = SciPy (Δ <= 1e-11)",
    "Negative control (shuffled labels) and positive control (|t| = 90 found)",
    "N above power-analysis minimum",
    "Fixed seeds, MD5, open code",
], accent=TEAL, size=9.5, bullets=True)
card(s, 3.55, 1.2, 2.9, 2.5, "Generalizability (limits)", [
    "One FPGA design, board and setup; ML-KEM-512 only",
    "Byte-level labels; one target byte per block",
    "One fixed secret per block; collection order not documented",
    "A TVLA pass is not proof of security (Standaert, 2019)",
], accent=RUST, size=9.5, bullets=True)
card(s, 6.6, 1.2, 2.9, 2.5, "Future work", [
    "Coefficient-level models and CPA",
    "Profiled attacks on masked traces (1M)",
    "Multivariate / higher-order tests",
    "PQC test vectors, e.g. NTT (Keysight Technologies, 2025)",
    "Pre-silicon checks (He et al., 2019); other boards, ML-KEM-768/1024",
], accent=NAVY, size=9.5, bullets=True)
callout(s, 0.5, 3.82, 9.0, 1.03,
        "**Gaps found in self-review.  Content:** RQ3 was planned as a paired test on guessing entropy; guessing "
        "entropy on the single fixed secret proved invalid, so the final test is McNemar on held-out accuracy "
        "(documented deviation).  **APA:** the 2018 ASCAD paper was cited as 'Benadjila et al.'; its first author is "
        "Prouff, so citations were corrected to Prouff et al. (2018).", fill=PALE, size=9.5, color=INK)

# ------------------------------------------------------------------ BACKUP (from v5)
# ------------------------------------------------------------------ 3 how attacks work
s = content_slide("How a Power Side-Channel Attack Works", 3,
    "Walk through the five steps left to right. Key idea: one measurement is noisy, but averaging thousands of them "
    "reveals tiny data-dependent differences. In this study we do the first two steps with public data and focus on "
    "the statistics.")
steps = ["1. Chip runs\nwith its secret key", "2. Probe + scope\nrecord power\n(a 'trace')",
         "3. Repeat\nthousands of times", "4. Statistics compare\ntraces with guesses", "5. Best match\nreveals the secret"]
fills = [NAVY, NAVY, NAVY, TEAL, RUST]
for i, (txt, f_) in enumerate(zip(steps, fills)):
    x = 0.45 + i * 1.87
    node(s, x, 1.35, 1.62, 1.0, txt, fill=f_, size=11)
    if i < 4:
        arrow(s, x + 1.64, 1.85, x + 1.85, 1.85)
card(s, 0.45, 2.65, 4.45, 2.35, "Why power reveals data",
     ["Flipping a bit from 0 to 1 draws a little current, so **more 1-bits = more power**.",
      "The count of 1-bits is the **Hamming weight**: the byte 1011 0001 has Hamming weight 4.",
      "Attackers predict this count for each guess of the secret and see which guess fits."], accent=NAVY, size=11.5)
card(s, 5.1, 2.65, 4.45, 2.35, "Two questions an analyst asks",
     ["**Detect:** does the power depend on the secret at all? (a statistical leak test, TVLA)",
      "**Exploit:** can the secret actually be recovered? (attacks such as the template attack or "
      "machine learning)",
      "Detecting a leak does not guarantee it can be exploited."], accent=TEAL, size=11.5)


# ------------------------------------------------------------------ 4 real-world examples
s = content_slide("Real-World Examples: These Attacks Happen", 4,
    "Two recent, well-documented cases. KyberSlash hit software implementations of Kyber, the algorithm standardised "
    "as ML-KEM, the same algorithm this study examines; it used timing rather than power, but it is the same idea. "
    "EUCLEAK showed that a certified, widely used hardware security key could be cloned using electromagnetic "
    "measurements. Neither attack broke the math.")
card(s, 0.45, 1.35, 4.45, 2.75, "KyberSlash (2024): ML-KEM software",
     ["Timing leak in many implementations of **Kyber / ML-KEM**, including the official reference code.",
      "A division by 3329 took a **secret-dependent amount of time**.",
      "Secret keys recovered in **minutes to hours** on Raspberry Pi and Arm Cortex-M4 devices.",
      "Patched quickly; Best Paper at CHES 2025 (Bernstein et al., 2025)."], accent=RUST, size=11.5)
card(s, 5.1, 1.35, 4.45, 2.75, "EUCLEAK (2024): YubiKey security keys",
     ["**Electromagnetic** side channel in Infineon's crypto library, used in **YubiKey 5** series keys "
      "(firmware before 5.7).",
      "With physical access and a few minutes of measurements, the **ECDSA secret key** could be extracted, "
      "allowing the key to be cloned.",
      "Tracked as CVE-2024-45678 (Roche, 2024)."], accent=NAVY, size=11.5)
textbox(s, 0.45, 4.3, 9.1, 0.4, ["Both attacks measured physical behaviour (time, radio emissions); neither broke "
                                  "the underlying mathematics."], size=12, bullets=False, color=GREY)


# ------------------------------------------------------------------ 5 ML-KEM and the blocks
s = content_slide("ML-KEM in One Minute, and the Blocks We Test", 5,
    "Top row: two parties. The sender (a phone or server) uses the receiver's public key to make a ciphertext; only the "
    "receiver's chip, which holds the long-term SECRET key, can turn it back into the shared key. An attacker with a "
    "power probe and an oscilloscope watches that chip. Bottom: zooming into the receiver chip. Decapsulation runs as a "
    "pipeline (FIPS 203, Algorithm 3): decode the secret key, decrypt, hash, re-encrypt (which uses the CBD noise "
    "sampler) and compare. The dataset measures the whole pipeline and three of its blocks on their own; each was "
    "built twice, unprotected (rust) and masked (teal), giving the 8 datasets U1-U4 and M1-M4 listed in the Data "
    "Collected table. Grey blocks were not measured on their own.")
# --- the two parties and the attacker
laptop(s, 0.6, 1.36)
textbox(s, 1.55, 1.31, 1.5, 0.75, ["**Sender**", "phone / server", "(encapsulates)"], size=10, space=0,
        bullets=False)
arrow(s, 3.0, 1.66, 4.55, 1.66)
textbox(s, 3.0, 1.31, 1.55, 0.3, ["ciphertext c"], size=10.5, bullets=False)
textbox(s, 3.0, 1.73, 1.6, 0.3, ["over the internet"], size=9, bullets=False, color=GREY)
chip(s, 4.75, 1.36)
textbox(s, 5.5, 1.31, 1.75, 0.75, ["**Receiver chip**", "holds the SECRET key", "(decapsulates)"], size=10, space=0,
        bullets=False)
bolt = rect(s, 7.2, 1.42, 0.4, 0.5, RGBColor(0xE0, 0xA1, 0x2E), shape=MSO_SHAPE.LIGHTNING_BOLT)
scope(s, 7.7, 1.33)
textbox(s, 8.9, 1.36, 0.75, 0.7, ["attacker's", "probe +", "scope"], size=9, space=0, bullets=False, color=GREY)
# --- zoom into the receiver chip
dashed(s, 4.75, 2.06, 0.45, 2.3)
dashed(s, 5.37, 2.06, 9.55, 2.3)
rect(s, 0.53, 2.38, 9.1, 1.6, RGBColor(0xD6, 0xEE, 0xEB))             # masked copy of the full design
rect(s, 0.45, 2.3, 9.1, 1.6, UNP_TINT, line=RUST)                       # unprotected full design
textbox(s, 0.55, 2.33, 8.9, 0.3, ["Inside the receiver chip: decapsulation = the **full design** (datasets **U1 / "
                                  "M1**)"], size=10.5, bullets=False)
steps5 = [("**Decoder**\nunpacks secret-key\nbytes to 12-bit", True, "U2 / M2"),
          ("**Decrypt**\nmultiply ciphertext\nby secret (NTT)", False, ""),
          ("**Hash G**\nderive key K' and\na random seed", False, ""),
          ("**Re-encrypt**\n**CBD sampler** makes\nnoise from the seed", True, "U3 / M3"),
          ("**Comparison**\nc' = c ? then\noutput key K", True, "U4 / M4")]
for i, (txt, tested, tag) in enumerate(steps5):
    x = 0.6 + i * 1.8
    if tested:
        twin(s, x, 2.72, 1.5, 0.78, txt, size=9.5)
        textbox(s, x, 3.58, 1.5, 0.28, [f"**{tag}**"], size=10, bullets=False)
    else:
        node(s, x, 2.72, 1.5, 0.78, txt, fill=UNTESTED, color=INK, size=9.5)
    if i < 4:
        arrow(s, x + 1.6, 3.11, x + 1.78, 3.11, width=1.75)
# --- legend
for j, (fill, txt) in enumerate([(RUST, "Unprotected build: **U1-U4**"),
                                 (TEAL, "Masked build (secret split into random shares): **M1-M4**"),
                                 (UNTESTED, "Not measured on its own")]):
    xs = [0.45, 2.75, 7.35][j]
    rect(s, xs, 4.13, 0.22, 0.2, fill)
    textbox(s, xs + 0.27, 4.07, [2.2, 4.5, 2.2][j], 0.3, [txt], size=10, bullets=False)
textbox(s, 0.45, 4.43, 9.1, 0.3, ["4 measured scopes x 2 builds = **8 datasets** (see the Data Collected table)"],
        size=10.5, bullets=False, color=GREY)


# ------------------------------------------------------------------ 6 masking
s = content_slide("The Defence: Masking. Same Secret, Two Journeys", 6,
    "Same secret value 7, two chips. Top (unprotected): the chip handles 7 itself, so every run draws power that depends "
    "on 7. One run is too noisy to see it, but averaging thousands of runs shows a gap between the fixed-secret group "
    "and the random-secret group: that gap is the leak TVLA detects. Bottom (masked): 7 never appears on the chip. It "
    "is split into two shares, A (fresh random each run) and B = 7 - A mod 3329, which are handled at different moments. "
    "Each share looks random, so the averages of the two groups are identical and a first-order test sees nothing. An "
    "attacker who combines the two moments (second order) might still learn something, which is why RQ4 tests both "
    "orders. Cost of masking: more chip area, slower, harder to design. The traces are simulated for illustration.",
    title_size=23)
# lane 1: unprotected
rect(s, 0.45, 1.28, 3.35, 0.32, RUST)
textbox(s, 0.5, 1.28, 3.3, 0.32, ["**Unprotected chip**"], size=11.5, bullets=False, color=RGBColor(255, 255, 255))
node(s, 0.55, 1.75, 0.95, 0.5, "Secret **7**", fill=RUST, size=11)
arrow(s, 1.55, 2.0, 1.85, 2.0)
node(s, 1.9, 1.75, 1.85, 0.5, "chip handles **7**\nitself", fill=UNTESTED, color=INK, size=10.5)
textbox(s, 0.45, 2.38, 3.4, 0.75, ["Power follows the secret on **every run**; the averages differ: **leak**"],
        size=11, bullets=False)
picture(s, "fig_flow_unprotected.png", 4.25, 1.3, w=5.3)
# lane 2: masked
rect(s, 0.45, 3.2, 3.35, 0.32, TEAL)
textbox(s, 0.5, 3.2, 3.3, 0.32, ["**Masked chip**"], size=11.5, bullets=False, color=RGBColor(255, 255, 255))
node(s, 0.55, 3.75, 0.95, 0.5, "Secret **7**", fill=RUST, size=11)
arrow(s, 1.55, 3.9, 1.85, 3.78); arrow(s, 1.55, 4.1, 1.85, 4.22)
node(s, 1.9, 3.6, 1.85, 0.36, "A = **2901** (random)", fill=NAVY, size=10)
node(s, 1.9, 4.04, 1.85, 0.36, "B = 7 - A = **435**", fill=NAVY, size=10)
textbox(s, 0.45, 4.48, 3.4, 0.6, ["Only random-looking shares on the chip (A + B mod 3329 = 7); averages match: "
                                  "**no first-order leak**"], size=10.5, bullets=False)
picture(s, "fig_flow_masked.png", 4.25, 3.2, w=5.3)


# ------------------------------------------------------------------ NEW: the three tests
s = content_slide("The Statistical Tests in Plain Words", 0,
    "Three tests carry the study. Welch's t-test compares two group means without assuming the groups have the same "
    "spread. TVLA is simply Welch's t-test run at every moment of the trace, comparing a fixed-secret group with a "
    "random-secret group; a point is flagged when |t| exceeds 4.5, and the flag must repeat in a second, independent "
    "data set (Goodwill et al., 2011; Schneider & Moradi, 2015). McNemar's test compares two models scored on the same "
    "test traces. Because the outcomes are paired, only the traces where the models disagree carry information. "
    "Worked example from our full-design results: the template alone was right on 170 traces, the MLP alone on 129, "
    "giving p = 0.02.")
card(s, 0.45, 1.3, 2.95, 2.65, "Welch t-test",
     ["**Asks:** do two groups have the same average?",
      "t = (mean1 - mean2) / sqrt(s1²/n1 + s2²/n2)",
      "Does **not** assume equal spread or equal group sizes (Student's t does)",
      "Large |t| = the averages really differ"], accent=NAVY, size=10.5)
card(s, 3.53, 1.3, 2.95, 2.65, "TVLA (leak test)",
     ["**Welch t-test at every moment** of the trace: fixed-secret vs random-secret group",
      "**Leak if |t| > 4.5** (p < 0.00001 per point), repeated in a second data set",
      "2nd order: centre and **square** readings first",
      "Ours: |t| up to **90** unprotected; **0** points masked"], accent=RUST, size=10.5)
card(s, 6.61, 1.3, 2.95, 2.65, "McNemar test (paired)",
     ["**Asks:** on the **same** test traces, does one model get more right?",
      "Uses only the disagreements b and c:",
      "chi² = (|b - c| - 1)² / (b + c)"], accent=TEAL, size=10.5)
table(s, 6.7, 3.0, 2.77, [
    ["Full design", "MLP right", "MLP wrong"],
    ["Template right", "386", "**b = 170**"],
    ["Template wrong", "**c = 129**", "1,315"],
], [1.05, 0.82, 0.9], size=9, row_h=0.27)
callout(s, 0.45, 4.1, 9.1, 0.75,
        "**How they map:** TVLA (built on Welch) answers RQ1 and RQ4, 'does it leak?'.  McNemar answers RQ3, "
        "'which attack is better?' (full design p = 0.02).  RQ2 uses held-out accuracy, perceived information and a "
        "permutation test.", size=11.5)


# ------------------------------------------------------------------ NEW: TVLA vs CPA decision
s = content_slide("Decision: Why TVLA Rather Than CPA?", 0,
    "CPA (correlation power analysis) is the classic attack-style alternative: guess part of the key, predict power "
    "with a model such as the Hamming weight, and look for the guess whose predictions correlate with the real power. "
    "It answers a different question and only works if the model is right. Schneider and Moradi (2015) point out that "
    "if an evaluator picks a poor model, every attack fails and a vulnerable device gets a favourable report. TVLA "
    "avoids that because it needs no model. The dataset was also recorded in fixed and random groups, which is the TVLA "
    "design. Hindsight supports the choice: the byte Hamming weight explains under 1% of the power variance here (r up "
    "to 0.11), so CPA with that model would have badly under-reported leakage that TVLA flags at |t| = 90. Trade-off: "
    "TVLA does not show a key can be recovered, so RQ2 tests that separately.", title_size=24)
picture(s, "fig_tvla_vs_cpa.png", 0.45, 1.25, w=5.0)
textbox(s, 5.65, 1.25, 3.95, 2.1, [
    "**Chosen: TVLA** for RQ1 and RQ4",
    "**Model-free:** a wrong CPA model can miss a real leak",
    "Industry practice (NIST workshop 2011; ISO/IEC 17825, 2016 and 2024)",
    "Data recorded as fixed / random groups for this test",
], size=11, space=3)
table(s, 0.45, 3.28, 9.1, [
    ["", "TVLA (fixed vs random t-test)", "CPA (correlation attack)"],
    ["Question answered", "Does power depend on the secret at all?", "Which key guess best fits a power model?"],
    ["Needs a leakage model?", "**No**", "Yes (e.g. Hamming weight of a byte)"],
    ["Fit to our data", "Recorded for it; one pass over 1M traces", "Weak here: byte model r <= 0.11"],
    ["Proves key recovery?", "No, so RQ2 tests that", "Yes, if it succeeds"],
], [1.9, 3.6, 3.6], size=10.5, row_h=0.33)


# ------------------------------------------------------------------ NEW: TVLA literature
s = content_slide("TVLA in the Literature: 2011 to 2026", 0,
    "TVLA started as a practical lab procedure (Goodwill et al., 2011) and was put on a firm statistical footing by "
    "Schneider and Moradi (2015), whose centred-moment method our tvla_orders.py implements. It became part of "
    "ISO/IEC 17825. Two lines of critique shape how we use it: Standaert (2019) shows that passing the test says "
    "nothing direct about how hard an attack is, which is why RQ2 tests attacks separately; He et al. (2019) note that "
    "TVLA is pass/fail and needs a finished chip. For post-quantum schemes, Keysight's Riscure team (2025) argue that "
    "fixed-vs-random is less meaningful and that higher-order testing should be the default. Camacho-Ruiz et al. (2026) "
    "apply the same fixed-vs-random test, at |t| = 4.5 with 1,000,000 traces per group, to masked ML-KEM hardware, "
    "which matches the scale of our RQ4.", title_size=24)
table(s, 0.45, 1.22, 9.1, [
    ["Year", "Source", "Key contribution", "How this study uses it"],
    ["2011", "Goodwill et al. (NIST workshop)", "Fixed-vs-random and specific t-tests; |t| > 4.5; two independent data sets",
     "Threshold and both-halves rule"],
    ["2015", "Schneider & Moradi (CHES)", "Non-specific vs semi-fixed tests; higher order via centred moments; one-pass maths",
     "2nd-order TVLA; streaming over 1M traces"],
    ["2016 / 2024", "ISO/IEC 17825", "TVLA-style leak tests become an international standard (2nd edition 2024)",
     "Industry benchmark for the method"],
    ["2019", "Standaert (CARDIS 2018)", "Detecting leakage is not a security level; a pass can hide an easy attack",
     "Why RQ2 tests attacks separately"],
    ["2019", "He et al., RTL-PSC (VTS)", "TVLA is pass/fail and post-silicon; KL divergence at design (RTL) stage",
     "Future work: pre-silicon checks"],
    ["2025", "Keysight / Riscure (blog)", "PQC: fixed-vs-random less meaningful; test NTT-level operations; higher order by default",
     "Supports 2nd-order and per-block tests"],
    ["2026", "Camacho-Ruiz et al. (TCHES)", "Fixed-vs-random TVLA on masked ML-KEM hardware; 1M traces; |t| = 4.5",
     "Same method and scale as RQ4"],
], [0.85, 2.05, 3.65, 2.55], size=9.5, row_h=0.45, left=True)


# ------------------------------------------------------------------ NEW: decision log
s = content_slide("Other Method Choices and Why (Decision Log)", 0,
    "Each row is a choice made before results were seen, with the alternatives considered. Welch rather than Student: "
    "the fixed group holds one secret, so its spread differs from the random group's, and Welch does not assume equal "
    "variances; means and variances can also be updated in one pass over a million traces, which rank tests such as "
    "Mann-Whitney cannot. Threshold: a trace has thousands of points, so p < 0.05 would raise about 132 false alarms per "
    "2,640-point trace; |t| > 4.5 gives about 0.02, and requiring the flag in both halves removes chance hits. "
    "Attack scoring: the first runs scored on the fixed group, which holds one secret, and reported false 100% success; "
    "the negative control exposed it. McNemar rather than a two-proportion z-test because both models are scored on the "
    "same traces, so results are paired, not independent. Test type: the non-specific fixed-vs-random test needs no "
    "leakage model and covers every intermediate value at once (Schneider & Moradi, 2015); the byte Hamming-weight "
    "correlations reported later play the role of a specific test.", title_size=24)
table(s, 0.45, 1.25, 9.1, [
    ["Decision", "Options considered", "Chosen", "Why"],
    ["Compare group means", "Student t, Mann-Whitney U, Welch t", "**Welch t**",
     "Groups differ in spread; Welch allows it; streams over 1M traces"],
    ["Type of TVLA test", "Specific (split by a bit or byte), non-specific fixed vs random, semi-fixed",
     "**Non-specific (fixed vs random)**", "Model-free and covers every intermediate; data recorded this way; byte-HW "
     "correlation used as a specific follow-up"],
    ["Leak threshold", "p < 0.05, Bonferroni, |t| > 4.5", "**|t| > 4.5 + both halves**",
     "0.05 gives ~132 false alarms per 2,640-point trace; 4.5 gives ~0.02"],
    ["Testing masked designs", "1st order only, 2nd order, multivariate", "**1st + 2nd order**",
     "Masking equalises averages but may leave the spread; multivariate is future work"],
    ["Scoring attacks", "Guessing entropy on fixed group, held-out accuracy, PI", "**Held-out accuracy, PI, permutation**",
     "Fixed group = one secret = one trial; it gave a false 100% success"],
    ["Comparing two attacks", "Two-proportion z-test, McNemar", "**McNemar (paired)**",
     "Same 2,000 test traces for both models, so outcomes are paired"],
], [1.6, 2.35, 1.75, 3.4], size=9.5, row_h=0.46, left=True)
textbox(s, 0.45, 4.62, 9.1, 0.3, ["Sources: Goodwill et al. (2011); Schneider & Moradi (2015); "
                                               "Prouff et al. (2018, ASCAD) for profiled-attack metrics."],
        size=9.5, bullets=False, color=GREY)


# ------------------------------------------------------------------ data format
s = content_slide("What the Data Looks Like: File Format", 0,
    "Each file is an HDF5 container, a standard format for large numeric arrays. A row in 'traces' is one power "
    "recording; the matching row in 'inputs' holds the bytes the chip processed in that run. In the fixed group the "
    "secret input is identical in every run; in the random group it changes every time. The settings group gives the "
    "physical units.")
ri = SNIP["decoder_random_inputs_first3"]
fi = SNIP["decoder_fixed_input"]
mv = SNIP["y_step_volts"] * 1000
mono(s, 0.45, 1.35, 4.3, 2.15,
     "sec_decoder_unprotected.h5\n"
     "|-- fixed/\n"
     "|   |-- traces   10,000 x 2,640  int8\n"
     "|   `-- input    12 bytes (same every run)\n"
     "|-- random/\n"
     "|   |-- traces   10,000 x 2,640  int8\n"
     "|   `-- inputs   10,000 x 12 bytes\n"
     "`-- settings     scale and timing\n"
     f"                 {mv:.2f} mV per count, 5 ns/sample", size=10.5)
fmt = lambda row: " ".join(str(v) for v in row[:5]) + " ..."
table(s, 4.95, 1.35, 4.6, [
    ["Run", "Group", "Power trace", "Input bytes (12)"],
    ["1", "random", "2,640 readings", fmt(ri[0])],
    ["2", "random", "2,640 readings", fmt(ri[1])],
    ["3", "random", "2,640 readings", fmt(ri[2])],
    ["every run", "fixed", "2,640 readings", fmt(fi)],
], [0.85, 0.8, 1.2, 1.75], size=10.5, row_h=0.42)
textbox(s, 4.95, 3.65, 4.6, 1.4, [
    "One trace = one run of the chip; one reading every 5 ns",
    "Inputs let us compute **labels** (for example, the Hamming weight of a secret byte)",
], size=11.5, space=4)
textbox(s, 0.45, 3.65, 4.3, 1.0, ["8 files, about 23.6 GB in total; the same layout in every file "
                                  "(sizes differ by block)."], size=11, bullets=False, color=GREY)


# ------------------------------------------------------------------ trace picture
s = content_slide("What the Data Looks Like: A Power Trace", 0,
    f"Top: a single raw recording. It is very noisy and nothing about the secret is visible by eye. Bottom: zooming in "
    f"on 120 samples and averaging 10,000 traces per group, the fixed and random averages differ by only a few scope "
    f"counts at sample {SNIP['leak_point']}, but that small gap is extremely consistent (t = {SNIP['t_leak']:.0f}). "
    f"This is exactly what the leak test measures.")
picture(s, "fig_data_trace.png", 1.0, 1.3, w=8.0)
textbox(s, 0.6, 4.75, 8.8, 0.45, ["One trace is too noisy to read. **Averaging thousands** reveals a small, "
                                  "consistent gap, and that gap is the leak."], size=12.5, bullets=False)


# ------------------------------------------------------------------ TVLA
s = content_slide("Method 1: TVLA, the Leak Detector", 0,
    "TVLA (Test Vector Leakage Assessment) is the industry-standard leak test (Goodwill et al., 2011). It runs a "
    "Welch t-test at every moment of the trace. The left panel is a quiet moment: the two groups overlap perfectly. "
    "The right panel is a leaking moment in the real decoder data: the fixed group is shifted, giving t = -33. The 4.5 "
    "threshold is strict so that thousands of tests do not produce false alarms.")
textbox(s, 0.45, 1.3, 5.1, 1.3, [
    "**Fixed** (same secret) vs **random** group (new secret)",
    "At **every moment**, compare the group averages (Welch t-test)",
    "**|t| > 4.5 = leak**; false alarm about 1 in 150,000",
], size=11.5, space=2)
mono(s, 5.65, 1.4, 3.9, 0.95,
     "        mean(fixed) - mean(random)\n"
     "t = ------------------------------------\n"
     "    sqrt(s_f^2 / n_f + s_r^2 / n_r)", size=10)
picture(s, "fig_tvla_explained.png", 1.5, 2.45, w=7.0)


# ------------------------------------------------------------------ NEW: TVLA protocol
s = content_slide("Running TVLA Correctly: The Protocol", 0,
    "Six rules turn the t-test into a trustworthy leak test. The fixed input: Goodwill et al. engineered theirs so that "
    "a middle AES round contains zero bytes, which maximises the power contrast with random inputs; Schneider and "
    "Moradi note that any single fixed input might miss a leak, so several should be tried. Interleaving: fixed and "
    "random runs should be chosen by a coin flip before each measurement, otherwise drift or the chip's internal "
    "state can fake a leak. The dataset documentation does not say how collection was ordered, so the both-halves rule "
    "is our guard. The positive control answers Goodwill's later warning that absence of signal is not absence of "
    "leakage: the same pipeline finds |t| = 90 on the unprotected design, so a clean masked result is not a dead setup.",
    title_size=24)
table(s, 0.45, 1.22, 9.1, [
    ["Rule", "Why it matters", "In this study"],
    ["1. Fix the input before seeing data", "Goodwill chose a value giving zero bytes mid-cipher for maximum contrast; "
     "one input can miss a leak, so try several", "One fixed secret per block, set by the dataset authors"],
    ["2. Interleave fixed and random runs at random", "Collecting in batches lets drift or chip state fake a leak",
     "Not documented in the dataset; guarded by rule 3"],
    ["3. Repeat in two independent halves", "A real leak recurs at the same point and sign; chance spikes do not",
     "Applied: e.g. 515 of 834 comparison-block points replicate"],
    ["4. Flag only |t| > 4.5", "About p < 0.00001 per point, so thousands of points give few false alarms",
     "Applied at 1st and 2nd order"],
    ["5. Non-specific first, specific to locate", "Fixed vs random catches any leak; splitting by a bit or byte "
     "shows what leaks", "Fixed vs random for RQ1 / RQ4; byte-HW correlation follow-up"],
    ["6. Prove the setup can see leakage", "Absence of signal is not absence of leakage (Goodwill, 2017)",
     "Same pipeline flags |t| = 90 unprotected"],
], [2.3, 3.9, 2.9], size=9.5, row_h=0.47, left=True)


# ------------------------------------------------------------------ second order
s = content_slide("Method 2: Second-Order TVLA, Checking Masking", 0,
    "With masking, the average power no longer depends on the secret, so the normal test sees nothing. But the spread "
    "of the readings can still differ. Squaring each centred reading turns a difference in spread into a difference in "
    "average, and the same t-test can then detect it (Schneider & Moradi, 2015). This figure uses simulated numbers "
    "to show the idea.")
textbox(s, 0.45, 1.3, 9.1, 1.0, [
    "Masking makes the **averages** equal, but the **spread** of readings may still depend on the secret",
    "Fix: subtract the average, **square** each reading, then run the **same t-test**",
    "Second-order effects are small, so we used **100,000 to 1,000,000 traces per group**",
], size=12, space=2)
picture(s, "fig_second_order_explained.png", 0.95, 2.2, w=8.1)


# ------------------------------------------------------------------ template attack
s = content_slide("Method 3: The Template Attack", 0,
    "The template attack (Chari et al., 2003) is the strongest classical attack when the attacker has a copy of the "
    "device. Profiling: use traces where the secret is known and learn the average shape and noise of the power for "
    "each possible label value. Attack: for a new trace, compute how likely it is under each template and pick the most "
    "likely. Analogy: voice recognition, learning each person's voice and then matching a new recording.")
textbox(s, 0.45, 1.3, 5.1, 3.9, [
    "**Step 1: Profiling** (secret known)",
    ("Pick the 40 most informative moments in the trace", 1),
    ("For each label (Hamming weight 0-8), learn its average power and noise: a **'template'**", 1),
    "**Step 2: Attack** (secret unknown)",
    ("Score a new trace against every template", 1),
    ("The most likely template is the guess; combining traces adds confidence", 1),
    "**Analogy:** voice recognition, learning each speaker's voice and then matching a recording",
], size=12.5, space=4)
picture(s, "fig_template_explained.png", 5.85, 1.35, w=3.7)


# ------------------------------------------------------------------ ML attack + scoring
s = content_slide("Method 4: Machine-Learning Attack and How We Score Attacks", 0,
    "The MLP (multi-layer perceptron) is a small neural network that learns the mapping from power readings to labels "
    "directly. We score all attacks on 2,000 test traces the models never saw, each with a different secret, so each "
    "trace is an independent trial. The baseline matters: always guessing the most common label (Hamming weight 4) "
    "is already right about 27% of the time.", title_size=21)
node(s, 0.55, 1.35, 2.9, 0.6, "40 power readings", fill=GREY, size=12)
arrow(s, 2.0, 1.97, 2.0, 2.27)
node(s, 0.55, 2.3, 2.9, 0.8, "Neural network (MLP)\nhidden layers: 128, 64", fill=NAVY, size=12)
arrow(s, 2.0, 3.12, 2.0, 3.42)
node(s, 0.55, 3.45, 2.9, 0.65, "Probability for each\nlabel 0-8", fill=TEAL, size=12)
textbox(s, 0.45, 4.2, 3.2, 0.9, ["Trained on 8,000 traces; tested on 2,000 unseen traces"], size=11, bullets=False,
        color=GREY)
table(s, 3.85, 1.35, 5.7, [
    ["Score", "Plain meaning", "'No effect' looks like"],
    ["Accuracy vs baseline", "How often right, vs always guessing the most common label", "about 27%"],
    ["Perceived information", "Bits learned about the secret per trace", "0 or less"],
    ["Permutation test", "Retrain on shuffled labels: is the real result better than luck?", "p near 1"],
    ["McNemar test", "Same traces: does one model get more right?", "p > 0.05 (no difference)"],
], [1.55, 2.95, 1.2], size=10.5, row_h=0.62)


# ------------------------------------------------------------------ 7 RQ1
s = content_slide("Research Question 1: Where does the unprotected design leak?", 7,
    "All four unprotected blocks reject H0 by a wide margin. The comparison block leaks hardest (max |t| = 90, and 179 "
    "at second order). Leaks were also found in both halves of the recording, so they are not caused by drift. "
    "Correction from the earlier draft: the full design has 64 flagged samples in 41 clock cycles.", title_size=22)
hyp(s, 0.45, 1.35, 4.2, "fixed and random traces have the same mean power at every sample point",
    "|t| > 4.5 at one or more points (Welch t-test)")
picture(s, "fig_rq1_unprotected_leakage.png", 4.75, 1.38, w=4.95)
textbox(s, 0.45, 2.25, 4.2, 2.6, [
    "**H0 rejected for all four blocks**",
    "Comparison block leaks most: max |t| = 90; 169 of 367 cycles",
    "Decoder: 116 of 264 cycles; CBD: 39 of 59; full design: 41 of 2,860",
    "Leaks replicated in **both halves** of the recording: not drift",
], size=12.5, space=5)


# ------------------------------------------------------------------ 8 pipeline check
s = content_slide("Research Question 2: Checking the attack pipeline first", 8,
    "The first attack runs reported GE = 1 and 100% success on two blocks. But each file's fixed group holds only one "
    "secret, so re-ordering its traces 20 times is still one trial. A negative control with shuffled labels shows the "
    "pipeline produces confident 'wins' even when the labels are meaningless. For the CBD sampler, shuffled labels "
    "reach the same rank-1 result in 29 of 100 fits, so the result is not significant.", title_size=22)
textbox(s, 0.45, 1.4, 4.4, 3.9, [
    "First runs reported **GE = 1, success 100%** on the CBD and comparison blocks",
    "But the fixed group holds **one secret**: re-ordering its traces 20 times is still **one trial**",
    "**Negative control:** retrain on shuffled (meaningless) labels",
    ("Pipeline still picks a class with near-certainty", 1),
    ("Models with no learning also scored 100%", 1),
    "**Decision:** evaluate on independent held-out traces instead",
], size=12.5, space=5)
picture(s, "fig_negative_control_cbd.png", 5.0, 1.45, w=4.7)


# ------------------------------------------------------------------ 9 RQ2
s = content_slide("Research Question 2: Can the secret be recovered?", 9,
    "On 2,000 held-out traces, each with a different secret, no model predicts the Hamming weight better than always "
    "guessing the most common class. Perceived information is at or below zero for every file and both models, and "
    "the permutation test gives p = 1.00. We fail to reject H0: the leakage was not turned into secret recovery.",
    title_size=22)
hyp(s, 0.45, 1.35, 4.3, "models predict the secret byte's Hamming weight no better than its prior (PI <= 0)",
    "perceived information PI > 0")
table(s, 0.45, 2.45, 4.3, [
    ["Block (byte)", "Template\naccuracy", "Baseline", "Perm.\np"],
    ["Full (767)", "0.278", "0.280", "1.00"],
    ["Decoder (0)", "0.262", "0.279", "1.00"],
    ["CBD (0)", "0.273", "0.271", "1.00"],
    ["Comparison (12)", "0.255", "0.269", "1.00"],
], [1.45, 1.0, 0.95, 0.9], size=11, row_h=0.36)
textbox(s, 0.45, 4.5, 4.3, 0.8, ["**Fail to reject H0** for all four blocks: accuracy equals the baseline"],
        size=12.5, space=2)
picture(s, "fig_rq2_perceived_information.png", 4.95, 1.4, w=4.75)


# ------------------------------------------------------------------ 10 RQ3
s = content_slide("Research Question 3: Does machine learning beat the template attack?", 10,
    "McNemar's test compares the two models on the same 2,000 test traces using only the traces where exactly one "
    "model is correct. Three of four blocks show no difference. The full design favours the template (p = 0.02), but "
    "both models are at chance there, so this is a difference between two non-learning models. The MLP did not "
    "outperform the classical attack.", title_size=20)
hyp(s, 0.45, 1.35, 9.0, "the template attack and the MLP are equally accurate on the same test traces",
    "their accuracies differ (McNemar test on paired outcomes)")
table(s, 0.45, 2.3, 9.1, [
    ["Block (byte)", "Template acc.", "MLP acc.", "Only template right", "Only MLP right", "McNemar p"],
    ["Full design (767)", "0.278", "0.258", "170", "129", "0.021"],
    ["Decoder (0)", "0.262", "0.253", "163", "146", "0.363"],
    ["CBD sampler (0)", "0.273", "0.260", "235", "209", "0.235"],
    ["Comparison (12)", "0.255", "0.252", "146", "140", "0.768"],
], [2.1, 1.3, 1.2, 1.7, 1.5, 1.3], size=11.5, row_h=0.36)
callout(s, 0.45, 4.3, 9.1, 0.85,
        "**Answer: No.** The MLP never beats the template attack. The one significant result (full design) "
        "favours the template, and both models are at chance level there.", fill=NAVY, size=13)


# ------------------------------------------------------------------ 11 RQ4
s = content_slide("Research Question 4: How well does masking work?", 11,
    "With 100,000 traces per group for the full design and 1,000,000 for each sub-module, 10 to 100 times more than "
    "the unprotected tests, no point exceeds |t| = 4.5 at first or second order. Flagged points fall by 100%. At a "
    "million traces the test would catch an effect as small as d = 0.009. This replaces the earlier draft claim that "
    "masking failed on byte 0 of the full design. A clean result only counts if the setup can detect leakage at all "
    "(Goodwill, 2017): the same files, scripts and threshold flag |t| = 90 on the unprotected design.", title_size=22)
hyp(s, 0.45, 1.33, 9.1, "masked traces show no significant leakage at first or second order (|t| <= 4.5)",
    "|t| > 4.5 at either order", size=12)
picture(s, "fig_rq4_unprot_vs_masked.png", 0.5, 2.05, w=6.0)
textbox(s, 6.65, 2.05, 3.1, 3.2, [
    "**Fail to reject H0** in all four blocks",
    "**0 flagged points** at 1st and 2nd order (was 41-169 leaking cycles)",
    "Sensitive enough to detect **d = 0.009**",
    "Same result at matched 10,000 traces",
    "**Positive control:** the same pipeline flags the unprotected design at |t| = 90, so this is not a dead setup",
], size=11.5, space=5)


# ------------------------------------------------------------------ 12 RQ4 map
s = content_slide("Research Question 4: Leakage map before and after masking", 12,
    "The comparison block had the strongest leak. Unprotected, |t| reaches 90 within the first 50 clock cycles. "
    "Masked, with 100 times more traces, the curve stays inside the +/-4.5 band everywhere. Note the different "
    "y-axis scales.", title_size=22)
picture(s, "fig_rq4_leakage_map_comparison.png", 0.75, 1.35, w=8.5)
textbox(s, 0.6, 4.85, 8.8, 0.35, ["Note the different y-axis scales: +/-90 unprotected vs. +/-10 masked."],
        size=11, bullets=False, color=GREY)


# ------------------------------------------------------------------ 13 discussion
s = content_slide("Why did the leakage not become an attack?", 13,
    "TVLA detects any data-dependent difference in the whole computation. An attack needs one specific label to "
    "explain the power. The Hamming weight of a single input byte correlates only weakly with power (r = 0.05 to 0.11), "
    "explaining under 1% of the variance. The hardware works on 12-bit polynomial coefficients, not bytes. "
    "Coefficient-level labels were tested and were not clearly stronger. This points to better leakage models as "
    "future work.")
table(s, 0.45, 1.45, 4.6, [
    ["Block", "Strongest |r|\n(byte HW vs power)", "Bytes above\nnoise"],
    ["Comparison", "0.106", "12 of 12"],
    ["Decoder", "0.074", "12 of 12"],
    ["CBD sampler", "0.051", "3 of 6"],
    ["Full design", "0.049", "2 of 64 (chance)"],
], [1.45, 1.75, 1.4], size=11.5, row_h=0.45)
textbox(s, 5.3, 1.4, 4.4, 3.9, [
    "**TVLA** detects any secret-dependent difference: strong (|t| up to 90)",
    "**An attack** needs one label to explain the power: byte Hamming weight explains **< 1%** of the variance",
    "The hardware processes **12-bit coefficients**, not bytes; coefficient-level labels were not clearly stronger",
    "Detecting leakage is not the same as exploiting it",
], size=12.5, space=6)


# ------------------------------------------------------------------ 15 recommendations
s = content_slide("Recommendations and Applications", 15,
    "Using the decision rule fixed before the results: every unprotected block leaks but none was exploited, so all "
    "are Priority 2, ranked by maximum |t|. The masked design passes both orders, so no block needs strengthening "
    "at second order.")
table(s, 0.45, 1.45, 4.4, [
    ["Mask-first order", "Max |t|", "Priority"],
    ["1. Comparison block", "90.4", "2"],
    ["2. Decoder", "33.4", "2"],
    ["3. Full design", "17.9", "2"],
    ["4. CBD sampler", "17.4", "2"],
], [2.1, 1.1, 1.2], size=11.5, row_h=0.42)
textbox(s, 0.45, 3.7, 4.4, 1.5, ["Masked design: no 1st/2nd-order leakage, so no block reaches Priority 4 "
                                 "(strengthen)"], size=11.5, space=2, bullets=False, color=GREY)
textbox(s, 5.1, 1.4, 4.6, 3.9, [
    "**Hardware designers:** mask the comparison block and decoder first; this masking scheme is effective",
    "**Security teams / labs:** require 1st- and 2nd-order TVLA with trace counts, several fixed "
    "inputs, interleaved collection, and a **negative control** for any attack claim",
    "**Researchers:** reuse the open, validated scripts as a baseline",
], size=13, space=8)


# ------------------------------------------------------------------ glossary
s = content_slide("Key Terms in Plain Words", 0, "Reference slide for the audience; can be skipped in the talk.")
table(s, 0.45, 1.3, 9.1, [
    ["Term", "Meaning"],
    ["Side channel", "An unintended signal (power, timing, radio emissions) that reveals what a chip is doing"],
    ["Power trace", "One recording of a chip's power use over time, here 587 to 41,800 readings"],
    ["Fixed / random group", "Runs with the same secret every time vs. a new secret every time"],
    ["TVLA, t-statistic", "Leak test: how different the two groups' averages are; |t| > 4.5 means a leak"],
    ["Hamming weight", "Number of 1-bits in a value; power often rises with it"],
    ["Masking, shares", "Splitting a secret into random pieces that only combine to the secret"],
    ["First / second order", "Looking at single readings vs. combining readings (for example, their spread)"],
    ["Template attack", "Learn each label's power 'fingerprint', then match new traces to the closest one"],
    ["Negative control", "Re-running the analysis with meaningless labels to check that it cannot 'succeed' by chance"],
], [2.2, 6.9], size=10.5, row_h=0.36, left=True)


# ------------------------------------------------------------------ B: related work on ML-KEM hardware
s = content_slide("Related Work: Side-Channel Evaluations of ML-KEM Hardware", 0, (
    "Only the dataset authors have published an analysis of these traces. Other groups test their own ML-KEM "
    "hardware: the largest TVLA so far used 10 million traces at first to third order; an FPGA study found that "
    "parallel hardware can weaken higher-order masking of the final comparison, the step that leaked most here."))
table(s, 0.5, 1.2, 9.0, [
    ["Study", "Target", "Evaluation", "Main finding"],
    ["Dobias et al. (2026a)", "Unified ML-KEM / ML-DSA FPGA (this dataset)", "1st-order TVLA; 10k / 100k traces (full design)",
     "No first-order leakage when masked"],
    ["Camacho-Ruiz et al. (2026)", "HOPE-MLKEM, configurable high-order masked hardware", "Fixed-vs-random TVLA, 1M traces/group",
     "Protected design within ±4.5"],
    ["Buschkowski et al. (2026)", "1st- and 2nd-order masked ML-KEM decapsulation", "TVLA, 10M traces, 1st to 3rd order",
     "No unexpected leakage"],
    ["Bisheh-Niasar et al. (2026)", "Adams Bridge, unified ML-KEM / ML-DSA accelerator", "TVLA up to 1M traces",
     "No first-order leakage in critical datapaths"],
    ["Ranney et al. (2026)", "FO verification (comparison): MCU vs. FPGA", "Attacks on unprotected, 1st- and higher-order masked",
     "FPGA parallelism can reduce the effective masking order"],
    ["**This study**", "Same public traces as Dobias et al.", "1st + 2nd-order TVLA (up to 1M), template, MLP",
     "Comparison block leaks most; masking removes all detected leakage"],
], [1.75, 2.45, 2.4, 2.4], size=9, row_h=0.5, left=True, highlight_row=6,
    row_heights=[0.32, 0.55, 0.55, 0.5, 0.5, 0.55, 0.55])

# ------------------------------------------------------------------ save
prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
