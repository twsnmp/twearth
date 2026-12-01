"""Fetch MIC R05 fiscal Excel, MIC CPI 2024 summary PDFs, and NPA crime stats."""

from __future__ import annotations

import re
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
HEADERS = {"User-Agent": "twearth-ranking-data-builder/1.0"}
SSL_CTX = ssl.create_default_context()


def fetch_bytes(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return resp.read()


def download(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        return True
    try:
        print(f"Downloading {url} -> {dest.name}")
        dest.write_bytes(fetch_bytes(url))
        return True
    except Exception as exc:
        print(f"WARN: failed {url}: {exc}", file=sys.stderr)
        return False


def main() -> None:
    # 1. MIC R05 fiscal index
    r05_url = "https://www.soumu.go.jp/menu_sisaku/hakusyo/chihou/zaisihyou/02zaisei01_04000137.html"
    try:
        raw = fetch_bytes(r05_url)
        html = raw.decode("utf-8", errors="ignore")
        if "財政" not in html:
            html = raw.decode("cp932", errors="ignore")
        links = re.findall(r'href=["\']([^"\']+\.xlsx?)["\']', html, re.I)
        print("MIC R05 excel links:", links)
        for l in links:
            full = urllib.parse.urljoin(r05_url, l)
            download(full, CACHE / ("mic_r05_" + Path(urllib.parse.urlparse(full).path).name))
    except Exception as exc:
        print(f"WARN: MIC R05 failed: {exc}", file=sys.stderr)

    # 2. MIC CPI 2024 tables (1_1, 1_2, 2, 4)
    for part in ["n_2024_1_1.pdf", "n_2024_1_2.pdf", "n_2024_2.pdf", "n_2024_4.pdf"]:
        download(f"https://www.stat.go.jp/data/kouri/kouzou/pdf/{part}", CACHE / f"mic_cpi_{part}")

    # 3. NPA crime statistics (令和6年/令和7年 犯罪統計)
    for url in [
        "https://www.npa.go.jp/publications/statistics/sousa/index.html",
        "https://www.npa.go.jp/toukei/seianki/R06/r06_hanzai.html",
    ]:
        try:
            raw = fetch_bytes(url)
            html = raw.decode("utf-8", errors="ignore")
            links = re.findall(r'href=["\']([^"\']+\.(?:pdf|xlsx?|csv))["\']', html, re.I)
            print(f"NPA {url}: {len(links)} links -> {links[:10]}")
        except Exception as exc:
            print(f"WARN: {url}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
