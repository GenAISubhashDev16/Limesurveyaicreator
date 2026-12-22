#!/usr/bin/env python3
"""Write the survey as a readable Word questionnaire (.docx) from the same JSON spec used for the .lss.

Usage:
    python build_docx.py spec.json output.docx

Python standard library only (no python-docx needed). The numbering shown in the document
(1, 2, 3 ... and None = 99) is exactly what build_lss.py writes into the .lss, because both
scripts normalise the spec with the same function.
"""
import json
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_lss import normalize_spec, resolve_type, TYPES, SpecError  # noqa: E402

RTL_LANGS = {"ar", "ur", "he", "fa", "ps", "sd", "yi"}
TEXT_W = 9638  # A4 with 2 cm margins, in twips

TYPE_NOTE = {
    "L": "Single choice - select one", "!": "Dropdown - select one",
    "O": "Single choice with comment - select one and add a comment",
    "M": "Multiple choice - select all that apply",
    "P": "Multiple choice with comments - select all that apply and comment",
    "S": "Short text", "T": "Long text", "U": "Very long text", "Y": "Yes / No",
    "G": "Gender", "N": "Number", "K": "Several numbers", "Q": "Several short texts",
    "D": "Date", "5": "5-point choice", "A": "Array - rate each item 1 to 5",
    "B": "Array - rate each item 1 to 10", "C": "Array - Yes / No / Uncertain",
    "E": "Array - Increase / Same / Decrease", "F": "Array - one answer per row",
    "H": "Array by column", ";": "Array of text boxes", ":": "Array of numbers",
    "1": "Dual-scale array", "R": "Ranking - 1 = most important", "X": "Information text (no answer)",
    "*": "Equation (hidden calculation)", "|": "File upload", "I": "Language switch",
}
FIXED_COLUMNS = {
    "A": [str(i) for i in range(1, 6)], "B": [str(i) for i in range(1, 11)],
    "C": ["Yes", "No", "Uncertain"], "E": ["Increase", "Same", "Decrease"],
}
LINE = "_" * 40


# ---------------------------------------------------------------- xml helpers
def strip_html(text):
    text = re.sub(r"<\s*br\s*/?>|</p>|</div>|</li>", "\n", str(text or ""), flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'")):
        text = text.replace(a, b)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def run(text, bold=False, italic=False, color=None, size=None, rtl=False):
    pr = ""
    if bold:
        pr += "<w:b/><w:bCs/>"
    if italic:
        pr += "<w:i/><w:iCs/>"
    if color:
        pr += '<w:color w:val="%s"/>' % color
    if size:
        pr += '<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (size, size)
    if rtl:
        pr += "<w:rtl/>"
    parts = str(text).split("\n")
    body = "<w:br/>".join('<w:t xml:space="preserve">%s</w:t>' % escape(p) for p in parts)
    return "<w:r>%s%s</w:r>" % ("<w:rPr>%s</w:rPr>" % pr if pr else "", body)


def para(runs, style=None, left=0, before=0, after=60, keep_next=False, rtl=False, align=None, page_break_before=False):
    ppr = ""
    if style:
        ppr += '<w:pStyle w:val="%s"/>' % style
    if keep_next:
        ppr += "<w:keepNext/>"
    if page_break_before:
        ppr += "<w:pageBreakBefore/>"
    if rtl:
        ppr += "<w:bidi/>"
    ppr += '<w:spacing w:before="%d" w:after="%d"/>' % (before, after)
    if left:
        ppr += '<w:ind w:%s="%d"/>' % ("right" if rtl else "left", left)
    if align:
        ppr += '<w:jc w:val="%s"/>' % align
    if isinstance(runs, str):
        runs = [runs]
    return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (ppr, "".join(runs))


def cell(text, width, header=False, rtl=False, shade=None):
    tcpr = '<w:tcW w:w="%d" w:type="dxa"/>' % width
    if header or shade:
        tcpr += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % (shade or "E8EEF4")
    return "<w:tc><w:tcPr>%s</w:tcPr>%s</w:tc>" % (
        tcpr, para(run(text, bold=header, size=20, rtl=rtl), after=40, before=40, rtl=rtl, align="center" if header and text else None))


def table(header, rows, rtl=False):
    """header: list of str; rows: list of list of str (all same width)."""
    n = len(header)
    first = min(3600, TEXT_W // 2) if n > 2 else TEXT_W // n
    rest = (TEXT_W - first) // max(n - 1, 1)
    widths = [first] + [rest] * (n - 1)
    borders = "".join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="9AA5B1"/>' % e
                      for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = ['<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblBorders>%s</w:tblBorders>'
           '<w:tblLayout w:type="fixed"/>%s</w:tblPr><w:tblGrid>%s</w:tblGrid>'
           % (TEXT_W, borders, "<w:bidiVisual/>" if rtl else "",
              "".join('<w:gridCol w:w="%d"/>' % w for w in widths))]
    xml.append("<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>%s</w:tr>"
               % "".join(cell(h, widths[i], header=True, rtl=rtl) for i, h in enumerate(header)))
    for r in rows:
        xml.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>%s</w:tr>"
                   % "".join(cell(c, widths[i], rtl=rtl and i == 0) for i, c in enumerate(r)))
    xml.append("</w:tbl>")
    xml.append(para("", after=80))
    return "".join(xml)


# ---------------------------------------------------------------- content
def items(lst):
    """Normalised spec lists hold dicts, but accept plain strings too."""
    out = []
    for i, it in enumerate(lst or [], start=1):
        if isinstance(it, dict):
            out.append((str(it.get("code") or i), str(it.get("text") or "")))
        else:
            out.append((str(i), str(it)))
    return out


def question_xml(n, q, rtl):
    qtype = resolve_type(q.get("type", ""))
    if qtype in ("*", "I"):
        return ""  # hidden / technical, nothing for a reader to answer
    code = str(q.get("code") or "")
    text = strip_html(q.get("text"))
    req = qtype not in ("X",) and str(q.get("mandatory", "")).lower() in ("true", "1", "y", "yes", "soft")
    out = []
    head = [run("%d. " % n, bold=True, size=24, rtl=rtl), run(text, bold=True, size=24, rtl=rtl)]
    if req:
        head.append(run(" *", bold=True, color="C0392B", size=24))
    out.append(para(head, before=200, after=40, keep_next=True, rtl=rtl))
    meta = "Code: %s  |  %s" % (code, TYPE_NOTE.get(qtype, TYPES[qtype]["name"]))
    out.append(para(run(meta, italic=True, color="6B7280", size=18), after=40, keep_next=True))
    if q.get("help"):
        out.append(para(run(strip_html(q["help"]), italic=True, size=20, rtl=rtl), after=60, left=360, rtl=rtl, keep_next=True))
    if q.get("relevance") and str(q["relevance"]).strip() not in ("", "1"):
        out.append(para(run("Show only if: %s" % q["relevance"], italic=True, color="1F6FB2", size=18),
                        after=60, keep_next=True))

    opts = items(q.get("options"))
    subs = items(q.get("subquestions"))
    cols = items(q.get("columns"))
    opts2 = items(q.get("options2"))
    ind = 360

    if qtype in ("L", "!", "O", "R"):
        for c, t in opts:
            lead = "___  " if qtype == "R" else ""
            out.append(para([run(lead + "%s.  " % c, bold=True, rtl=rtl), run(t, rtl=rtl)], left=ind, after=30, rtl=rtl))
        if _truthy(q.get("other")) and qtype in ("L", "!"):
            out.append(para(run("Other (please specify): " + "_" * 25, rtl=rtl), left=ind, after=30, rtl=rtl))
        if qtype == "O":
            out.append(para(run("Comment: " + LINE, rtl=rtl), left=ind, after=30, rtl=rtl))
    elif qtype in ("M", "P"):
        for c, t in subs:
            tail = [run("   " + "_" * 20)] if qtype == "P" else []
            out.append(para([run("\u2610  %s.  " % c, bold=True, rtl=rtl), run(t, rtl=rtl)] + tail,
                            left=ind, after=30, rtl=rtl))
        if _truthy(q.get("other")):
            out.append(para(run("\u2610  Other (please specify): " + "_" * 25, rtl=rtl), left=ind, after=30, rtl=rtl))
    elif qtype == "Y":
        out.append(para([run("Y.  ", bold=True), run("Yes"), run("      N.  ", bold=True), run("No")], left=ind, after=30))
    elif qtype == "G":
        out.append(para([run("F.  ", bold=True), run("Female"), run("      M.  ", bold=True), run("Male")],
                        left=ind, after=30))
    elif qtype == "5":
        out.append(para(run("      ".join("%d" % i for i in range(1, 6)), bold=True), left=ind, after=30))
    elif qtype in ("S", "T", "U"):
        lines = {"S": 1, "T": 3, "U": 5}[qtype]
        for _ in range(lines):
            out.append(para(run("_" * 60), left=ind, after=60))
    elif qtype in ("N", "D"):
        out.append(para(run(("Number: " if qtype == "N" else "Date: ") + "_" * 25), left=ind, after=30))
    elif qtype in ("K", "Q"):
        for c, t in subs:
            out.append(para([run("%s.  " % c, bold=True, rtl=rtl), run(t + ":  ", rtl=rtl), run("_" * 25)],
                            left=ind, after=40, rtl=rtl))
    elif qtype in ("F", "A", "B", "C", "E"):
        labels = [("%s %s" % (c, t)) for c, t in opts] if qtype == "F" else FIXED_COLUMNS[qtype]
        out.append(table([""] + labels, [["%s.  %s" % (c, t)] + [""] * len(labels) for c, t in subs], rtl=rtl))
    elif qtype == "H":
        out.append(table([""] + ["%s.  %s" % (c, t) for c, t in subs],
                         [["%s.  %s" % (c, t)] + [""] * len(subs) for c, t in opts], rtl=rtl))
    elif qtype in (";", ":"):
        out.append(table([""] + [t for _, t in cols], [["%s.  %s" % (c, t)] + [""] * len(cols) for c, t in subs], rtl=rtl))
    elif qtype == "1":
        header = [""] + ["A: %s %s" % (c, t) for c, t in opts] + ["B: %s %s" % (c, t) for c, t in opts2]
        out.append(table(header, [["%s.  %s" % (c, t)] + [""] * (len(opts) + len(opts2)) for c, t in subs], rtl=rtl))
    elif qtype == "|":
        out.append(para(run("[ file upload ]"), left=ind))
    return "".join(out)


def _truthy(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "y", "yes", "true", "on")
    return bool(v)


def build_document_xml(spec):
    spec = normalize_spec(spec)
    lang = str(spec.get("language", "en"))
    rtl = lang.split("-")[0].lower() in RTL_LANGS
    body = [para(run(strip_html(spec.get("title", "Survey")), bold=True, size=40, rtl=rtl), style="Title", rtl=rtl, after=120)]
    for key in ("description", "welcome"):
        t = strip_html(spec.get(key))
        if t:
            body.append(para(run(t, rtl=rtl), after=100, rtl=rtl))

    groups = [g for g in spec.get("groups", []) if isinstance(g, dict)]
    qlist = [q for g in groups for q in (g.get("questions") or []) if isinstance(q, dict)]
    shown = [q for q in qlist if resolve_type(q.get("type", "")) not in ("*", "I")]
    body.append(para(run("%d questions   |   language: %s   |   * = required   |   answer codes shown before each option "
                         "(None = 99)" % (len(shown), lang), italic=True, color="6B7280", size=18), after=160))

    n, last_section = 0, None
    for g in groups:
        for q in g.get("questions") or []:
            if not isinstance(q, dict):
                continue
            try:
                resolve_type(q.get("type", ""))
            except SpecError as e:
                raise SystemExit("Cannot write .docx: %s" % e)
            section = q.get("_section") or ""
            if section and section != last_section:
                body.append(para(run(section, bold=True, color="1F3A5F", size=28, rtl=rtl), style="Heading1",
                                 before=320, after=80, keep_next=True, rtl=rtl))
                last_section = section
            if resolve_type(q.get("type", "")) in ("*", "I"):
                continue
            n += 1
            body.append(question_xml(n, q, rtl))
    end = strip_html(spec.get("end_message"))
    if end:
        body.append(para(run(end, italic=True, rtl=rtl), before=320, rtl=rtl))
    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
            'w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>%s%s</w:body></w:document>" % ("".join(body), sect))


STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    "<w:docDefaults><w:rPrDefault><w:rPr>"
    '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Nirmala UI"/>'
    '<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-US" w:eastAsia="en-US" w:bidi="ar-SA"/>'
    "</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after=\"60\" w:line=\"264\" w:lineRule=\"auto\"/></w:pPr></w:pPrDefault></w:docDefaults>"
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
    '<w:qFormat/><w:pPr><w:keepNext/></w:pPr><w:rPr><w:color w:val="1F3A5F"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
    '<w:qFormat/><w:pPr><w:keepNext/><w:outlineLvl w:val="0"/></w:pPr></w:style>'
    "</w:styles>"
)

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    "</Types>"
)
ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    "</Relationships>"
)
DOC_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    "</Relationships>"
)


def core_xml(title):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            "<dc:title>%s</dc:title><dc:creator>limesurvey-ai-creator</dc:creator></cp:coreProperties>" % escape(title))


def write_docx(spec, path):
    spec = normalize_spec(spec)
    doc = build_document_xml(spec)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", ROOT_RELS)
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", DOC_RELS)
        z.writestr("word/styles.xml", STYLES)
        z.writestr("docProps/core.xml", core_xml(strip_html(spec.get("title", "Survey"))))
    return path


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        sys.exit("Cannot read spec: %s" % e)
    try:
        write_docx(spec, sys.argv[2])
    except SpecError as e:
        sys.exit("Spec error: %s" % e)
    n = sum(len(g.get("questions") or []) for g in normalize_spec(spec).get("groups", []) if isinstance(g, dict))
    print("OK: wrote %s  (%d questions)" % (sys.argv[2], n))


if __name__ == "__main__":
    main()
