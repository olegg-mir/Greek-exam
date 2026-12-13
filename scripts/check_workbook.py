"""Verify the exported workbook and install native links on the sources sheet."""

import json
import pathlib
import re
import shutil
import zipfile

import openpyxl
from lxml import etree


ROOT = pathlib.Path(__file__).resolve().parents[1]
BOOK = ROOT / "greek-exam-vocabulary.xlsx"
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"


def namespaced(namespace, name):
    return f"{{{namespace}}}{name}"


def link_sources(workbook, urls):
    temp = workbook.with_suffix(".linked.xlsx")
    with zipfile.ZipFile(workbook) as source:
        info = etree.fromstring(source.read("xl/workbook.xml"))
        row = next(item for item in info.find(namespaced(MAIN, "sheets")) if item.get("name") == "Источники")
        key = row.get(namespaced(DOC, "id"))
        rels = etree.fromstring(source.read("xl/_rels/workbook.xml.rels"))
        relative = next(item.get("Target") for item in rels if item.get("Id") == key)
        path = relative.lstrip("/") if relative.startswith("/") else "xl/" + relative
        location = pathlib.PurePosixPath(path)
        relpath = str(location.parent / "_rels" / (location.name + ".rels"))
        sheet = etree.fromstring(source.read(path))
        if sheet.find(namespaced(MAIN, "hyperlinks")) is not None:
            return
        relationships = (etree.fromstring(source.read(relpath)) if relpath in source.namelist()
                         else etree.Element(namespaced(RELS, "Relationships"), nsmap={None: RELS}))
        links = etree.Element(namespaced(MAIN, "hyperlinks"))
        for i, (cell, url) in enumerate(urls.items(), 1):
            hyperlink_id = "WebLink" + str(i)
            rel = etree.SubElement(relationships, namespaced(RELS, "Relationship"))
            rel.attrib.update({"Id": hyperlink_id, "Type": DOC + "/hyperlink", "Target": url, "TargetMode": "External"})
            element = etree.SubElement(links, namespaced(MAIN, "hyperlink"))
            element.set("ref", cell)
            element.set(namespaced(DOC, "id"), hyperlink_id)
        later = {namespaced(MAIN, value) for value in ("printOptions", "pageMargins", "pageSetup", "headerFooter",
                 "rowBreaks", "colBreaks", "customProperties", "cellWatches", "ignoredErrors", "drawing",
                 "legacyDrawing", "picture", "oleObjects", "controls", "webPublishItems", "tableParts", "extLst")}
        position = next((i for i, item in enumerate(sheet) if item.tag in later), len(sheet))
        sheet.insert(position, links)
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as result:
            for record in source.infolist():
                if record.filename in (path, relpath):
                    continue
                result.writestr(record, source.read(record))
            result.writestr(path, etree.tostring(sheet, encoding="UTF-8", xml_declaration=True))
            result.writestr(relpath, etree.tostring(relationships, encoding="UTF-8", xml_declaration=True))
    temp.replace(workbook)


def main():
    dataset = json.loads((ROOT / "docs/data/words.json").read_bytes())
    phrases = json.loads((ROOT / "docs/data/phrases.json").read_bytes())
    data = {x["id"]: x for x in dataset}
    file = openpyxl.load_workbook(BOOK, read_only=False, data_only=True)
    all_words = list(file["Слова"].iter_rows(min_row=6, min_col=2, max_col=25, values_only=True))
    assert len(all_words) == len(data), (len(all_words), len(data))
    for row in all_words:
        record = data[row[-1]]
        assert row[1:3] == (record["ru"], record["en"])
        assert row[20] == record.get("origin")
        for i, level in enumerate(("A2", "B1")):
            assert row[6 + i] == record["ranks"].get(level)
            assert row[8 + i] == record["freq"][level]["exams"]
    for level in ("A2", "B1"):
        level_rows = list(file[level].iter_rows(min_row=6, min_col=2, max_col=15, values_only=True))
        assert len(level_rows) == sum(level in record["ranks"] for record in data.values())
        for index, row in enumerate(level_rows, 1):
            assert row[0] == index == data[row[-1]]["ranks"][level]
    assert file["Формы"].max_row == 5 + sum(len(x["forms"]) for x in dataset)
    assert file["Фразы"].max_row == 5 + len(phrases)
    phrases_by_id = {phrase["id"]: phrase for phrase in phrases}
    for row in file["Фразы"].iter_rows(min_row=6, min_col=10, max_col=13, values_only=True):
        example = phrases_by_id[row[-1]]["example"]
        assert row[:3] == (example["el"], example["ru"], example["en"])
    assert file["Примеры"].max_row == 5 + len(data)
    for row in file["Примеры"].iter_rows(min_row=6, min_col=3, max_col=7, values_only=True):
        example = data[row[-1]]["example"]
        assert row[:3] == (example["el"], example["ru"], example["en"])
    assert all(sheet.freeze_panes == "A6" and sheet.tables for sheet in file)
    sources = {c.coordinate: c.value for c in file["Источники"]["L"] if isinstance(c.value, str) and
               re.match(r"https://", c.value)}
    assert len(sources) >= 7
    file.close()
    link_sources(BOOK, sources)
    file = openpyxl.load_workbook(BOOK)
    for address, url in sources.items():
        assert file["Источники"][address].hyperlink.target == url
    file.close()
    shutil.copyfile(BOOK, ROOT / "docs/greek-exam-vocabulary.xlsx")
    print("Excel verified:", len(data), "cards,", len(phrases), "phrases and",
          len(sources), "native links.")


if __name__ == "__main__":
    main()
