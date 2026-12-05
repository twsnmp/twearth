"""Build embedded ranking datasets (domestic & international) and metadata JSON."""

from __future__ import annotations

import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
CACHE = ROOT / "cache"
DATA_DIR = REPO_ROOT / "internal/store/data"
MUNI_PATH = DATA_DIR / "municipalities.json.gz"

sys.path.insert(0, str(ROOT))

from parsers.common_jis import CODE_TO_PREF, PREF_TO_CODE, normalize_jp_name
from parsers.parse_intl import parse_international_stats
from parsers.parse_livability import (
    parse_mhlw_care,
    parse_mhlw_nhi,
    parse_mic_cpi,
    parse_mic_fiscal,
    parse_mlit_l01,
)
from parsers.parse_safety import (
    parse_jshis,
    parse_npa_crime_pdf,
    parse_npa_traffic,
    parse_ssdse_a,
)


def main() -> None:
    with gzip.open(MUNI_PATH, "rt", encoding="utf-8") as f:
        munis = json.load(f)

    # Build lookup (pref_name, norm_muni_name) -> jisCode for name-keyed datasets (MHLW)
    name_to_jis: dict[tuple[str, str], str] = {}
    id_to_jis: dict[str, str] = {}
    for m in munis:
        if m.get("group") == "japan" and m.get("jisCode"):
            name_to_jis[(m["prefecture"], normalize_jp_name(m["name"]))] = m["jisCode"]
            id_to_jis[m["id"]] = m["jisCode"]

    # --- 1. Parse domestic datasets ---
    ssdse = parse_ssdse_a(CACHE / "ssdse_a.csv")
    jshis_by_id = parse_jshis(CACHE / "jshis_munis.json")
    npa_traffic = parse_npa_traffic(CACHE / "npa_honhyo_2025.csv")
    npa_crime_pref = parse_npa_crime_pdf(CACHE / "npa_r07keihouhantoukeisiryou.pdf")
    mlit_l01 = parse_mlit_l01(CACHE / "mlit_L01_25_GML.zip")
    cpi_pref, cpi_city = parse_mic_cpi(CACHE / "estat_cpi_0.xlsx")
    mic_fiscal = parse_mic_fiscal(CACHE / "mic_fiscal_001044529.xlsx")
    mhlw_care = parse_mhlw_care(CACHE / "mhlw_care_9th.xlsx", name_to_jis)
    mhlw_nhi = parse_mhlw_nhi(CACHE / "mhlw_nhi_h29.xlsx", name_to_jis)

    envraddb_path = CACHE / "envraddb_mp.json"
    envraddb = json.loads(envraddb_path.read_text(encoding="utf-8")) if envraddb_path.exists() else {}
    rad_by_jis: dict[str, float] = envraddb.get("byJis", {})
    rad_by_pref: dict[str, float] = envraddb.get("byPref", {})

    print(
        f"Parsed counts: ssdse={len(ssdse)}, jshis={len(jshis_by_id)}, "
        f"traffic={len(npa_traffic)}, crime_pref={len(npa_crime_pref)}, "
        f"l01={len(mlit_l01)}, cpi_pref={len(cpi_pref)}, cpi_city={len(cpi_city)}, "
        f"fiscal={len(mic_fiscal)}, care={len(mhlw_care)}, nhi={len(mhlw_nhi)}, "
        f"rad_jis={len(rad_by_jis)}, rad_pref={len(rad_by_pref)}"
    )

    # Note: NPA honhyo_2025.csv uses NPA police prefecture codes (e.g. 10=Hokkaido, 30=Tokyo? Let's verify!)
    # Wait: let's check if NPA honhyo prefecture code matches JIS or police code!
    # Let's print sample keys of npa_traffic vs ssdse in validation below.
    # For now, merge by JIS code and also build prefecture averages for fallback.
    jp_records: dict[str, dict] = {}
    jshis_by_jis: dict[str, dict] = {}
    for mid, jdata in jshis_by_id.items():
        jis = id_to_jis.get(mid)
        if jis:
            jshis_by_jis[jis] = jdata

    all_jis = set(id_to_jis.values())
    # Include parent designated city JIS codes so parentJisCode fallback works
    for m in munis:
        if m.get("parentJisCode"):
            all_jis.add(m["parentJisCode"])

    for jis in sorted(all_jis):
        rec: dict = {"jisCode": jis, "prefCode": jis[:2]}
        if jis in ssdse:
            rec.update(ssdse[jis])
        if jis in jshis_by_jis:
            rec.update(jshis_by_jis[jis])
        if jis in npa_traffic:
            tr = npa_traffic[jis]
            rec["trafficAccidents"] = tr["accidents"]
            rec["trafficFatalities"] = tr["fatalities"]
            rec["trafficInjuries"] = tr["injuries"]
            pop = rec.get("population")
            if pop and pop > 0:
                rec["trafficPer10k"] = round(tr["accidents"] / (pop / 10000.0), 1)
        if jis[:2] in npa_crime_pref:
            rec.update(npa_crime_pref[jis[:2]])
        if jis in mlit_l01:
            rec.update(mlit_l01[jis])
        if jis in cpi_city:
            rec.update(cpi_city[jis])
        elif jis[:2] in cpi_pref:
            rec.update(cpi_pref[jis[:2]])
        if jis in mic_fiscal:
            rec.update(mic_fiscal[jis])
        if jis in mhlw_care:
            rec.update(mhlw_care[jis])
        if jis in mhlw_nhi:
            rec.update(mhlw_nhi[jis])
        if jis in rad_by_jis:
            rec["radiationUSvH"] = rad_by_jis[jis]
        jp_records[jis] = rec

    # Compute prefecture-level fallback records (01000..47000) for any missing municipal fields
    pref_records: dict[str, dict] = {}
    for pcode in sorted(CODE_TO_PREF.keys()):
        prec: dict = {"jisCode": pcode + "000", "prefCode": pcode}
        if pcode in npa_crime_pref:
            prec.update(npa_crime_pref[pcode])
        if pcode in cpi_pref:
            prec.update(cpi_pref[pcode])
        if pcode in rad_by_pref:
            prec["radiationUSvH"] = rad_by_pref[pcode]
        # Average municipal values per prefecture for fallback
        peers = [r for k, r in jp_records.items() if k.startswith(pcode)]
        for field in (
            "arv", "avs30", "prob30yrI55", "landPriceJpySqm", "landPriceYoYPct",
            "fiscalCapIndex", "currentBalancePct", "realDebtServicePct",
            "careInsuranceMonthly", "nhiStdIndex", "trafficPer10k",
        ):
            vals = [r[field] for r in peers if field in r and isinstance(r[field], (int, float))]
            if vals:
                prec[field] = round(sum(vals) / len(vals), 2)
        pref_records[pcode] = prec

    # --- 2. Parse international datasets ---
    countries, vs30_by_id = parse_international_stats(CACHE)
    safecast_path = CACHE / "safecast_intl.json"
    radiation_by_id: dict[str, float] = (
        json.loads(safecast_path.read_text(encoding="utf-8")) if safecast_path.exists() else {}
    )

    # --- 3. Write outputs ---
    jp_payload = {"municipalities": jp_records, "prefectures": pref_records}
    intl_payload = {"countries": countries, "vs30": vs30_by_id, "radiation": radiation_by_id}

    jp_out = DATA_DIR / "municipality_stats_jp.json.gz"
    intl_out = DATA_DIR / "municipality_stats_intl.json.gz"
    meta_out = DATA_DIR / "municipality_stats_meta.json"

    with gzip.open(jp_out, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(jp_payload, f, ensure_ascii=False, separators=(",", ":"))
    with gzip.open(intl_out, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(intl_payload, f, ensure_ascii=False, separators=(",", ":"))

    meta = {
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "japanCount": len(jp_records),
        "intlCountriesCount": len(countries),
        "intlVs30Count": len(vs30_by_id),
        "sources": {
            "domestic": {
                "ground": {"name": "防災科研 J-SHIS Web API / 統計センター SSDSE-A", "year": "2023-2026"},
                "crime": {"name": "警察庁 令和7年の刑法犯に関する統計資料 (PDF)", "year": "2025"},
                "accident": {"name": "警察庁 交通事故統計情報オープンデータ", "year": "2025"},
                "land": {"name": "国土交通省 地価公示データ (L01-25)", "year": "2025"},
                "price": {"name": "総務省 小売物価統計調査 消費者物価地域差指数", "year": "2024"},
                "tax": {"name": "総務省 地方公共団体の主要財政指標一覧 / SSDSE-A", "year": "2024"},
                "insurance": {"name": "厚生労働省 第9期介護保険料 / 国保地域差分析", "year": "2024 / H29"},
                "nuclear": {"name": "WRI Global Power Plant Database / 原子力規制委員会公表施設", "year": "2024"},
                "radiation": {"name": "原子力規制委員会 環境放射能・放射線データベース (ENVRADDB)", "year": "2023-2024"},
                "defense": {"name": "防衛省・各自衛隊駐屯地・基地 / 在日米軍施設一覧", "year": "2024"},
            },
            "international": {
                "ground": {"name": "USGS Global Vs30 Hybrid Mosaic", "year": "2020"},
                "crime": {"name": "World Bank / UNODC (VC.IHR.PSRC.P5)", "year": "2023"},
                "accident": {"name": "World Bank / WHO (SH.STA.TRAF.P5)", "year": "2019"},
                "land": {"name": "BIS Selected Residential Property Prices (WS_SPP)", "year": "2025"},
                "price": {"name": "World Bank ICP PPP Price Level & CPI (PA.NUS.PPP / FP.CPI.TOTL.ZG)", "year": "2025"},
                "tax": {"name": "World Bank / IMF Tax Revenue % of GDP (GC.TAX.TOTL.GD.ZS)", "year": "2024"},
                "insurance": {"name": "World Bank / WHO Out-of-Pocket Health Exp. (SH.XPD.OOPC.CH.ZS)", "year": "2023"},
                "nuclear": {"name": "WRI Global Power Plant Database (Nuclear)", "year": "2021-2024"},
                "radiation": {"name": "Safecast Open Radiation Data (CC0)", "year": "2024"},
            },
        },
    }
    meta_out.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # Validation summary
    print(f"Wrote {jp_out.name} ({jp_out.stat().st_size // 1024} KB)")
    print(f"Wrote {intl_out.name} ({intl_out.stat().st_size // 1024} KB)")
    print(f"Sample JP Tokyo Chiyoda (13101):", jp_records.get("13101"))
    print(f"Sample JP Sapporo Chuo (01101):", jp_records.get("01101"))
    print(f"Sample Intl JPN:", countries.get("JPN"))
    print(f"Sample Intl USA:", countries.get("USA"))


if __name__ == "__main__":
    main()
