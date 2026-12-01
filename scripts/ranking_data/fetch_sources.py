"""Download official registration-free open datasets into scripts/ranking_data/cache/."""

from __future__ import annotations

import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
CACHE.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "twearth-ranking-data-builder/1.0 (https://github.com/twsnmp/twearth)",
    "Accept": "*/*",
}

SSL_CTX = ssl.create_default_context()


def fetch_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return resp.read()


def download_file(url: str, dest: Path, force: bool = False, timeout: int = 45) -> Path:
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return dest
    print(f"Downloading {url} -> {dest.name}")
    data = fetch_bytes(url, timeout=timeout)
    dest.write_bytes(data)
    return dest


def resolve_link(index_url: str, pattern: str) -> str | None:
    html = fetch_bytes(index_url).decode("utf-8", errors="ignore")
    m = re.search(rf'href=["\']([^"\']*{pattern}[^"\']*)["\']', html, re.IGNORECASE)
    if not m:
        return None
    return urllib.parse.urljoin(index_url, m.group(1))


def fetch_world_bank(sources: dict, force: bool = False) -> None:
    wb_dir = CACHE / "worldbank"
    wb_dir.mkdir(exist_ok=True)
    cfg = sources["international"]["world_bank"]
    base = cfg["base_url"]
    for key, ind in cfg["indicators"].items():
        dest = wb_dir / f"{key}_{ind}.json"
        if dest.exists() and dest.stat().st_size > 0 and not force:
            continue
        all_rows = []
        page = 1
        while True:
            url = base.format(indicator=ind) + f"&page={page}"
            raw = fetch_bytes(url, timeout=30)
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, list) or len(parsed) < 2 or not parsed[1]:
                break
            meta, rows = parsed[0], parsed[1]
            all_rows.extend(rows)
            if page >= int(meta.get("pages", 1)):
                break
            page += 1
            time.sleep(0.15)
        dest.write_text(json.dumps(all_rows, ensure_ascii=False), encoding="utf-8")
        print(f"World Bank {key} ({ind}): {len(all_rows)} rows")


def fetch_bis_property(sources: dict, force: bool = False) -> None:
    url = sources["international"]["bis_property"]["api_url"]
    dest = CACHE / "bis_ws_spp.csv"
    try:
        download_file(url, dest, force=force, timeout=45)
    except Exception as exc:
        print(f"WARN: BIS property fetch failed: {exc}", file=sys.stderr)


def fetch_domestic_catalogs(sources: dict, force: bool = False) -> None:
    dom = sources["domestic"]

    # 1. JIS municipality code list from MIC (soumu.go.jp)
    try:
        jis_xlsx = resolve_link(dom["jis_codes"]["index_url"], r"000\d+\.xlsx")
        if jis_xlsx:
            download_file(jis_xlsx, CACHE / "soumu_jis_codes.xlsx", force=force)
        else:
            print("WARN: Could not find soumu JIS code xlsx link", file=sys.stderr)
    except Exception as exc:
        print(f"WARN: soumu JIS code fetch failed: {exc}", file=sys.stderr)

    # 2. SSDSE-A latest CSV
    try:
        ssdse_url = resolve_link(dom["ssdse_a"]["index_url"], r"SSDSE-A-\d{4}\.csv")
        if ssdse_url:
            download_file(ssdse_url, CACHE / "ssdse_a.csv", force=force)
        else:
            print("WARN: Could not find SSDSE-A CSV link", file=sys.stderr)
    except Exception as exc:
        print(f"WARN: SSDSE-A fetch failed: {exc}", file=sys.stderr)

    # 3. MHLW 9th Care Insurance XLSX
    try:
        download_file(dom["mhlw_care_insurance"]["xlsx_url"], CACHE / "mhlw_care_9th.xlsx", force=force)
    except Exception as exc:
        print(f"WARN: MHLW care insurance fetch failed: {exc}", file=sys.stderr)

    # 4. MIC Fiscal index (主要財政指標一覧)
    try:
        fiscal_html = fetch_bytes(dom["mic_tax_fiscal"]["fiscal_index_url"]).decode("cp932", errors="ignore")
        (CACHE / "mic_fiscal_idx.html").write_text(fiscal_html, encoding="utf-8")
        m_fis = re.search(r'href=["\']([^"\']+\.xlsx?)["\'][^>]*>[^<]*全市町村', fiscal_html)
        if not m_fis:
            m_fis = re.search(r'href=["\']([^"\']+shihyou[^"\']+\.xlsx?)["\']', fiscal_html, re.IGNORECASE)
        if m_fis:
            f_url = urllib.parse.urljoin(dom["mic_tax_fiscal"]["fiscal_index_url"], m_fis.group(1))
            download_file(f_url, CACHE / "mic_fiscal_munis.xlsx", force=force)
    except Exception as exc:
        print(f"WARN: MIC fiscal fetch failed: {exc}", file=sys.stderr)

    # 5. MIC CPI regional difference index (消費者物価地域差指数)
    try:
        cpi_url = "https://www.stat.go.jp/data/kouri/kouzou/nenpou_2024.html"
        cpi_html = fetch_bytes(cpi_url).decode("utf-8", errors="ignore")
        (CACHE / "mic_cpi_2024.html").write_text(cpi_html, encoding="utf-8")
        for m in re.finditer(r'href=["\']([^"\']+\.(xlsx|csv))["\']', cpi_html, re.IGNORECASE):
            u = urllib.parse.urljoin(cpi_url, m.group(1))
            download_file(u, CACHE / ("mic_cpi_" + Path(urllib.parse.urlparse(u).path).name), force=force)
            break
    except Exception as exc:
        print(f"WARN: MIC CPI fetch failed: {exc}", file=sys.stderr)

    # 6. MHLW NHI regional difference index
    try:
        nhi_html = fetch_bytes(dom["mhlw_nhi_insurance"]["index_url"]).decode("utf-8", errors="ignore")
        (CACHE / "mhlw_nhi_idx.html").write_text(nhi_html, encoding="utf-8")
    except Exception as exc:
        print(f"WARN: MHLW NHI index fetch failed: {exc}", file=sys.stderr)

    # 7. NPA traffic accident open data index & crime stats index
    for key, fname in [("npa_accident", "npa_accident_idx.html"), ("npa_crime_pdf", "npa_crime_idx.html")]:
        try:
            download_file(dom[key]["index_url"], CACHE / fname, force=force)
        except Exception as exc:
            print(f"WARN: {key} index fetch failed: {exc}", file=sys.stderr)


def main() -> None:
    force = "--force" in sys.argv
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    fetch_domestic_catalogs(sources, force=force)
    fetch_world_bank(sources, force=force)
    fetch_bis_property(sources, force=force)
    print("Fetch complete.")


if __name__ == "__main__":
    main()
