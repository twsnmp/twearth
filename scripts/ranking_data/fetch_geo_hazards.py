"""Fetch J-SHIS (Japan) and USGS Global Vs30 (Japan + Global) hazard metrics with caching."""

from __future__ import annotations

import concurrent.futures
import gzip
import json
import ssl
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
CACHE = ROOT / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
MUNI_PATH = REPO_ROOT / "internal/store/data/municipalities.json.gz"

HEADERS = {"User-Agent": "twearth-ranking-data-builder/1.0"}
SSL_CTX = ssl.create_default_context()


def get_json(url: str, timeout: int = 15) -> dict | None:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_one_jshis(m: dict) -> tuple[str, dict | None]:
    lat = m["latitude"]
    lon = m["longitude"]
    out: dict = {}
    try:
        u1 = f"https://www.j-shis.bosai.go.jp/map/api/sstrct/V4/meshinfo.geojson?position={lon},{lat}&epsg=4326"
        d1 = get_json(u1)
        feats = (d1 or {}).get("features") or []
        if feats:
            props = feats[0].get("properties") or {}
            if "ARV" in props:
                out["arv"] = float(props["ARV"])
            if "AVS" in props:
                out["avs30"] = float(props["AVS"])
            if "JNAME" in props:
                out["terrain"] = str(props["JNAME"])
    except Exception:
        pass

    try:
        u2 = f"https://www.j-shis.bosai.go.jp/map/api/pshm/Y2023/AVR/TTL_MTTL/meshinfo.geojson?position={lon},{lat}&epsg=4326"
        d2 = get_json(u2)
        feats2 = (d2 or {}).get("features") or []
        if feats2:
            props2 = feats2[0].get("properties") or {}
            for k in ("T30_I55_PS", "T30_I60_PS", "T30_I50_PS"):
                if k in props2 and props2[k] is not None:
                    out[k.lower()] = float(props2[k])
    except Exception:
        pass

    return m["id"], (out if out else None)


def fetch_one_usgs_vs30(m: dict) -> tuple[str, float | None]:
    lat = m["latitude"]
    lon = m["longitude"]
    delta = 0.05
    url = (
        "https://earthquake.usgs.gov/arcgis/rest/services/eq/vs30_mosaic/MapServer/identify"
        f"?geometry={lon},{lat}&geometryType=esriGeometryPoint&sr=4326"
        f"&layers=all&tolerance=1&mapExtent={lon-delta},{lat-delta},{lon+delta},{lat+delta}"
        "&imageDisplay=400,400,96&returnGeometry=false&f=json"
    )
    try:
        data = get_json(url, timeout=15)
        results = (data or {}).get("results") or []
        for res in results:
            attrs = res.get("attributes") or {}
            for key in ("Pixel Value", "Classify.Pixel Value", "Value", "GRAY_INDEX"):
                val = attrs.get(key)
                if val is not None and str(val) not in ("NoData", ""):
                    v = float(val)
                    if 50.0 <= v <= 2000.0 and v not in (600.0, 601.0, 602.0, 603.0):
                        return m["id"], round(v, 1)
    except Exception:
        pass
    return m["id"], None


def main() -> None:
    with gzip.open(MUNI_PATH, "rt", encoding="utf-8") as f:
        munis = json.load(f)

    # 1. J-SHIS for Japan municipalities
    jshis_path = CACHE / "jshis_munis.json"
    jshis_cache: dict[str, dict] = {}
    if jshis_path.exists():
        jshis_cache = json.loads(jshis_path.read_text(encoding="utf-8"))

    jp_todo = [m for m in munis if m.get("group") == "japan" and m["id"] not in jshis_cache]
    print(f"J-SHIS: cached={len(jshis_cache)}, todo={len(jp_todo)}")
    if jp_todo:
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            for mid, res in ex.map(fetch_one_jshis, jp_todo):
                if res:
                    jshis_cache[mid] = res
                done += 1
                if done % 200 == 0:
                    print(f"  J-SHIS progress: {done}/{len(jp_todo)}")
                    jshis_path.write_text(json.dumps(jshis_cache, ensure_ascii=False), encoding="utf-8")
        jshis_path.write_text(json.dumps(jshis_cache, ensure_ascii=False), encoding="utf-8")
        print(f"J-SHIS complete: total cached={len(jshis_cache)}")

    # 2. USGS Vs30 for all municipalities (global + Japan)
    usgs_path = CACHE / "usgs_vs30.json"
    usgs_cache: dict[str, float] = {}
    if usgs_path.exists():
        usgs_cache = json.loads(usgs_path.read_text(encoding="utf-8"))

    usgs_todo = [m for m in munis if m["id"] not in usgs_cache]
    print(f"USGS Vs30: cached={len(usgs_cache)}, todo={len(usgs_todo)}")
    if usgs_todo:
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for mid, val in ex.map(fetch_one_usgs_vs30, usgs_todo):
                if val is not None:
                    usgs_cache[mid] = val
                done += 1
                if done % 200 == 0:
                    print(f"  USGS Vs30 progress: {done}/{len(usgs_todo)}")
                    usgs_path.write_text(json.dumps(usgs_cache, ensure_ascii=False), encoding="utf-8")
        usgs_path.write_text(json.dumps(usgs_cache, ensure_ascii=False), encoding="utf-8")
        print(f"USGS Vs30 complete: total cached={len(usgs_cache)}")


if __name__ == "__main__":
    main()
