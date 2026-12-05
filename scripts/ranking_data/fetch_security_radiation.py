"""Fetch and build nuclear facility, ambient radiation, and Japan defense facility datasets.

Outputs:
  - internal/store/data/nuclear_facilities.json.gz
  - internal/store/data/jp_defense_facilities.json.gz
  - scripts/ranking_data/cache/envraddb_mp.json
  - scripts/ranking_data/cache/safecast_intl.json
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import re
import statistics
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
CACHE = ROOT / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
DATA_DIR = REPO_ROOT / "internal/store/data"
MUNI_PATH = DATA_DIR / "municipalities.json.gz"

WRI_URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"


def curl_get(url: str, timeout: int = 30) -> bytes:
    proc = subprocess.run(
        [
            "curl",
            "-sSL",
            "-m",
            str(timeout),
            "-A",
            "twearth-ranking-data-builder/1.0",
            url,
        ],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"curl failed ({proc.returncode}) for {url}: {proc.stderr.decode('utf-8', 'ignore')}")
    return proc.stdout


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


# ---------------------------------------------------------------------------
# 1. Nuclear Facilities (Global WRI + Japan Decommissioning / Fuel Cycle)
# ---------------------------------------------------------------------------

JP_NUCLEAR_NAME_MAP = {
    "Fukushima Daina": ("福島第二原子力発電所", "Fukushima Daini Nuclear Power Plant", "decommissioning"),
    "Genkai": ("玄海原子力発電所", "Genkai Nuclear Power Plant", "active_or_suspended"),
    "Hamaoka": ("浜岡原子力発電所", "Hamaoka Nuclear Power Plant", "active_or_suspended"),
    "Higashi-Dori": ("東通原子力発電所", "Higashidori Nuclear Power Plant", "active_or_suspended"),
    "Ikata": ("伊方原子力発電所", "Ikata Nuclear Power Plant", "active_or_suspended"),
    "Kashiwazaki Kariwa": ("柏崎刈羽原子力発電所", "Kashiwazaki-Kariwa Nuclear Power Plant", "active_or_suspended"),
    "Mihama": ("美浜原子力発電所", "Mihama Nuclear Power Plant", "active_or_suspended"),
    "Ohi": ("大飯原子力発電所", "Ohi Nuclear Power Plant", "active_or_suspended"),
    "Onagawa": ("女川原子力発電所", "Onagawa Nuclear Power Plant", "active_or_suspended"),
    "Sendai": ("川内原子力発電所", "Sendai Nuclear Power Plant", "active_or_suspended"),
    "Shika": ("志賀原子力発電所", "Shika Nuclear Power Plant", "active_or_suspended"),
    "Shimane": ("島根原子力発電所", "Shimane Nuclear Power Plant", "active_or_suspended"),
    "Takahama": ("高浜原子力発電所", "Takahama Nuclear Power Plant", "active_or_suspended"),
    "Tokai Daini": ("東海第二発電所", "Tokai Daini Nuclear Power Plant", "active_or_suspended"),
    "Tomari": ("泊原子力発電所", "Tomari Nuclear Power Plant", "active_or_suspended"),
    "Tsuruga": ("敦賀原子力発電所", "Tsuruga Nuclear Power Plant", "active_or_suspended"),
}

JP_NUCLEAR_SUPPLEMENTS = [
    {
        "id": "jp-nuc-fukushima-daiichi",
        "name": "福島第一原子力発電所",
        "nameEn": "Fukushima Daiichi Nuclear Power Plant",
        "country": "JPN",
        "latitude": 37.4211,
        "longitude": 141.0328,
        "capacityMw": 4696.0,
        "category": "power_plant",
        "status": "decommissioning",
    },
    {
        "id": "jp-nuc-oma",
        "name": "大間原子力発電所",
        "nameEn": "Oma Nuclear Power Plant",
        "country": "JPN",
        "latitude": 41.5094,
        "longitude": 140.9103,
        "capacityMw": 1383.0,
        "category": "power_plant",
        "status": "under_construction",
    },
    {
        "id": "jp-nuc-monju",
        "name": "高速増殖原型炉もんじゅ",
        "nameEn": "Monju Fast Breeder Reactor",
        "country": "JPN",
        "latitude": 35.7406,
        "longitude": 135.9878,
        "capacityMw": 280.0,
        "category": "research_prototype",
        "status": "decommissioning",
    },
    {
        "id": "jp-nuc-fugen",
        "name": "新型転換炉ふげん",
        "nameEn": "Fugen Advanced Thermal Reactor",
        "country": "JPN",
        "latitude": 35.7544,
        "longitude": 136.0178,
        "capacityMw": 165.0,
        "category": "research_prototype",
        "status": "decommissioning",
    },
    {
        "id": "jp-nuc-rokkasho",
        "name": "六ヶ所再処理工場・ウラン濃縮工場",
        "nameEn": "Rokkasho Reprocessing & Enrichment Plant",
        "country": "JPN",
        "latitude": 40.9589,
        "longitude": 141.3286,
        "capacityMw": 0.0,
        "category": "fuel_cycle",
        "status": "active_or_suspended",
    },
    {
        "id": "jp-nuc-tokai-reproc",
        "name": "東海再処理施設・JAEA東海",
        "nameEn": "Tokai Reprocessing Plant (JAEA)",
        "country": "JPN",
        "latitude": 36.4408,
        "longitude": 140.6131,
        "capacityMw": 0.0,
        "category": "fuel_cycle",
        "status": "decommissioning",
    },
    {
        "id": "jp-nuc-ningyo-toge",
        "name": "人形峠環境技術センター",
        "nameEn": "Ningyo-toge Environmental Engineering Center",
        "country": "JPN",
        "latitude": 35.3119,
        "longitude": 133.9278,
        "capacityMw": 0.0,
        "category": "fuel_cycle",
        "status": "decommissioning",
    },
]


def build_nuclear_facilities() -> list[dict]:
    wri_path = CACHE / "wri_power_plants.csv"
    if not wri_path.exists() or wri_path.stat().st_size < 1_000_000:
        print("Downloading WRI Global Power Plant Database...")
        wri_path.write_bytes(curl_get(WRI_URL, timeout=90))

    facilities: list[dict] = []
    with open(wri_path, encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            if (row.get("primary_fuel") or "").strip() != "Nuclear":
                continue
            try:
                lat = float(row["latitude"])
                lon = float(row["longitude"])
            except (KeyError, ValueError):
                continue
            cap = 0.0
            try:
                cap = float(row.get("capacity_mw") or 0)
            except ValueError:
                pass
            country = (row.get("country") or "").strip()
            raw_name = (row.get("name") or "").strip()
            gppd_id = (row.get("gppd_idnr") or "").strip()

            name_ja = raw_name
            name_en = raw_name
            status = "active_or_suspended"
            if country == "JPN" and raw_name in JP_NUCLEAR_NAME_MAP:
                name_ja, name_en, status = JP_NUCLEAR_NAME_MAP[raw_name]

            facilities.append(
                {
                    "id": gppd_id or f"wri-{len(facilities)}",
                    "name": name_ja,
                    "nameEn": name_en,
                    "country": country,
                    "latitude": round(lat, 5),
                    "longitude": round(lon, 5),
                    "capacityMw": round(cap, 1),
                    "category": "power_plant",
                    "status": status,
                }
            )

    for sup in JP_NUCLEAR_SUPPLEMENTS:
        # Avoid duplicates within 2 km of existing facility with same name
        dup = any(
            haversine_km(sup["latitude"], sup["longitude"], ex["latitude"], ex["longitude"]) < 1.5
            and sup["nameEn"].split()[0].lower() in ex["nameEn"].lower()
            for ex in facilities
        )
        if not dup:
            facilities.append(sup)

    out_path = DATA_DIR / "nuclear_facilities.json.gz"
    with gzip.open(out_path, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(facilities, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {out_path.name}: {len(facilities)} nuclear facilities (JPN: {sum(1 for x in facilities if x['country'] == 'JPN')})")
    return facilities


# ---------------------------------------------------------------------------
# 2. Domestic Ambient Radiation (NRA ENVRADDB Monitoring Posts)
# ---------------------------------------------------------------------------


def fetch_envraddb_japan(force: bool = False) -> dict:
    cache_path = CACHE / "envraddb_mp.json"
    if cache_path.exists() and not force:
        return json.loads(cache_path.read_text(encoding="utf-8"))

    by_jis: dict[str, list[float]] = {}
    by_pref: dict[str, list[float]] = {}

    for p in range(1, 48):
        pcode = f"{p:02d}"
        url = (
            "https://www.envraddb.go.jp/erdb-pub/api/ext/db/en/csv"
            f"?yearMonthFrom=2023-07&yearMonthTo=2024-12&prefcds={pcode}&sampletypecds=22"
        )
        try:
            raw = curl_get(url, timeout=30)
            text = raw.decode("utf-8", errors="replace")
            lines = text.splitlines()
            hdr_idx = None
            for i, line in enumerate(lines[:15]):
                if line.startswith("Report name,"):
                    hdr_idx = i
                    break
            if hdr_idx is None:
                print(f"  ENVRADDB pref {pcode}: no data header")
                continue
            reader = csv.DictReader(lines[hdr_idx:])
            cnt = 0
            for row in reader:
                unit = (row.get("Unit of measurement value") or "").strip()
                val_s = (row.get("Average measurement value") or "").strip()
                if not val_s:
                    continue
                try:
                    val = float(val_s)
                except ValueError:
                    continue
                if unit == "nGy/h":
                    usv = val * 0.001
                elif unit == "uSv/h" or unit == "μSv/h":
                    usv = val
                elif unit == "nSv/h":
                    usv = val * 0.001
                else:
                    continue
                # ENVRADDB monitoring posts excluding cosmic rays (~0.030 uSv/h)
                cosmic = (row.get("Cosmic rays included/excluded") or "").strip()
                if cosmic == "Not Include":
                    usv += 0.030
                if not (0.01 <= usv <= 50.0):
                    continue
                loc_code = (row.get("Sampling location code") or "").strip()
                if len(loc_code) >= 5 and loc_code[:5].isdigit():
                    by_jis.setdefault(loc_code[:5], []).append(usv)
                by_pref.setdefault(pcode, []).append(usv)
                cnt += 1
            print(f"  ENVRADDB pref {pcode}: {cnt} readings")
        except Exception as exc:
            print(f"  WARN ENVRADDB pref {pcode}: {exc}", file=sys.stderr)
        time.sleep(0.15)

    out = {
        "byJis": {k: round(statistics.median(v), 4) for k, v in by_jis.items() if v},
        "byPref": {k: round(statistics.median(v), 4) for k, v in by_pref.items() if v},
    }
    cache_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Cached ENVRADDB: {len(out['byJis'])} municipalities, {len(out['byPref'])} prefectures")
    return out


# ---------------------------------------------------------------------------
# 3. International Ambient Radiation (Safecast API)
# ---------------------------------------------------------------------------


def fetch_safecast_intl(force: bool = False) -> dict[str, float]:
    cache_path = CACHE / "safecast_intl.json"
    existing: dict[str, float] = {}
    if cache_path.exists() and not force:
        existing = json.loads(cache_path.read_text(encoding="utf-8"))

    with gzip.open(MUNI_PATH, "rt", encoding="utf-8") as f:
        munis = json.load(f)

    targets = [m for m in munis if m.get("group") == "global"]
    updated = 0
    for m in targets:
        mid = m["id"]
        if mid in existing:
            continue
        lat, lon = m["latitude"], m["longitude"]
        url = f"https://api.safecast.org/measurements.json?latitude={lat}&longitude={lon}&distance=50000&per_page=100"
        try:
            raw = curl_get(url, timeout=15)
            rows = json.loads(raw.decode("utf-8", errors="replace"))
            vals: list[float] = []
            if isinstance(rows, list):
                for r in rows:
                    u = (r.get("unit") or "").lower()
                    v = r.get("value")
                    if not isinstance(v, (int, float)):
                        continue
                    if u == "usv":
                        usv = float(v)
                    elif u == "cpm":
                        usv = float(v) / 334.0
                    else:
                        continue
                    if 0.015 <= usv <= 20.0:
                        vals.append(usv)
            if vals:
                existing[mid] = round(statistics.median(vals), 4)
                updated += 1
            else:
                # Retry wider radius 150 km if no points within 50 km
                url2 = f"https://api.safecast.org/measurements.json?latitude={lat}&longitude={lon}&distance=150000&per_page=100"
                raw2 = curl_get(url2, timeout=15)
                rows2 = json.loads(raw2.decode("utf-8", errors="replace"))
                if isinstance(rows2, list):
                    for r in rows2:
                        u = (r.get("unit") or "").lower()
                        v = r.get("value")
                        if not isinstance(v, (int, float)):
                            continue
                        usv = float(v) if u == "usv" else (float(v) / 334.0 if u == "cpm" else -1)
                        if 0.015 <= usv <= 20.0:
                            vals.append(usv)
                if vals:
                    existing[mid] = round(statistics.median(vals), 4)
                    updated += 1
        except Exception as exc:
            print(f"  WARN Safecast {mid}: {exc}", file=sys.stderr)
        time.sleep(0.15)

    cache_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Cached Safecast international cities: {len(existing)}/{len(targets)} (newly fetched: {updated})")
    return existing


# ---------------------------------------------------------------------------
# 4. Japan Defense Facilities (JSDF Garrisons/Bases + Major USFJ Facilities)
# ---------------------------------------------------------------------------

USFJ_MAJOR_FACILITIES = [
    ("米海軍横須賀基地", "Yokosuka Naval Base", "usfj", "神奈川県横須賀市泊町"),
    ("米海軍厚木航空施設", "Naval Air Facility Atsugi", "usfj", "神奈川県綾瀬市大上"),
    ("米陸軍キャンプ座間", "Camp Zama", "usfj", "神奈川県座間市座間"),
    ("米空軍横田基地", "Yokota Air Base", "usfj", "東京都福生市福生"),
    ("米空軍三沢基地", "Misawa Air Base", "usfj", "青森県三沢市平畑"),
    ("米海兵隊岩国航空基地", "MCAS Iwakuni", "usfj", "山口県岩国市三角町"),
    ("米海軍佐世保基地", "Fleet Activities Sasebo", "usfj", "長崎県佐世保市平瀬町"),
    ("米空軍嘉手納基地", "Kadena Air Base", "usfj", "沖縄県中頭郡嘉手納町"),
    ("米海兵隊普天間飛行場", "MCAS Futenma", "usfj", "沖縄県宜野湾市大山"),
    ("米海兵隊キャンプ瑞慶覧", "Camp Foster", "usfj", "沖縄県中頭郡北谷町"),
    ("米海兵隊キャンプ・ハンセン", "Camp Hansen", "usfj", "沖縄県国頭郡金武町"),
    ("米海兵隊キャンプ・シュワブ", "Camp Schwab", "usfj", "沖縄県名護市辺野古"),
    ("米海兵隊キャンプ・コートニー", "Camp Courtney", "usfj", "沖縄県うるま市天願"),
    ("米陸軍トリイステーション", "Torii Station", "usfj", "沖縄県中頭郡読谷村"),
    ("米海軍ホワイト・ビーチ地区", "White Beach Naval Facility", "usfj", "沖縄県うるま市勝連平敷屋"),
    ("米陸軍那覇軍港", "Naha Military Port", "usfj", "沖縄県那覇市垣花町"),
]


def fetch_wikipedia_wikitext(title: str) -> str:
    url = (
        "https://ja.wikipedia.org/w/api.php?action=query"
        f"&titles={urllib.parse.quote(title)}&prop=revisions&rvprop=content&format=json"
    )
    data = json.loads(curl_get(url, timeout=20).decode("utf-8", errors="replace"))
    pages = data.get("query", {}).get("pages", {})
    for p in pages.values():
        revs = p.get("revisions") or []
        if revs:
            return revs[0].get("*", "")
    return ""


MSDF_MAJOR_BASES = [
    ("海上自衛隊横須賀基地", "msdf", "横須賀基地 (海上自衛隊)"),
    ("海上自衛隊呉基地", "msdf", "呉基地"),
    ("海上自衛隊佐世保基地", "msdf", "佐世保基地"),
    ("海上自衛隊舞鶴基地", "msdf", "舞鶴基地"),
    ("海上自衛隊大湊基地", "msdf", "大湊基地"),
    ("海上自衛隊厚木航空基地", "msdf", "厚木海軍飛行場"),
    ("海上自衛隊下総航空基地", "msdf", "下総航空基地"),
    ("海上自衛隊館山航空基地", "msdf", "館山航空基地"),
    ("海上自衛隊八戸航空基地", "msdf", "八戸航空基地"),
    ("海上自衛隊鹿屋航空基地", "msdf", "鹿屋航空基地"),
    ("海上自衛隊岩国航空基地", "msdf", "岩国飛行場"),
    ("海上自衛隊那覇航空基地", "msdf", "那覇空港"),
    ("海上自衛隊徳島航空基地", "msdf", "徳島飛行場"),
    ("海上自衛隊小月航空基地", "msdf", "小月航空基地"),
    ("海上自衛隊大村航空基地", "msdf", "大村航空基地"),
    ("海上自衛隊阪神基地隊", "msdf", "阪神基地隊"),
]


def extract_jsdf_facilities_from_wikipedia() -> list[tuple[str, str, str]]:
    """Return list of (name_ja, branch, wiki_title)."""
    out: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    # 1. GSDF
    wt = fetch_wikipedia_wikitext("陸上自衛隊の駐屯地一覧")
    for m in re.finditer(r"\[\[([^\|\]]+(?:駐屯地|分屯地))(?:\|([^\]]+))?\]\]", wt):
        page_title = m.group(1).strip()
        raw = (m.group(2) or page_title).strip()
        if any(x in raw for x in ["一覧", "陸上自衛隊の", "廃止"]):
            continue
        name = raw if "駐屯地" in raw or "分屯地" in raw else raw + "駐屯地"
        if name not in seen:
            seen.add(name)
            out.append((name, "gsdf", page_title))

    # 2. MSDF (known major naval & air bases)
    for name, branch, wiki_title in MSDF_MAJOR_BASES:
        if name not in seen:
            seen.add(name)
            out.append((name, branch, wiki_title))

    # 3. ASDF
    wt_a = fetch_wikipedia_wikitext("航空自衛隊の基地一覧")
    for m in re.finditer(r"\[\[([^\|\]]+(?:基地|分屯基地))(?:\|([^\]]+))?\]\]", wt_a):
        page_title = m.group(1).strip()
        raw = (m.group(2) or page_title).strip()
        if any(x in raw for x in ["一覧", "航空自衛隊の", "廃止"]):
            continue
        if raw not in seen:
            seen.add(raw)
            out.append((raw, "asdf", page_title))

    return out


def _parse_wikitext_coords(wt: str) -> tuple[float, float] | None:
    """Extract (lat, lon) from {{ウィキ座標...}} or {{Coord|...}} in wikitext."""
    # {{ウィキ座標2段度分秒|44|23|9.3|N|142|26|27.0|E|...}} or {{ウィキ座標度分秒|...}}
    m = re.search(
        r"\{\{(?:ウィキ座標[^|]*|Coord)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*N\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*E",
        wt,
        re.IGNORECASE,
    )
    if m:
        lat = float(m.group(1)) + float(m.group(2)) / 60.0 + float(m.group(3)) / 3600.0
        lon = float(m.group(4)) + float(m.group(5)) / 60.0 + float(m.group(6)) / 3600.0
        if 20.0 <= lat <= 46.0 and 122.0 <= lon <= 154.0:
            return round(lat, 5), round(lon, 5)
    # Decimal {{Coord|35.69|139.73|...}} or {{Coord|35.69|N|139.73|E|...}}
    m2 = re.search(
        r"\{\{(?:ウィキ座標[^|]*|Coord)\s*\|\s*([0-9.]+)\s*\|\s*(?:N\s*\|\s*)?([0-9.]+)\s*(?:\|\s*E)?",
        wt,
        re.IGNORECASE,
    )
    if m2:
        lat, lon = float(m2.group(1)), float(m2.group(2))
        if 20.0 <= lat <= 46.0 and 122.0 <= lon <= 154.0:
            return round(lat, 5), round(lon, 5)
    return None


def _parse_wikitext_address(wt: str) -> str | None:
    """Extract clean Japanese address from Infobox 所在地=..."""
    m = re.search(r"\|\s*所在地\s*=\s*([^\n\r]+)", wt)
    if not m:
        return None
    addr = m.group(1)
    addr = re.sub(r"<[^>]+>", " ", addr)
    addr = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", addr)
    addr = re.sub(r"\{\{[^}]+\}\}", "", addr)
    addr = re.sub(r"〒\d{3}-?\d{4}", "", addr)
    addr = re.sub(r"\s+", "", addr).strip()
    if len(addr) >= 5:
        return addr
    return None


def fetch_wikipedia_coords_and_addrs_batch(
    titles: list[str],
) -> tuple[dict[str, tuple[float, float]], dict[str, str]]:
    """Fetch coordinates (API + wikitext templates) and Infobox addresses from Japanese Wikipedia."""
    coords_by_title: dict[str, tuple[float, float]] = {}
    addrs_by_title: dict[str, str] = {}
    for i in range(0, len(titles), 40):
        batch = titles[i : i + 40]
        joined = "|".join(batch)
        url = (
            "https://ja.wikipedia.org/w/api.php?action=query"
            f"&titles={urllib.parse.quote(joined)}&prop=coordinates|revisions&colimit=500&rvprop=content&redirects=1&format=json"
        )
        for attempt in range(3):
            try:
                raw = curl_get(url, timeout=30)
                if not raw:
                    raise ValueError("empty response")
                data = json.loads(raw.decode("utf-8", errors="replace"))
                q = data.get("query", {})
                redirects = {r["from"]: r["to"] for r in q.get("redirects", [])}
                title_coords: dict[str, tuple[float, float]] = {}
                title_addrs: dict[str, str] = {}
                for p in q.get("pages", {}).values():
                    t = p.get("title", "")
                    cs = p.get("coordinates") or []
                    if cs:
                        lat, lon = float(cs[0]["lat"]), float(cs[0]["lon"])
                        if 20.0 <= lat <= 46.0 and 122.0 <= lon <= 154.0:
                            title_coords[t] = (round(lat, 5), round(lon, 5))
                    revs = p.get("revisions") or []
                    if revs:
                        wt = revs[0].get("*", "")
                        if t not in title_coords:
                            parsed = _parse_wikitext_coords(wt)
                            if parsed:
                                title_coords[t] = parsed
                        addr = _parse_wikitext_address(wt)
                        if addr:
                            title_addrs[t] = addr
                for orig in batch:
                    resolved = redirects.get(orig, orig)
                    if resolved in title_coords:
                        coords_by_title[orig] = title_coords[resolved]
                    if resolved in title_addrs:
                        addrs_by_title[orig] = title_addrs[resolved]
                break
            except Exception as exc:
                if attempt == 2:
                    print(f"  WARN wiki batch: {exc}", file=sys.stderr)
                time.sleep(2.0 * (attempt + 1))
        time.sleep(1.2)
    return coords_by_title, addrs_by_title


def geocode_gsi(query: str, require_keyword: str | None = None) -> tuple[float, float] | None:
    url = "https://msearch.gsi.go.jp/address-search/AddressSearch?q=" + urllib.parse.quote(query)
    try:
        rows = json.loads(curl_get(url, timeout=10).decode("utf-8", errors="replace"))
        if isinstance(rows, list) and rows:
            for row in rows:
                title = row.get("properties", {}).get("title", "")
                if require_keyword and require_keyword not in title:
                    continue
                coords = row.get("geometry", {}).get("coordinates")
                if isinstance(coords, list) and len(coords) >= 2:
                    lon, lat = float(coords[0]), float(coords[1])
                    if 20.0 <= lat <= 46.0 and 122.0 <= lon <= 154.0:
                        return round(lat, 5), round(lon, 5)
    except Exception:
        pass
    return None


def build_jp_defense_facilities(force: bool = False) -> list[dict]:
    geo_cache_path = CACHE / "jp_defense_geocode.json"
    geo_cache: dict[str, list[float] | None] = {}
    if geo_cache_path.exists() and not force:
        geo_cache = json.loads(geo_cache_path.read_text(encoding="utf-8"))

    jsdf = extract_jsdf_facilities_from_wikipedia()
    print(f"Extracted {len(jsdf)} JSDF entries from Wikipedia")
    wiki_coords, wiki_addrs = fetch_wikipedia_coords_and_addrs_batch([t for _, _, t in jsdf])
    print(f"Resolved {len(wiki_coords)}/{len(jsdf)} JSDF coordinates via Wikipedia (+{len(wiki_addrs)} Infobox addresses)")

    candidates: list[tuple[str, str, str, str, tuple[float, float] | None]] = []
    for name_ja, branch, wiki_title in jsdf:
        fallback_q = wiki_addrs.get(wiki_title) or name_ja
        candidates.append((name_ja, name_ja, branch, fallback_q, wiki_coords.get(wiki_title)))
    for name_ja, name_en, branch, addr in USFJ_MAJOR_FACILITIES:
        candidates.append((name_ja, name_en, branch, addr, None))

    facilities: list[dict] = []
    seen_coords: list[tuple[float, float]] = []
    for idx, (name_ja, name_en, branch, q, wcoord) in enumerate(candidates):
        if wcoord is not None:
            geo_cache[name_ja] = [wcoord[0], wcoord[1]]
        elif force or name_ja not in geo_cache:
            # If we have an Infobox address, geocode it directly without requiring the garrison name in GSI title
            req_kw = None if q != name_ja else name_ja
            res = geocode_gsi(q, require_keyword=req_kw)
            if res is None and branch == "gsdf" and q == name_ja:
                res = geocode_gsi("陸上自衛隊 " + name_ja, require_keyword=name_ja)
            geo_cache[name_ja] = [res[0], res[1]] if res else None
            time.sleep(0.08)

        coords = geo_cache.get(name_ja)
        if not coords:
            continue
        lat, lon = coords[0], coords[1]
        # Deduplicate facilities at virtually identical coordinates (<0.3km)
        if any(haversine_km(lat, lon, clat, clon) < 0.3 for clat, clon in seen_coords):
            continue
        seen_coords.append((lat, lon))
        facilities.append(
            {
                "id": f"jp-def-{idx + 1:03d}",
                "name": name_ja,
                "nameEn": name_en,
                "branch": branch,
                "latitude": lat,
                "longitude": lon,
            }
        )

    geo_cache_path.write_text(json.dumps(geo_cache, ensure_ascii=False, indent=2), encoding="utf-8")

    out_path = DATA_DIR / "jp_defense_facilities.json.gz"
    with gzip.open(out_path, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(facilities, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {out_path.name}: {len(facilities)} defense facilities")
    return facilities


def main() -> None:
    force = "--force" in sys.argv
    print("=== 1. Building Nuclear Facilities ===")
    build_nuclear_facilities()
    print("=== 2. Fetching Domestic Radiation (ENVRADDB) ===")
    fetch_envraddb_japan(force=force)
    print("=== 3. Fetching International Radiation (Safecast) ===")
    fetch_safecast_intl(force=force)
    print("=== 4. Building Japan Defense Facilities ===")
    build_jp_defense_facilities(force=force)


if __name__ == "__main__":
    main()
