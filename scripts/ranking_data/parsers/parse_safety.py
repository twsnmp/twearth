"""Parsers for domestic safety datasets (J-SHIS, NPA R07 crime PDF, NPA 2025 traffic CSV, SSDSE-A)."""

from __future__ import annotations

import csv
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from .common_jis import CODE_TO_PREF, PREF_TO_CODE, normalize_jp_name, strip_jis_check_digit


def parse_ssdse_a(csv_path: Path) -> dict[str, dict]:
    """Parse SSDSE-A CSV into dict keyed by 5-digit JIS code."""
    out: dict[str, dict] = {}
    with open(csv_path, encoding="cp932", errors="replace") as f:
        r = csv.reader(f)
        codes = next(r)
        _years = next(r)
        _names = next(r)
        idx = {c: i for i, c in enumerate(codes)}

        def fval(row: list[str], col: str) -> float | None:
            i = idx.get(col)
            if i is None or i >= len(row):
                return None
            s = row[i].strip().replace(",", "")
            if not s or s in ("-", "…", "X", "x"):
                return None
            try:
                return float(s)
            except ValueError:
                return None

        for row in r:
            if not row or len(row) < 5:
                continue
            raw_code = row[0].strip().lstrip("R")
            jis = strip_jis_check_digit(raw_code)
            if len(jis) != 5:
                continue
            pop = fval(row, "A1101")
            rev = fval(row, "D3201")
            tax = fval(row, "D320101")
            exp = fval(row, "D3203")
            dis_rec = fval(row, "D320311")
            hosp = fval(row, "I510120") or 0.0
            clin = fval(row, "I5102") or 0.0
            entry: dict = {}
            if pop and pop > 0:
                entry["population"] = int(pop)
                if tax is not None:
                    # D320101 is in thousand JPY
                    entry["localTaxPerCapitaK"] = round(tax / pop, 1)
                entry["clinicsPer10k"] = round((hosp + clin) / (pop / 10000.0), 2)
            if exp and exp > 0 and dis_rec is not None:
                entry["disasterRecoveryPct"] = round((dis_rec / exp) * 100.0, 2)
            if rev and rev > 0 and tax is not None:
                entry["localTaxSharePct"] = round((tax / rev) * 100.0, 1)
            out[jis] = entry
    return out


def parse_jshis(json_path: Path) -> dict[str, dict]:
    """Load cached J-SHIS hazard data keyed by municipality ID."""
    if not json_path.exists():
        return {}
    return json.loads(json_path.read_text(encoding="utf-8"))


# NPA police prefecture code -> 2-digit JIS prefecture code
_NPA_TO_JIS_PREF: dict[str, str] = {
    "10": "01", "11": "01", "12": "01", "13": "01", "14": "01",
    "20": "02", "21": "03", "22": "04", "23": "05", "24": "06", "25": "07",
    "30": "13",
    "40": "08", "41": "09", "42": "10", "43": "11", "44": "12", "45": "14",
    "46": "15", "47": "19", "48": "20", "49": "22",
    "50": "16", "51": "17", "52": "18", "53": "21", "54": "23", "55": "24",
    "60": "25", "61": "26", "62": "27", "63": "28", "64": "29", "65": "30",
    "70": "31", "71": "32", "72": "33", "73": "34", "74": "35",
    "80": "36", "81": "37", "82": "38", "83": "39",
    "90": "40", "91": "41", "92": "42", "93": "43", "94": "44", "95": "45", "96": "46", "97": "47",
}


def parse_npa_traffic(csv_path: Path) -> dict[str, dict]:
    """Aggregate NPA honhyo_2025.csv by 5-digit JIS code."""
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"accidents": 0, "fatalities": 0, "injuries": 0})
    with open(csv_path, encoding="cp932", errors="replace") as f:
        r = csv.reader(f)
        hdr = next(r)
        # Find columns dynamically
        col_pref = next((i for i, h in enumerate(hdr) if "都道府県" in h), 1)
        col_muni = next((i for i, h in enumerate(hdr) if "市区町村" in h), 9)
        col_dead = next((i for i, h in enumerate(hdr) if "死者数" in h), 5)
        col_inj = next((i for i, h in enumerate(hdr) if "負傷者数" in h), 6)

        for row in r:
            if len(row) <= max(col_pref, col_muni, col_dead, col_inj):
                continue
            p_raw = row[col_pref].strip().zfill(2)
            m_raw = row[col_muni].strip()
            p_code = _NPA_TO_JIS_PREF.get(p_raw)
            if not p_code or not m_raw.isdigit():
                continue
            m_code = m_raw.zfill(3)
            jis = p_code + m_code
            d = int(row[col_dead]) if row[col_dead].strip().isdigit() else 0
            inj = int(row[col_inj]) if row[col_inj].strip().isdigit() else 0
            counts[jis]["accidents"] += 1
            counts[jis]["fatalities"] += d
            counts[jis]["injuries"] += inj
    return dict(counts)


def parse_npa_crime_pdf(pdf_path: Path) -> dict[str, dict]:
    """Extract latest prefectural crime rate (per 100k pop) from NPA PDF using Swift PDFKit."""
    swift_code = f'''
import Foundation
import PDFKit
let url = URL(fileURLWithPath: "{pdf_path}")
if let doc = PDFDocument(url: url) {{
    for i in 18...21 {{
        if i < doc.pageCount, let s = doc.page(at: i)?.string {{
            print("===PAGE_\\(i+1)===")
            print(s)
        }}
    }}
}}
'''
    proc = subprocess.run(
        ["swift", "-module-cache-path", "/tmp/swift_mod", "-e", swift_code],
        capture_output=True,
        text=True,
        check=True,
    )
    text = proc.stdout
    # Find page with 図表：１－５－２（都道府県別人口 10 万人当たり刑法犯認知件数）
    m_sec = re.search(r"図表：１－５－２.*?(?====PAGE_|\Z)", text, re.DOTALL)
    if not m_sec:
        return {}
    sec = m_sec.group(0)
    # Match prefecture names (spaces stripped) followed by numeric series; R7 is the last column
    # In NPA tables, 47 prefectures appear in standard order (Hokkaido .. Okinawa),
    # with short names like "北 海 道", "青 森", "東 京", "神 奈 川", etc.
    # Let's extract lines/tokens cleanly.
    pref_short = {
        "北海道": "01", "青森": "02", "岩手": "03", "宮城": "04", "秋田": "05",
        "山形": "06", "福島": "07", "東京": "13", "茨城": "08", "栃木": "09",
        "群馬": "10", "埼玉": "11", "千葉": "12", "神奈川": "14", "新潟": "15",
        "山梨": "19", "長野": "20", "静岡": "22", "富山": "16", "石川": "17",
        "福井": "18", "岐阜": "21", "愛知": "23", "三重": "24", "滋賀": "25",
        "京都": "26", "大阪": "27", "兵庫": "28", "奈良": "29", "和歌山": "30",
        "鳥取": "31", "島根": "32", "岡山": "33", "広島": "34", "山口": "35",
        "徳島": "36", "香川": "37", "愛媛": "38", "高知": "39", "福岡": "40",
        "佐賀": "41", "長崎": "42", "熊本": "43", "大分": "44", "宮崎": "45",
        "鹿児島": "46", "沖縄": "47",
    }
    # Collapse spaces between kanji in prefecture names
    cleaned = sec
    for short in sorted(pref_short.keys(), key=len, reverse=True):
        spaced = r"\s*".join(list(short))
        cleaned = re.sub(spaced, f" @@{short}@@ ", cleaned)

    # In NPA table 1-5-2, the first block has H28..R5 (8 numbers), then R6 (47+ numbers), then R7 (47+ numbers)
    # Wait: let's check both possibilities by inspecting tokens!
    out: dict[str, dict] = {}
    # Extract all numbers after R7 marker if split into columns, OR per-row if 10 numbers follow each pref
    tokens = cleaned.split()
    pref_order: list[str] = []
    per_pref_nums: dict[str, list[float]] = {}
    cur_pref: str | None = None
    after_r7_nums: list[float] = []
    in_r7 = False
    for tok in tokens:
        if tok.startswith("@@") and tok.endswith("@@"):
            cur_pref = tok[2:-2]
            if cur_pref not in pref_order:
                pref_order.append(cur_pref)
                per_pref_nums[cur_pref] = []
            continue
        if tok == "R7":
            in_r7 = True
            continue
        try:
            val = float(tok.replace(",", ""))
        except ValueError:
            continue
        if in_r7:
            after_r7_nums.append(val)
        elif cur_pref is not None:
            per_pref_nums[cur_pref].append(val)

    # If R7 column appears at the end (like table 1-5-1 where R5, R6, R7 are column blocks):
    # Check count of after_r7_nums: total(1) + hokkaido(1) + tohoku_sum(1) + 7 + tokyo(1) + kanto_sum(1) + ... = 55 rows!
    # Wait: 47 prefs + 1 total + 7 regional sums = 55 rows!
    if len(after_r7_nums) >= 55:
        # Map the 55 rows in exact NPA table order
        row_labels = [
            "TOTAL", "01", "SUM_TOHOKU", "02", "03", "04", "05", "06", "07",
            "13", "SUM_KANTO", "08", "09", "10", "11", "12", "14", "15", "19", "20", "22",
            "SUM_CHUBU", "16", "17", "18", "21", "23", "24",
            "SUM_KINKI", "25", "26", "27", "28", "29", "30",
            "SUM_CHUGOKU", "31", "32", "33", "34", "35",
            "SUM_SHIKOKU", "36", "37", "38", "39",
            "SUM_KYUSHU", "40", "41", "42", "43", "44", "45", "46", "47",
        ]
        # Take the last 55 values if R6/R7 are stacked, or first 55 after R7
        vals = after_r7_nums[:55]
        for lbl, val in zip(row_labels, vals):
            if lbl.isdigit():
                out[lbl] = {"crimePer100k": round(val, 1), "crimeYear": 2025}
    elif len(per_pref_nums) >= 47:
        for short, pcode in pref_short.items():
            nums = per_pref_nums.get(short, [])
            if nums:
                out[pcode] = {"crimePer100k": round(nums[-1], 1), "crimeYear": 2025}
    return out
