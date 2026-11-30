#!/usr/bin/env python3
"""按模板第 5 页生成实验四单篇，并从原有 Word 正文和插图合成四次实验。"""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import re
from runpy import run_path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT.parent / "task-requirement/计算机操作系统实验要求.docx"
STUDENT = "052403137_王智壹_"
# 沿用前一份报告的楷体正文、代码字体、题名段落属性与双列表格。
style = run_path(str(ROOT.parent / "task3/scripts/build_report.py"))
paragraph, inline, data_table = style["paragraph"], style["inline"], style["sem_table"]
TEMPLATE = style["TEMPLATE"]
TITLES = {TEMPLATE.paragraphs[i].text: i for i in (93, 94, 97, 128)}
WIDTH_CM = {"framework": 6.2, "01-build": 17.8, "02-relocate": 9.8,
            "03-check": 11.4, "04-compare": 10.1, "05-clock": 12.1}


def add_figure(doc, caption, filename, note):
    width = WIDTH_CM[Path(filename).stem]
    if note:
        table = doc.add_table(rows=1, cols=2)
        table.autofit = False
        for i, cm in enumerate((width + .55, 18.1 - width - .55)):
            table.columns[i].width = Cm(cm)
            table.cell(0, i).width = Cm(cm)
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        p = table.cell(0, 0).paragraphs[0]
        cell = table.cell(0, 1)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        body = cell.paragraphs[0]
        body.paragraph_format.line_spacing = Pt(15)
        inline(body, note, 10.5)
    else:
        p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.keep_with_next = True
    drawing = p.add_run().add_picture(str(ROOT / filename), width=Cm(width))
    drawing._inline.docPr.set("descr", caption)
    paragraph(doc, caption, size=9.5, center=True, after=4)


def append_lab(doc, *, new_page):
    cover = paragraph(doc, "《计算机操作系统》上机实验报告 EX4", size=12,
                      bold=True, center=True, heading=True)
    cover.paragraph_format.page_break_before = new_page
    blocks = iter(re.split(r"\n\s*\n", (ROOT / "report.md").read_text().strip()))
    page_break = beside = False
    for block in blocks:
        if block == "<!-- 分页 -->":
            page_break = True
        elif block == "<!-- 图文并排 -->":
            beside = True
        elif block.startswith("#"):
            marks, title = block.split(" ", 1)
            p = paragraph(doc, title, original=TITLES.get(title),
                          size={"#": 15, "##": 12, "###": 11.5}[marks],
                          bold=True, center=(marks == "#"), before=4, heading=True)
            p.paragraph_format.page_break_before = page_break
            page_break = False
        elif block.startswith("学号"):
            paragraph(doc, block, size=10, center=True, after=5)
        elif re.match(r"\d+\. ", block):
            for item in block.splitlines():
                n, text = item.split(". ", 1)
                paragraph(doc, n + "．" + text, original=95, after=1)
        elif block.startswith("|"):
            data_table(doc, block.splitlines())
        elif block.startswith("!["):
            caption, filename = re.fullmatch(r"!\[(.+)\]\((.+)\)", block).groups()
            add_figure(doc, caption, filename, next(blocks) if beside else None)
            beside = False
        else:
            paragraph(doc, block, indent=True)


def previous(folder, number):
    for prefix in ("OSEX", "OS_EX"):
        path = ROOT.parent / folder / f"{STUDENT}{prefix}{number}.docx"
        if path.is_file():
            return Document(path)
    raise FileNotFoundError(f"Missing EX{number} Word report in {folder}")


def append_existing(doc, source):
    """插入实验三已完成的正文，并将图片关系映射到合订稿自己的媒体目录。"""
    body = doc._element.body
    next_id = max(map(int, body.xpath(".//wp:docPr/@id")), default=0) + 1
    for i, original in enumerate(source._element.body):
        if original.tag == qn("w:sectPr"):
            continue
        element = deepcopy(original)
        if i == 0:
            Paragraph(element, doc._body).paragraph_format.page_break_before = True
        for image in element.xpath(".//a:blip"):
            old = image.get(qn("r:embed"))
            part = source.part.related_parts[old]
            rel, _ = doc.part.get_or_add_image(BytesIO(part.blob))
            image.set(qn("r:embed"), rel)
        for prop in element.xpath(".//wp:docPr"):
            prop.set("id", str(next_id))
            next_id += 1
        body.insert_element_before(element, "w:sectPr")


if __name__ == "__main__":
    single = Document(COURSE)
    single._element.body.clear_content()
    for rel in list(single.part.rels.values()):
        if rel.reltype.endswith(("/image", "/hyperlink")):
            single.part.drop_rel(rel.rId)
    append_lab(single, new_page=False)
    single.core_properties.title = "计算机操作系统上机实验报告 EX4"
    single.core_properties.author = "王智壹"
    single.save(ROOT / f"{STUDENT}OSEX4.docx")

    combined = previous("task1&2", "12")
    append_existing(combined, previous("task3", "3"))
    append_lab(combined, new_page=True)
    combined.core_properties.title = "计算机操作系统上机实验报告 EX1、EX2、EX3、EX4"
    combined.save(ROOT / f"{STUDENT}OSEX1234.docx")
