"""Fetch additional official datasets (fiscal, NHI, NPA traffic/crime, CPI, MLIT L01)."""

from __future__ import annotations

import re
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
CACHE.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "twearth-ranking-data-builder/1.0"}
SSL_CTX = ssl.create_default_context()


def fetch_bytes(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return resp.read()


def download(url: str, dest: Path, force: bool = False, timeout: int = 90) -> bool:
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return True
    try:
        print(f"Downloading {url} -> {dest.name}")
        data = fetch_bytes(url, timeout=timeout)
        dest.write_bytes(data)
        return True
    except Exception as exc:
        print(f"WARN: failed {url}: {exc}", file=sys.stderr)
        return False


def main() -> None:
    # 1. MHLW NHI regional difference Excel
    download("https://www.mhlw.go.jp/content/hokenryo_h29_kiso.xlsx", CACHE / "mhlw_nhi_h29.xlsx")

    # 2. MIC Fiscal Index R05 (全市町村の主要財政指標)
    try:
        r05_url = "https://www.soumu.go.jp/iken/shihyo/r05.html"
        html = fetch_bytes(r05_url).decode("utf-8", errors="ignore")
        if "全市町村" not in html:
            html = fetch_bytes(r05_url).decode("cp932", errors="ignore")
        for m in re.finditer(r'href=["\']([^"\']+\.xlsx?)["\']', html, re.I):
            href = m.group(1)
            full = urllib.parse.urljoin(r05_url, href)
            # Download all excel files on r05 page (usually 5 files)
            fname = "mic_r05_" + Path(urllib.parse.urlparse(full).path).name
            download(full, CACHE / fname)
    except Exception as exc:
        print(f"WARN: mic r05: {exc}", file=sys.stderr)

    # 3. NPA Traffic Accident Open Data (2024 or 2025)
    for yr in ["2025", "2024"]:
        page = f"https://www.npa.go.jp/publications/statistics/koutsuu/opendata/{yr}/opendata_{yr}.html"
        try:
            html = fetch_bytes(page).decode("utf-8", errors="ignore")
            m = re.search(r'href=["\']([^"\']*honhyo[^"\']+\.(?:csv|zip))["\']', html, re.I)
            if m:
                u = urllib.parse.urljoin(page, m.group(1))
                ext = Path(urllib.parse.urlparse(u).path).suffix
                if download(u, CACHE / f"npa_honhyo_{yr}{ext}", timeout=120):
                    break
        except Exception as exc:
            print(f"WARN: npa accident {yr}: {exc}", file=sys.stderr)

    # 4. NPA Crime Statistics R06/R07
    for page in [
        "https://www.npa.go.jp/toukei/keiji35/new_hanzai07.htm",
        "https://www.npa.go.jp/toukei/keiji35/new_hanzai06.htm",
    ]:
        try:
            html = fetch_bytes(page).decode("cp932", errors="ignore")
            links = re.findall(r'href=["\']([^"\']+\.(?:csv|xlsx?|pdf))["\']', html, re.I)
            print(f"NPA crime {page}: {len(links)} links -> {links[:8]}")
            for l in links[:4]:
                u = urllib.parse.urljoin(page, l)
                download(u, CACHE / ("npa_crime_" + Path(urllib.parse.urlparse(u).path).name))
            if links:
                break
        except Exception as exc:
            print(f"WARN: npa crime {page}: {exc}", file=sys.stderr)

    # 5. MIC CPI PDF (都道府県・都市別消費者物価地域差指数)
    download("https://www.stat.go.jp/data/kouri/kouzou/pdf/n_2024_5_1.pdf", CACHE / "mic_cpi_2024_pref.pdf")
    download("https://www.stat.go.jp/data/kouri/kouzou/pdf/n_2024_5_2.pdf", CACHE / "mic_cpi_2024_city.pdf")

    # 6. MLIT Land Price L01 (2025 or 2024 GeoJSON/CSV)
    for yr in ["25", "24"]:
        l01_url = f"https://nlftp.mlit.go.jp/ksj/gml/data/L01/L01-{yr}/L01-{yr}_GML.zip"
        if download(l01_url, CACHE / f"mlit_L01_{yr}_GML.zip", timeout=180):
            break


if __name__ == "__main__":
    main()
