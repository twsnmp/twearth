"""Fetch remaining domestic pages/datasets: MIC fiscal portal, MIC CPI summary, e-Stat crime/fire."""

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
    # 1. MIC shihyo_ichiran.html -> find latest fiscal year page -> download全市町村 Excel
    try:
        idx_url = "https://www.soumu.go.jp/iken/shihyo_ichiran.html"
        raw = fetch_bytes(idx_url)
        html = raw.decode("utf-8", errors="ignore")
        if "主要財政指標" not in html:
            html = raw.decode("cp932", errors="ignore")
        sub_links = re.findall(r'href=["\']([^"\']+)["\']', html, re.I)
        r05_pages = [l for l in sub_links if any(k in l for k in ["r05", "r04", "02zaisei"])]
        print("Fiscal subpages:", r05_pages[:10])
        for sub in r05_pages[:2]:
            u = urllib.parse.urljoin(idx_url, sub)
            r2 = fetch_bytes(u)
            h2 = r2.decode("utf-8", errors="ignore")
            if "主要財政指標" not in h2:
                h2 = r2.decode("cp932", errors="ignore")
            xls = re.findall(r'href=["\']([^"\']+\.xlsx?)["\']', h2, re.I)
            print("Fiscal xls links on", u, "->", xls[:10])
            for x in xls:
                xu = urllib.parse.urljoin(u, x)
                download(xu, CACHE / ("mic_fiscal_" + Path(urllib.parse.urlparse(xu).path).name))
            if xls:
                break
    except Exception as exc:
        print(f"WARN: fiscal portal failed: {exc}", file=sys.stderr)

    # 2. MIC CPI k_1.html (消費者物価地域差指数 結果の概要PDF/Excel)
    try:
        k1_url = "https://www.stat.go.jp/data/kouri/kouzou/k_1.html"
        h = fetch_bytes(k1_url).decode("utf-8", errors="ignore")
        links = re.findall(r'href=["\']([^"\']+\.(?:pdf|xlsx?|csv))["\']', h, re.I)
        print("CPI k_1 links:", links[:15])
        for l in links[:6]:
            u = urllib.parse.urljoin(k1_url, l)
            download(u, CACHE / ("mic_cpi_k1_" + Path(urllib.parse.urlparse(u).path).name))
    except Exception as exc:
        print(f"WARN: CPI k_1 failed: {exc}", file=sys.stderr)

    # 3. e-Stat direct search for CPI 2024 Excel/CSV & Crime/Fire K-safety
    try:
        estat_cpi = "https://www.e-stat.go.jp/stat-search/files?page=1&layout=datalist&toukei=00200571&tstat=000001067253&cycle=7&year=20240&month=0&result_back=1&tclass1val=0"
        eh = fetch_bytes(estat_cpi).decode("utf-8", errors="ignore")
        dl_links = re.findall(r'href=["\']([^"\']*file-download[^"\']+)["\']', eh)
        print("e-Stat CPI download links:", dl_links[:10])
        for i, dl in enumerate(dl_links[:4]):
            u = urllib.parse.urljoin("https://www.e-stat.go.jp", dl.replace("&amp;", "&"))
            download(u, CACHE / f"estat_cpi_{i}.xlsx")
    except Exception as exc:
        print(f"WARN: e-Stat CPI failed: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
