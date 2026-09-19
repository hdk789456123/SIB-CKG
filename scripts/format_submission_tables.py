import argparse
from pathlib import Path
import re

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


def set_cell_border(cell, **edges):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge_name, edge_data in edges.items():
        element = borders.find(qn(f"w:{edge_name}"))
        if element is None:
            element = OxmlElement(f"w:{edge_name}")
            borders.append(element)
        for key, value in edge_data.items():
            element.set(qn(f"w:{key}"), str(value))


def shade_cell(cell, fill="F2F4F7"):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.first_child_found_in("w:shd")
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side, value in {
        "top": top,
        "start": start,
        "bottom": bottom,
        "end": end,
    }.items():
        element = margins.find(qn(f"w:{side}"))
        if element is None:
            element = OxmlElement(f"w:{side}")
            margins.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")


def set_table_borders(table):
    dashed = {"val": "dashed", "sz": "4", "space": "0", "color": "D0D0D0"}
    solid = {"val": "single", "sz": "8", "space": "0", "color": "000000"}
    last_row = len(table.rows) - 1
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            borders = {
                "left": dashed,
                "right": dashed,
                "top": dashed,
                "bottom": dashed,
            }
            if row_index == 0:
                borders["top"] = solid
                borders["bottom"] = solid
            elif row_index == last_row:
                borders["bottom"] = solid
            set_cell_border(cell, **borders)
            set_cell_margins(cell)


def is_numeric_like(text):
    value = text.strip().replace(",", "")
    return bool(
        re.fullmatch(
            r"[-+]?(?:\d+(?:\.\d+)?%?|\d+/\d+(?:\s*\([^)]*\))?|[A-Za-z_]+=\S+)",
            value,
        )
    )


def format_table(table):
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index == 0:
                shade_cell(cell)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.05
                text = paragraph.text.strip()
                if row_index == 0 or is_numeric_like(text) or len(text) < 18:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                else:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in paragraph.runs:
                    run.font.size = Pt(8.5)
                    if row_index == 0:
                        run.bold = True
    set_table_borders(table)


def normalize_caption(paragraph):
    text = paragraph.text.strip()
    if not text:
        return
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(3)
    for run in paragraph.runs:
        run.bold = True
        run.font.size = Pt(10)


def main():
    parser = argparse.ArgumentParser(description="Normalize table formatting in a DOCX submission draft.")
    parser.add_argument("input", type=Path, help="Input DOCX path")
    parser.add_argument("output", type=Path, help="Output DOCX path")
    args = parser.parse_args()

    doc = Document(args.input)
    for table in doc.tables:
        format_table(table)

    table_count = len(doc.tables)
    for paragraph in doc.paragraphs:
        if re.match(r"^(?:表\s*\d+|Table\s*\d+)", paragraph.text.strip()):
            normalize_caption(paragraph)
    if table_count != 7:
        raise SystemExit(f"Expected 7 tables, found {table_count}")

    doc.save(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
