"""Enrich internal/store/data/municipalities.json.gz with JIS X 0402 and ISO3 codes."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(ROOT))

from parsers.common_jis import (
    COUNTRY_EN_TO_ISO3,
    PREF_TO_CODE,
    extract_parent_jis,
    normalize_jp_name,
    strip_jis_check_digit,
)
from parsers.xlsx_reader import read_xlsx_sheets

MUNI_PATH = REPO_ROOT / "internal/store/data/municipalities.json.gz"
JIS_XLSX = ROOT / "cache/soumu_jis_codes.xlsx"


def load_jis_lookup() -> dict[tuple[str, str], str]:
    """Return (pref_name, normalized_muni_name) -> 5-digit JIS code."""
    sheets = read_xlsx_sheets(JIS_XLSX)
    lookup: dict[tuple[str, str], str] = {}
    for sheet_name, rows in sheets.items():
        for row in rows[1:]:
            if len(row) < 3:
                continue
            code5 = strip_jis_check_digit(row[0])
            pref = row[1].strip()
            muni = row[2].strip()
            if not code5 or not pref or not muni:
                continue
            lookup[(pref, normalize_jp_name(muni))] = code5
    return lookup


def main() -> None:
    jis_lookup = load_jis_lookup()
    print(f"Loaded {len(jis_lookup)} JIS entries from {JIS_XLSX.name}")

    with gzip.open(MUNI_PATH, "rt", encoding="utf-8") as f:
        munis = json.load(f)

    jp_matched = 0
    jp_unmatched = []
    gl_matched = 0
    gl_unmatched = []

    for m in munis:
        if m.get("group") == "japan":
            pref = m.get("prefecture", "")
            name = m.get("name", "")
            pref_code = PREF_TO_CODE.get(pref, "")
            norm_name = normalize_jp_name(name)
            jis_code = jis_lookup.get((pref, norm_name), "")
            if not jis_code:
                # Special handling for known variants
                alt = norm_name.replace("大島町", "大島町").replace("市", "市")
                jis_code = jis_lookup.get((pref, alt), "")
            m["countryCode"] = "JPN"
            if pref_code:
                m["prefCode"] = pref_code
            if jis_code:
                m["jisCode"] = jis_code
                parent = extract_parent_jis(name, pref_code, jis_code)
                if parent:
                    m["parentJisCode"] = parent
                jp_matched += 1
            else:
                jp_unmatched.append((m["id"], pref, name))
        else:
            c_en = m.get("countryEn", "")
            iso3 = COUNTRY_EN_TO_ISO3.get(c_en, "")
            if iso3:
                m["countryCode"] = iso3
                gl_matched += 1
            else:
                gl_unmatched.append((m["id"], c_en))

    print(f"Japan matched: {jp_matched}/{jp_matched + len(jp_unmatched)}")
    if jp_unmatched:
        print("Japan unmatched samples:", jp_unmatched[:20])
    print(f"Global matched: {gl_matched}/{gl_matched + len(gl_unmatched)}")
    if gl_unmatched:
        print("Global unmatched:", gl_unmatched)

    if jp_unmatched or gl_unmatched:
        sys.exit(1)

    with gzip.open(MUNI_PATH, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(munis, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Successfully updated {MUNI_PATH}")


if __name__ == "__main__":
    main()
