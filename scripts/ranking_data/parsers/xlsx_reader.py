"""Zero-dependency XLSX reader using Python standard library (zipfile + xml.etree.ElementTree)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

_NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _col_to_index(cell_ref: str) -> int:
    col = 0
    for ch in cell_ref:
        if "A" <= ch <= "Z":
            col = col * 26 + (ord(ch) - ord("A") + 1)
        elif "a" <= ch <= "z":
            col = col * 26 + (ord(ch) - ord("a") + 1)
        else:
            break
    return max(0, col - 1)


def read_xlsx_sheets(path: str | Path) -> dict[str, list[list[str]]]:
    """Read all sheets from an .xlsx file into a dict of sheet_name -> rows of strings."""
    result: dict[str, list[list[str]]] = {}
    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{_NS_MAIN}si"):
                # Exclude phonetic ruby (<rPh>) elements so furigana is not concatenated
                parts: list[str] = []
                for child in si:
                    if child.tag == f"{_NS_MAIN}t":
                        parts.append(child.text or "")
                    elif child.tag == f"{_NS_MAIN}r":
                        t_el = child.find(f"{_NS_MAIN}t")
                        if t_el is not None:
                            parts.append(t_el.text or "")
                shared_strings.append("".join(parts))

        # Map sheet names via workbook.xml and workbook.xml.rels
        sheet_targets: list[tuple[str, str]] = []
        if "xl/workbook.xml" in zf.namelist() and "xl/_rels/workbook.xml.rels" in zf.namelist():
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rel_map: dict[str, str] = {}
            for rel in rels_root:
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "")
                if rid and target:
                    if not target.startswith("xl/"):
                        target = "xl/" + target.lstrip("/")
                    rel_map[rid] = target
            for sh in wb_root.iter(f"{_NS_MAIN}sheet"):
                name = sh.attrib.get("name", "Sheet")
                rid = sh.attrib.get(f"{_NS_REL}id", "")
                if rid in rel_map:
                    sheet_targets.append((name, rel_map[rid]))

        if not sheet_targets:
            for name in sorted(zf.namelist()):
                if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                    sheet_targets.append((Path(name).stem, name))

        for name, target in sheet_targets:
            if target not in zf.namelist():
                continue
            ws_root = ET.fromstring(zf.read(target))
            rows: list[list[str]] = []
            for row_el in ws_root.iter(f"{_NS_MAIN}row"):
                row_vals: dict[int, str] = {}
                max_col = -1
                for c_el in row_el.findall(f"{_NS_MAIN}c"):
                    ref = c_el.attrib.get("r", "")
                    col_idx = _col_to_index(ref) if ref else (max_col + 1)
                    max_col = max(max_col, col_idx)
                    ctype = c_el.attrib.get("t", "")
                    val = ""
                    if ctype == "s":
                        v_el = c_el.find(f"{_NS_MAIN}v")
                        if v_el is not None and v_el.text is not None:
                            idx = int(v_el.text)
                            if 0 <= idx < len(shared_strings):
                                val = shared_strings[idx]
                    elif ctype == "inlineStr":
                        is_el = c_el.find(f"{_NS_MAIN}is")
                        if is_el is not None:
                            val = "".join(t.text or "" for t in is_el.iter(f"{_NS_MAIN}t"))
                    else:
                        v_el = c_el.find(f"{_NS_MAIN}v")
                        if v_el is not None and v_el.text is not None:
                            val = v_el.text
                    row_vals[col_idx] = val
                if max_col >= 0:
                    row = [row_vals.get(i, "") for i in range(max_col + 1)]
                    rows.append(row)
            result[name] = rows
    return result
