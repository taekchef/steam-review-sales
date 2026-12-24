#!/usr/bin/env python3
"""Convert the frozen research Markdown into editable native Word content.

No data/model computation and no network access. A narrow, explicit Markdown
contract preserves the manuscript's existing numbered citation convention.
Unsupported constructs fail visibly instead of silently dropping content.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote
import zipfile

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor
from lxml import etree
from PIL import Image

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
DEFAULT_SOURCE = WORK / "deliverables/steam_research_full_report_20261209.md"
DEFAULT_OUTPUT = WORK / "deliverables/steam_research_full_report_20261209.docx"
SKILL = Path(os.environ.get("DOCUMENTS_SKILL_DIR", "/home/agent/.codex/skills/builtins/documents"))
BT = chr(96)
WESTERN_FONT = "Times New Roman"
CJK_FONT = "Noto Serif CJK SC"
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
      "r": "http://schemas.openxmlformats.org/package/2006/relationships"}
URL = re.compile(r"https?://[^\s<>\"，。；！？、：]+")
PLACEHOLDER = re.compile(r"\{\{[^{}\n]+\}\}")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_runtime() -> Path:
    selected = os.environ.get("CODEX_PRIMARY_RUNTIME_PYTHON")
    if not selected:
        raise RuntimeError("CODEX_PRIMARY_RUNTIME_PYTHON is required.")
    primary = Path(selected)
    if Path(sys.executable).resolve() != primary.resolve():
        raise RuntimeError("Run this builder with $CODEX_PRIMARY_RUNTIME_PYTHON.")
    if not (SKILL / "scripts/docx_ooxml_patch.py").exists():
        raise FileNotFoundError("Set DOCUMENTS_SKILL_DIR to the installed documents skill.")
    return primary


def set_font(element, western=WESTERN_FONT, east_asia=CJK_FONT):
    rpr = element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    for key in ("ascii", "hAnsi", "cs"):
        fonts.set(qn("w:" + key), western)
    fonts.set(qn("w:eastAsia"), east_asia)
    for key in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn("w:" + key), None)


def style_font(style, size, bold=False):
    style.font.name = WESTERN_FONT
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor.from_string("000000")
    set_font(style.element)


def initialize_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(1)
    section.left_margin = section.right_margin = Inches(1)
    section.header_distance = section.footer_distance = Inches(.45)
    style_font(doc.styles["Normal"], 12)
    body = doc.styles["Normal"].paragraph_format
    body.line_spacing, body.space_before, body.space_after = 1.1, Pt(0), Pt(6)
    body.widow_control = True
    for name, size, bold in [
        ("Title", 18, False), ("Heading 1", 15, True),
        ("Heading 2", 13, True), ("Heading 3", 12, True),
        ("Heading 4", 12, True), ("Heading 5", 12, True),
        ("Heading 6", 12, True), ("Caption", 10, False),
        ("Footer", 9, False), ("Header", 9, False),
        ("List Bullet", 12, False), ("List Number", 12, False),
    ]:
        style_font(doc.styles[name], size, bold)
    for level in range(1, 7):
        fmt = doc.styles[f"Heading {level}"].paragraph_format
        fmt.keep_with_next = True
        fmt.keep_together = True
        fmt.space_before, fmt.space_after = Pt(12), Pt(6)
    doc.styles["Title"].paragraph_format.keep_with_next = True
    doc.styles["Title"].paragraph_format.space_after = Pt(12)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    # Font fallback for Chinese is explicit; the Latin style remains TNR.
    settings = doc.settings.element
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)
    doc.core_properties.subject = "经济金融机器学习课程研究报告"
    doc.core_properties.author = ""
    created_now = datetime.now(timezone.utc)
    doc.core_properties.created = created_now
    doc.core_properties.modified = created_now
    doc.core_properties.last_modified_by = "AI-assisted research"
    return doc


def closing_link(text, at):
    """Return label, destination and the next offset for a Markdown link."""
    end = text.find("]", at + 1)
    if end < 0 or not text.startswith("(", end + 1):
        return None
    depth, cursor = 1, end + 2
    while cursor < len(text):
        if text[cursor] == "\\":
            cursor += 2
            continue
        if text[cursor] == "(":
            depth += 1
        elif text[cursor] == ")":
            depth -= 1
            if depth == 0:
                return text[at + 1:end], text[end + 2:cursor].strip(), cursor + 1
        cursor += 1
    return None


def inline_parts(text, bold=False, italic=False, code=False, href=None):
    """Small, lossless parser for the report's inline Markdown convention."""
    result, buffer = [], []

    def flush():
        if buffer:
            result.append({"text": "".join(buffer), "bold": bold,
                           "italic": italic, "code": code, "href": href})
            buffer.clear()

    i = 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text) and text[i + 1] in "\\*_" + BT + "[]()|":
            buffer.append(text[i + 1]); i += 2; continue
        if text[i] == BT:
            end = text.find(BT, i + 1)
            if end > i:
                flush()
                result.append({"text": text[i + 1:end], "bold": bold,
                               "italic": italic, "code": True, "href": href})
                i = end + 1; continue
        if text.startswith("**", i):
            end = text.find("**", i + 2)
            if end > i:
                flush()
                result.extend(inline_parts(text[i + 2:end], True, italic, code, href))
                i = end + 2; continue
        if text[i] == "*" and i + 1 < len(text) and not text[i + 1].isspace():
            end = text.find("*", i + 1)
            if end > i + 1:
                flush()
                result.extend(inline_parts(text[i + 1:end], bold, True, code, href))
                i = end + 1; continue
        if text[i] == "[":
            linked = closing_link(text, i)
            if linked:
                label, target, end = linked
                if not target.startswith(("https://", "http://", "mailto:")):
                    raise ValueError("Only explicit external links are supported: " + target)
                flush()
                result.extend(inline_parts(label, bold, italic, code, target))
                i = end; continue
        matched = URL.match(text, i) if href is None else None
        if matched:
            target = matched.group(0).rstrip(".,;!?")
            while target.endswith(")") and target.count(")") > target.count("("):
                target = target[:-1]
            if target:
                flush()
                result.append({"text": target, "bold": bold, "italic": italic,
                               "code": code, "href": target})
                i += len(target); continue
        buffer.append(text[i]); i += 1
    flush()
    return result


def plain(text):
    return "".join(part["text"] for part in inline_parts(text))


def split_cells(line):
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|") and not value.endswith("\\|"):
        value = value[:-1]
    cells, current, code = [], [], False
    i = 0
    while i < len(value):
        char = value[i]
        if char == "\\" and i + 1 < len(value):
            current.extend((char, value[i + 1])); i += 2; continue
        if char == BT:
            code = not code
        if char == "|" and not code:
            cells.append("".join(current).strip()); current = []
        else:
            current.append(char)
        i += 1
    cells.append("".join(current).strip())
    return cells


def table_separator(line):
    return bool(line.strip().startswith("|")) and all(
        re.fullmatch(r":?-{3,}:?", cell) for cell in split_cells(line))


def parse_blocks(markdown):
    lines, blocks, i = markdown.splitlines(), [], 0
    list_group = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1; continue
        if line.startswith(BT * 3):
            language, contents = line[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].startswith(BT * 3):
                contents.append(lines[i]); i += 1
            if i == len(lines):
                raise ValueError("Unclosed fenced code block")
            if language in {"mermaid", "plantuml"}:
                raise ValueError("Export diagrams to local images before building Word.")
            blocks.append({"kind": "code", "lines": contents}); i += 1; continue
        image = re.fullmatch(r"!\[([^\]]*)\]\((.+)\)\s*", line)
        if image:
            blocks.append({"kind": "image", "alt": image[1], "path": image[2]})
            i += 1; continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            blocks.append({"kind": "heading", "level": len(heading[1]), "text": heading[2]})
            i += 1; continue
        if i + 1 < len(lines) and line.strip().startswith("|") and table_separator(lines[i + 1]):
            rows = [split_cells(line)]
            separators = split_cells(lines[i + 1])
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = split_cells(lines[i])
                if len(row) != len(rows[0]):
                    raise ValueError("Unequal Markdown table column counts")
                rows.append(row); i += 1
            if len(separators) != len(rows[0]):
                raise ValueError("Header delimiter column count mismatch")
            blocks.append({"kind": "table", "rows": rows, "separators": separators})
            continue
        listed = re.match(r"^(\s*)([-+*]|\d+[.)])\s+(.+)$", line)
        if listed:
            list_group += 1
            ordered = listed[2][0].isdigit()
            while i < len(lines):
                item = re.match(r"^(\s*)([-+*]|\d+[.)])\s+(.+)$", lines[i])
                if not item or item[2][0].isdigit() != ordered:
                    break
                if item[1]:
                    raise ValueError("Nested Markdown lists require an explicit renderer extension.")
                blocks.append({"kind": "list", "ordered": ordered,
                               "start": int(re.match(r"\d+", item[2])[0]) if ordered else 1,
                               "group": list_group, "text": item[3]})
                i += 1
            continue
        if re.fullmatch(r"\s*([-*_])(?:\s*\1){2,}\s*", line):
            blocks.append({"kind": "rule"}); i += 1; continue
        paragraph = [line]; i += 1
        while i < len(lines) and lines[i].strip():
            if re.match(r"^(#|!\[|\||" + BT * 3 + r"|[-+*] |\d+[.)] )", lines[i]):
                break
            paragraph.append(lines[i]); i += 1
        text = " ".join(s.strip() for s in paragraph)
        if "<" in text and re.search(r"</?[A-Za-z][^>]*>", text):
            raise ValueError("Raw HTML is unsupported; use native Markdown.")
        if "![" in text:
            raise ValueError("Images must occupy their own Markdown paragraph.")
        blocks.append({"kind": "paragraph", "text": text})
    return blocks


def write_inline(paragraph, text, expected, links, size=None):
    pieces = inline_parts(text)
    expected_text = "".join(piece["text"] for piece in pieces)
    if expected_text:
        expected.append(expected_text)
    for piece in pieces:
        run = paragraph.add_run(piece["text"])
        set_font(run._r)
        run.bold = True if piece["bold"] else None
        run.italic = True if piece["italic"] else None
        if size is not None:
            run.font.size = Pt(size)
        if piece["code"]:
            run.font.size = Pt(size or 10.5)
        if piece["href"]:
            run.font.color.rgb = RGBColor.from_string("1F4E79")
            run.font.underline = True
            relationship = paragraph.part.relate_to(piece["href"], RT.HYPERLINK, is_external=True)
            hyperlink = OxmlElement("w:hyperlink")
            hyperlink.set(qn("r:id"), relationship)
            paragraph._p.remove(run._r)
            hyperlink.append(run._r); paragraph._p.append(hyperlink)
            links.append(piece["href"])
    return expected_text


def numbering(doc, ordered, start):
    part = doc.part.numbering_part.element
    existing_abs = [int(x.get(qn("w:abstractNumId"))) for x in part.findall(qn("w:abstractNum"))]
    existing_num = [int(x.get(qn("w:numId"))) for x in part.findall(qn("w:num"))]
    abstract_id, num_id = max(existing_abs, default=-1) + 1, max(existing_num, default=0) + 1
    abstract = OxmlElement("w:abstractNum"); abstract.set(qn("w:abstractNumId"), str(abstract_id))
    level = OxmlElement("w:lvl"); level.set(qn("w:ilvl"), "0")
    for key, val in [("start", str(start)), ("numFmt", "decimal" if ordered else "bullet"),
                     ("lvlText", "%1." if ordered else "•"), ("lvlJc", "left")]:
        element = OxmlElement("w:" + key); element.set(qn("w:val"), val); level.append(element)
    ppr = OxmlElement("w:pPr")
    indent = OxmlElement("w:ind"); indent.set(qn("w:left"), "360"); indent.set(qn("w:hanging"), "180")
    ppr.append(indent); level.append(ppr); abstract.append(level); part.append(abstract)
    number = OxmlElement("w:num"); number.set(qn("w:numId"), str(num_id))
    aid = OxmlElement("w:abstractNumId"); aid.set(qn("w:val"), str(abstract_id))
    number.append(aid); part.append(number)
    return num_id


def numeric(text):
    return bool(re.fullmatch(r"[\s\d.,+\-−–—%<>=≤≥\[\]()；:eE/]+", plain(text)))


def column_widths(rows):
    n = len(rows[0])
    weights = []
    for i in range(n):
        lengths = [sum(1.7 if ord(char) > 0x2fff else 1 for char in plain(row[i])) for row in rows]
        ordered = sorted(lengths)
        q75 = ordered[min(len(ordered) - 1, int(.75 * len(ordered)))]
        weight = max(lengths[0], min(45, q75), 7) ** .72
        if all(numeric(row[i]) or not row[i] for row in rows[1:]):
            weight = min(weight, 7)
        weights.append(weight)
    minimum = .58 if n <= 9 else .45
    remaining = 6.5 - n * minimum
    if remaining <= 0:
        raise ValueError("Table too wide for a portrait report; split it explicitly in Markdown.")
    return [minimum + remaining * weight / sum(weights) for weight in weights]


def add_table(doc, block, expected, links):
    rows = block["rows"]; n = len(rows[0])
    widths = column_widths(rows)
    table = doc.add_table(rows=1, cols=n)
    table.autofit = False
    table.alignment = 0
    pr = table._tbl.tblPr
    for old in pr.findall(qn("w:tblBorders")):
        pr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + edge)
        for attr, val in (("val", "single"), ("sz", "4"), ("color", "D9D9D9")):
            el.set(qn("w:" + attr), val)
        borders.append(el)
    pr.append(borders)
    margins = OxmlElement("w:tblCellMar")
    for edge, value in (("top", "70"), ("bottom", "70"), ("left", "85"), ("right", "85")):
        node = OxmlElement("w:" + edge)
        node.set(qn("w:w"), value); node.set(qn("w:type"), "dxa"); margins.append(node)
    pr.append(margins)
    for column, width in zip(table.columns, widths):
        column.width = Inches(width)
    for row_index, values in enumerate(rows):
        row = table.rows[0] if row_index == 0 else table.add_row()
        trpr = row._tr.get_or_add_trPr()
        if max(map(len, values)) < 600:
            trpr.append(OxmlElement("w:cantSplit"))
        if row_index == 0:
            repeat = OxmlElement("w:tblHeader"); repeat.set(qn("w:val"), "true"); trpr.append(repeat)
        for col, (cell, value) in enumerate(zip(row.cells, values)):
            cell.width = Inches(widths[col]); cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(1)
            paragraph.paragraph_format.space_before = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.1
            paragraph.paragraph_format.keep_with_next = row_index == 0
            numeric_column = all(numeric(item[col]) or not item[col] for item in rows[1:])
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT if numeric(value) or (row_index == 0 and numeric_column) else WD_ALIGN_PARAGRAPH.LEFT
            write_inline(paragraph, value, expected, links, size=9.5 if n >= 7 else 10.5)
            if row_index == 0:
                for run in paragraph.runs:
                    run.bold = True
                shade = OxmlElement("w:shd"); shade.set(qn("w:fill"), "E9EEF2")
                cell._tc.get_or_add_tcPr().append(shade)
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(2)
    after.paragraph_format.space_before = Pt(0)
    after.paragraph_format.line_spacing = Pt(2)


def add_image(doc, block, source, expected, links, images):
    raw = block["path"].strip().strip("<>")
    if raw.startswith(("http://", "https://", "data:")):
        raise ValueError("Word figures must refer to local frozen images, not remote URLs.")
    image_path = Path(unquote(raw))
    if not image_path.is_absolute():
        image_path = source.parent / image_path
    image_path = image_path.resolve()
    if not image_path.is_file():
        raise FileNotFoundError(image_path)
    with Image.open(image_path) as figure:
        width_px, height_px = figure.size
    width = min(6.5, 6.5 * width_px / height_px)
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = bool(block["alt"])
    picture = paragraph.add_run().add_picture(str(image_path), width=Inches(width))
    picture._inline.docPr.set("descr", plain(block["alt"]))
    if block["alt"]:
        caption = doc.add_paragraph(style="Caption")
        write_inline(caption, block["alt"], expected, links, size=10)
        caption.paragraph_format.space_after = Pt(10)
    images.append({"path": str(image_path), "sha256": sha(image_path),
                   "width_pixels": width_px, "height_pixels": height_px})


def structure_check(path, expected, links, images):
    with zipfile.ZipFile(path) as z:
        xml = etree.fromstring(z.read("word/document.xml"))
        actual = []
        for paragraph in xml.xpath("./w:body//w:p", namespaces=NS):
            text = "".join(paragraph.xpath(".//w:t/text()", namespaces=NS))
            if text:
                actual.append(text)
        if actual != expected:
            first = next((i for i, pair in enumerate(zip(actual, expected)) if pair[0] != pair[1]),
                         min(len(actual), len(expected)))
            raise AssertionError(f"Word text differs from parsed source at unit {first}: "
                                 f"{actual[first:first+1]!r} != {expected[first:first+1]!r}")
        rel = etree.fromstring(z.read("word/_rels/document.xml.rels"))
        stored_links = [node.get("Target") for node in rel if node.get("Type") == RT.HYPERLINK]
        if set(stored_links) != set(links):
            raise AssertionError("Word hyperlink destinations differ from source")
        embedded = xml.xpath(".//*[local-name()='blip']/@*[local-name()='embed']")
        if len(embedded) != len(images):
            raise AssertionError("Embedded figure count differs from source")
        return {"pass": True, "paragraph_and_cell_text_exact": True,
                "semantic_text_units": len(expected),
                "semantic_text_sha256": hashlib.sha256("\n".join(expected).encode()).hexdigest(),
                "hyperlink_destinations_exact": True, "distinct_external_hyperlinks": len(set(links)),
                "embedded_figures": len(embedded),
                "native_tables": len(xml.xpath("./w:body/w:tbl", namespaces=NS)),
                "native_numbered_or_bulleted_items": len(xml.xpath(".//w:pPr/w:numPr", namespaces=NS))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--render", action="store_true", help="Render every page with the bundled document renderer")
    parser.add_argument("--render-dir", type=Path)
    parser.add_argument("--prototype", action="store_true", help="Allow a small sample only in a hidden internal directory")
    args = parser.parse_args()
    primary = require_runtime()
    source, output = args.source.resolve(), args.output.resolve()
    if not source.is_file():
        raise FileNotFoundError("Final Markdown has not been created: " + str(source))
    if output.suffix.lower() != ".docx":
        raise ValueError("Output must end in .docx")
    if args.prototype and not any(part.startswith(".") for part in output.parts):
        raise ValueError("Prototype output must remain inside a hidden internal directory.")
    text = source.read_text()
    if PLACEHOLDER.search(text):
        raise ValueError("Refusing unresolved manuscript placeholders.")
    if any(mark in text for mark in (":codex-file-citation", "\ue200", "\ue202", "\ue206")):
        raise ValueError("Resolve chat-only citation markup before Word conversion.")
    if not args.prototype and len(re.findall(r"[\u4e00-\u9fff]", text.split("## 参考资料")[0])) < 6000:
        raise ValueError("Refusing an incomplete final course report (fewer than 6000 body Chinese characters).")
    source_hash = sha(source)
    blocks = parse_blocks(text)
    doc = initialize_document()
    expected, links, images, list_ids = [], [], [], {}
    headings, first_title = 0, True
    for block in blocks:
        kind = block["kind"]
        if kind == "table":
            add_table(doc, block, expected, links)
        elif kind == "image":
            add_image(doc, block, source, expected, links, images)
        elif kind == "rule":
            # A native paragraph gap preserves a thematic separator without
            # introducing characters into the research manuscript.
            doc.add_paragraph().paragraph_format.space_after = Pt(6)
        elif kind == "code":
            for line in block["lines"]:
                paragraph = doc.add_paragraph()
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.0
                run = paragraph.add_run(line); set_font(run._r); run.font.size = Pt(10)
                if line:
                    expected.append(line)
        else:
            if kind == "heading":
                is_title = first_title and block["level"] == 1
                style = "Title" if is_title else f"Heading {max(1, block['level'] - 1)}"
                if is_title:
                    doc.core_properties.title = plain(block["text"]); first_title = False
                paragraph = doc.add_paragraph(style=style); headings += 1
            else:
                paragraph = doc.add_paragraph()
            if kind == "list":
                key = block["group"]
                if key not in list_ids:
                    list_ids[key] = numbering(doc, block["ordered"], block["start"])
                numpr = OxmlElement("w:numPr")
                level = OxmlElement("w:ilvl"); level.set(qn("w:val"), "0"); numpr.append(level)
                ident = OxmlElement("w:numId"); ident.set(qn("w:val"), str(list_ids[key])); numpr.append(ident)
                paragraph._p.get_or_add_pPr().append(numpr)
            write_inline(paragraph, block["text"], expected, links)
    output.parent.mkdir(parents=True, exist_ok=True)
    draft = output.with_suffix(".building.docx")
    doc.save(draft)
    sys.path.insert(0, str(SKILL / "scripts"))
    from docx_ooxml_patch import add_page_number_field_to_footer
    add_page_number_field_to_footer(draft)
    revised = Document(draft)
    for section in revised.sections:
        paragraphs = list(section.footer.paragraphs)
        for paragraph in paragraphs:
            if not paragraph._p.xpath(".//w:t|.//w:fldChar"):
                paragraph._p.getparent().remove(paragraph._p)
        for paragraph in section.footer.paragraphs:
            paragraph.style = revised.styles["Footer"]
            for run in paragraph.runs:
                set_font(run._r); run.font.size = Pt(9)
    revised.save(draft)
    check = structure_check(draft, expected, links, images)
    from collections import Counter
    citation_pattern = r"\[(?:D)?\d+\]"
    source_citations = Counter(re.findall(citation_pattern, text))
    word_citations = Counter(re.findall(citation_pattern, "\n".join(expected)))
    if source_citations != word_citations:
        raise AssertionError("Existing numbered citation markers changed during conversion.")
    check["numbered_citation_marker_counts_exact"] = True
    check["numbered_citation_marker_counts"] = dict(source_citations)
    if sha(source) != source_hash:
        raise RuntimeError("Source changed during document build.")
    draft.replace(output)
    render_dir = (args.render_dir or (HERE / ".prototype/rendered" if args.prototype
                                     else WORK / ".final-docx-build")).resolve()
    render_command = [str(primary), str(SKILL / "render_docx.py"), str(output),
                      "--output_dir", str(render_dir), "--emit_pdf"]
    if args.render:
        render_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(render_command, check=True)
    pages = sorted(render_dir.glob("page-*.png")) if args.render else []
    if args.render and not pages:
        raise RuntimeError("Renderer returned without any page images.")
    receipt = {"status": "BUILT_AWAITING_VISUAL_REVIEW", "prototype": args.prototype,
               "source": str(source), "source_sha256": source_hash,
               "artifact": str(output), "artifact_sha256": sha(output),
               "python": sys.executable, "runtime_bundle": os.environ.get("CODEX_PRIMARY_RUNTIME_BUNDLE_VERSION"),
               "documents_skill_dir": str(SKILL), "builder_sha256": sha(Path(__file__)),
               "format_only_conversion": True, "source_citation_numbering_preserved": True,
               "native_heading_count": headings, "structure_qa": check, "figures": images,
               "page_size": "US Letter", "margins_inches": 1,
               "western_font": WESTERN_FONT, "chinese_font": CJK_FONT,
               "render_command": render_command, "render_directory": str(render_dir),
               "rendered_pages": len(pages), "every_page_visual_review_completed": False,
               "final_visual_qa_path": str(WORK / "qa/docx_visual_review.json")}
    receipt_path = output.with_suffix(".docx.build.json")
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"artifact": str(output), "receipt": str(receipt_path),
                      "rendered_pages": len(pages), "structure_qa": check}, ensure_ascii=False))


if __name__ == "__main__":
    main()
