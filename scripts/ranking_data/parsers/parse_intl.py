"""Parsers for international baseline datasets (World Bank API v2, BIS WS_SPP, USGS Vs30)."""

from __future__ import annotations

import csv
import json
from pathlib import Path


def _latest_wb_by_country(json_path: Path) -> dict[str, tuple[int, float]]:
    """Return iso3 -> (year, value) for the latest non-null observation per country."""
    if not json_path.exists():
        return {}
    rows = json.loads(json_path.read_text(encoding="utf-8"))
    out: dict[str, tuple[int, float]] = {}
    for r in rows:
        iso3 = (r.get("countryiso3code") or "").strip()
        val = r.get("value")
        date_str = str(r.get("date") or "")
        if len(iso3) != 3 or val is None or not date_str.isdigit():
            continue
        yr = int(date_str)
        fval = float(val)
        prev = out.get(iso3)
        if prev is None or yr > prev[0]:
            out[iso3] = (yr, fval)
    return out


# ISO2 -> ISO3 for countries in municipalities.json.gz (used for BIS REF_AREA)
_ISO2_TO_ISO3 = {
    "JP": "JPN", "AR": "ARG", "AU": "AUS", "AT": "AUT", "BD": "BGD", "BE": "BEL",
    "BR": "BRA", "KH": "KHM", "CA": "CAN", "CL": "CHL", "CN": "CHN", "CO": "COL",
    "CZ": "CZE", "DK": "DNK", "EG": "EGY", "ET": "ETH", "FJ": "FJI", "FI": "FIN",
    "FR": "FRA", "DE": "DEU", "GH": "GHA", "GR": "GRC", "HK": "HKG", "HU": "HUN",
    "IS": "ISL", "IN": "IND", "ID": "IDN", "IE": "IRL", "IL": "ISR", "IT": "ITA",
    "KZ": "KAZ", "KE": "KEN", "MY": "MYS", "MX": "MEX", "MN": "MNG", "MA": "MAR",
    "MM": "MMR", "NP": "NPL", "NL": "NLD", "NZ": "NZL", "NG": "NGA", "NO": "NOR",
    "PK": "PAK", "PE": "PER", "PH": "PHL", "PL": "POL", "PT": "PRT", "QA": "QAT",
    "SA": "SAU", "SG": "SGP", "ZA": "ZAF", "KR": "KOR", "ES": "ESP", "LK": "LKA",
    "SE": "SWE", "CH": "CHE", "TW": "TWN", "TH": "THA", "TR": "TUR", "AE": "ARE",
    "GB": "GBR", "US": "USA", "UZ": "UZB", "VN": "VNM",
}


def parse_bis_property(csv_path: Path) -> dict[str, dict]:
    """Parse BIS WS_SPP real residential property price index (2010=100) and YoY%."""
    if not csv_path.exists():
        return {}
    series: dict[str, dict[str, float]] = {}
    with open(csv_path, encoding="utf-8", errors="replace") as f:
        r = csv.DictReader(f)
        for row in r:
            iso2 = (row.get("REF_AREA") or "").strip()
            iso3 = _ISO2_TO_ISO3.get(iso2)
            period = (row.get("TIME_PERIOD") or "").strip()
            val_s = (row.get("OBS_VALUE") or "").strip()
            if not iso3 or not period or not val_s:
                continue
            try:
                series.setdefault(iso3, {})[period] = float(val_s)
            except ValueError:
                continue

    out: dict[str, dict] = {}
    for iso3, pmap in series.items():
        periods = sorted(pmap.keys())
        if not periods:
            continue
        latest_p = periods[-1]
        latest_v = pmap[latest_p]
        entry: dict = {"bisPropertyIndex": round(latest_v, 1), "bisPeriod": latest_p}
        # Compute YoY% (4 quarters earlier)
        yr_str, q_str = latest_p.split("-Q")
        prev_p = f"{int(yr_str)-1}-Q{q_str}"
        if prev_p in pmap and pmap[prev_p] > 0:
            entry["bisPropertyYoYPct"] = round(((latest_v / pmap[prev_p]) - 1.0) * 100.0, 2)
        out[iso3] = entry
    return out


def parse_international_stats(cache_dir: Path) -> tuple[dict[str, dict], dict[str, float]]:
    """Build (country_iso3 -> stats, muni_id -> vs30)."""
    wb_dir = cache_dir / "worldbank"
    homicide = _latest_wb_by_country(wb_dir / "crime_homicide_VC.IHR.PSRC.P5.json")
    traffic = _latest_wb_by_country(wb_dir / "accident_traffic_SH.STA.TRAF.P5.json")
    ppp = _latest_wb_by_country(wb_dir / "ppp_factor_PA.NUS.PPP.json")
    fx = _latest_wb_by_country(wb_dir / "fx_rate_PA.NUS.FCRF.json")
    infl = _latest_wb_by_country(wb_dir / "price_cpi_infl_FP.CPI.TOTL.ZG.json")
    gov_spend = _latest_wb_by_country(wb_dir / "gov_cons_NE.CON.GOVT.ZS.json")
    tax = _latest_wb_by_country(wb_dir / "tax_gdp_pct_GC.TAX.TOTL.GD.ZS.json")
    oop = _latest_wb_by_country(wb_dir / "health_oop_pct_SH.XPD.OOPC.CH.ZS.json")
    pub_h = _latest_wb_by_country(wb_dir / "health_pub_gdp_SH.XPD.GHED.GD.ZS.json")
    bis = parse_bis_property(cache_dir / "bis_ws_spp.csv")

    all_iso3 = set(_ISO2_TO_ISO3.values())
    countries: dict[str, dict] = {}
    for iso3 in sorted(all_iso3):
        entry: dict = {}
        if iso3 in homicide:
            entry["homicidePer100k"] = round(homicide[iso3][1], 2)
        if iso3 in traffic:
            entry["trafficDeathPer100k"] = round(traffic[iso3][1], 1)
        if iso3 in ppp and iso3 in fx and fx[iso3][1] > 0:
            entry["priceLevelRatioUS"] = round(ppp[iso3][1] / fx[iso3][1], 3)
        if iso3 in infl:
            entry["cpiInflationPct"] = round(infl[iso3][1], 2)
        if iso3 in gov_spend:
            entry["govSpendPctGdp"] = round(gov_spend[iso3][1], 1)
        if iso3 in tax:
            entry["taxRevenuePctGdp"] = round(tax[iso3][1], 1)
        if iso3 in oop:
            entry["healthOutOfPocketPct"] = round(oop[iso3][1], 1)
        if iso3 in pub_h:
            entry["healthPublicPctGdp"] = round(pub_h[iso3][1], 1)
        if iso3 in bis:
            entry.update(bis[iso3])
        if entry:
            countries[iso3] = entry

    vs30_path = cache_dir / "usgs_vs30.json"
    vs30 = json.loads(vs30_path.read_text(encoding="utf-8")) if vs30_path.exists() else {}
    return countries, vs30
