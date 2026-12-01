"""Parsers for domestic livability datasets (MLIT L01 land price, MIC CPI, MIC fiscal, MHLW care & NHI)."""

from __future__ import annotations

import json
import zipfile
from collections import defaultdict
from pathlib import Path

from .common_jis import CODE_TO_PREF, PREF_TO_CODE, normalize_jp_name, strip_jis_check_digit
from .xlsx_reader import read_xlsx_sheets


def parse_mlit_l01(zip_path: Path) -> dict[str, dict]:
    """Parse MLIT L01 GeoJSON ZIP into municipality residential land price mean & YoY%."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        gj_name = next(n for n in zf.namelist() if n.lower().endswith(".geojson"))
        gj = json.loads(zf.read(gj_name))

    res_prices: dict[str, list[float]] = defaultdict(list)
    res_yoy: dict[str, list[float]] = defaultdict(list)
    all_prices: dict[str, list[float]] = defaultdict(list)
    all_yoy: dict[str, list[float]] = defaultdict(list)

    for feat in gj.get("features") or []:
        props = feat.get("properties") or {}
        jis = strip_jis_check_digit(props.get("L01_001") or props.get("L01_004") or "")
        if len(jis) != 5:
            continue
        price = props.get("L01_008")
        yoy = props.get("L01_009")
        use = str(props.get("L01_028") or "")
        try:
            p_val = float(price)
        except (TypeError, ValueError):
            continue
        if p_val <= 0:
            continue
        all_prices[jis].append(p_val)
        try:
            if yoy is not None:
                all_yoy[jis].append(float(yoy))
        except (TypeError, ValueError):
            pass
        if "住宅" in use:
            res_prices[jis].append(p_val)
            try:
                if yoy is not None:
                    res_yoy[jis].append(float(yoy))
            except (TypeError, ValueError):
                pass

    out: dict[str, dict] = {}
    for jis in set(all_prices.keys()):
        plist = res_prices.get(jis) or all_prices[jis]
        ylist = res_yoy.get(jis) or all_yoy.get(jis) or []
        entry = {
            "landPriceJpySqm": round(sum(plist) / len(plist)),
            "landSampleCount": len(plist),
        }
        if ylist:
            entry["landPriceYoYPct"] = round(sum(ylist) / len(ylist), 2)
        out[jis] = entry
    return out


def parse_mic_cpi(xlsx_path: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    """Parse e-Stat CPI regional difference Excel into (by_pref_code, by_city_jis)."""
    sheets = read_xlsx_sheets(xlsx_path)
    rows = next(iter(sheets.values()))
    by_pref: dict[str, dict] = {}
    by_city: dict[str, dict] = {}

    def fval(s: str) -> float | None:
        s = (s or "").strip()
        if not s or s in ("…", "-", "－"):
            return None
        try:
            return float(s)
        except ValueError:
            return None

    for row in rows[10:]:
        if len(row) < 15:
            continue
        code = (row[9] or "").strip()
        if len(code) != 5 or not code.isdigit():
            continue
        total = fval(row[12])
        ex_rent = fval(row[13])
        food = fval(row[14]) if len(row) > 14 else None
        util = fval(row[16]) if len(row) > 16 else None
        if ex_rent is None and total is None:
            continue
        item = {}
        if ex_rent is not None:
            item["cpiIndexExRent"] = round(ex_rent, 1)
        if total is not None:
            item["cpiIndexTotal"] = round(total, 1)
        if food is not None:
            item["cpiFoodIndex"] = round(food, 1)
        if util is not None:
            item["cpiUtilityIndex"] = round(util, 1)

        if code == "00000" or code.startswith("000"):
            continue
        if code.endswith("000"):
            by_pref[code[:2]] = item
        else:
            by_city[code] = item
    return by_pref, by_city


def parse_mic_fiscal(xlsx_path: Path) -> dict[str, dict]:
    """Parse MIC R06 municipal fiscal indicators Excel."""
    sheets = read_xlsx_sheets(xlsx_path)
    rows = next(iter(sheets.values()))
    out: dict[str, dict] = {}

    def fval(s: str) -> float | None:
        s = (s or "").strip()
        if not s or s in ("－", "-", "…"):
            return None
        try:
            return float(s)
        except ValueError:
            return None

    for row in rows[2:]:
        if len(row) < 7:
            continue
        jis = strip_jis_check_digit(row[0])
        if len(jis) != 5:
            continue
        entry: dict = {}
        if (v := fval(row[3])) is not None:
            entry["fiscalCapIndex"] = round(v, 2)
        if (v := fval(row[4])) is not None:
            entry["currentBalancePct"] = round(v, 1)
        if (v := fval(row[5])) is not None:
            entry["realDebtServicePct"] = round(v, 1)
        if len(row) > 6 and (v := fval(row[6])) is not None:
            entry["futureBurdenPct"] = round(v, 1)
        if entry:
            out[jis] = entry
    return out


def parse_mhlw_care(xlsx_path: Path, name_to_jis: dict[tuple[str, str], str]) -> dict[str, dict]:
    """Parse MHLW 9th Care Insurance Excel by (pref, muni) name -> JIS code."""
    sheets = read_xlsx_sheets(xlsx_path)
    rows = next(iter(sheets.values()))
    out: dict[str, dict] = {}
    for row in rows[4:]:
        if len(row) < 4:
            continue
        pref = (row[0] or "").strip()
        muni = (row[1] or "").strip()
        val_str = (row[3] or "").strip()
        if not pref or not muni or not val_str:
            continue
        try:
            monthly = round(float(val_str))
        except ValueError:
            continue
        jis = name_to_jis.get((pref, normalize_jp_name(muni)), "")
        if jis and 1500 <= monthly <= 20000:
            out[jis] = {"careInsuranceMonthly": monthly}
    return out


def parse_mhlw_nhi(xlsx_path: Path, name_to_jis: dict[tuple[str, str], str]) -> dict[str, dict]:
    """Parse MHLW NHI regional difference Excel (sheet '7') -> JIS code."""
    sheets = read_xlsx_sheets(xlsx_path)
    rows = sheets.get("7") or []
    out: dict[str, dict] = {}
    for row in rows[7:]:
        if len(row) < 9:
            continue
        pref_num = (row[0] or "").strip()
        pref = CODE_TO_PREF.get(pref_num.zfill(2), "") if pref_num.isdigit() else (row[2] or "").strip()
        muni = (row[3] or "").strip()
        if not pref or not muni or muni == "全国平均":
            continue
        try:
            std_amt = round(float(row[7]))
            std_idx = round(float(row[8]), 3)
        except (ValueError, TypeError):
            continue
        jis = name_to_jis.get((pref, normalize_jp_name(muni)), "")
        if jis and 0.2 <= std_idx <= 4.0:
            out[jis] = {"nhiStdIndex": std_idx, "nhiStdAmount": std_amt}
    return out
