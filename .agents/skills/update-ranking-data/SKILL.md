---
name: update-ranking-data
description: >-
  Update embedded safety and livability ranking datasets (J-SHIS, SSDSE-A, NPA crime PDF & traffic CSV,
  MLIT land price, MIC CPI & fiscal index, MHLW care & NHI insurance, World Bank API v2, BIS property prices,
  USGS Vs30) for twearth and verify Go tests.
---

# Update Twearth Ranking Datasets

Use this skill whenever the user asks to refresh, update, or add official open datasets for the municipality ranking analysis (`RankingPanel` / `internal/store/data/`).

## 1. Overview of Pipeline
All scripts live in `scripts/ranking_data/`:
- `sources.json`: Official registration-free URLs, indicator codes, and PDF/Excel/CSV metadata.
- `fetch_sources.py` / `fetch_more.py` / `fetch_more2.py` / `fetch_more3.py` / `fetch_geo_hazards.py`: Download raw files into `scripts/ranking_data/cache/` (gitignored).
- `enrich_municipalities.py`: Maps 1,911 Japanese municipalities to 5-digit JIS X 0402 codes (`jisCode`, `parentJisCode`, `prefCode`) and 122 global cities to ISO 3166-1 alpha-3 (`countryCode`).
- `build_ranking_data.py`: Parses CSV, Excel (`.xlsx` via zero-dependency `parsers/xlsx_reader.py`), GeoJSON ZIP, and PDF (`swift` + `PDFKit`) into:
  - `internal/store/data/municipality_stats_jp.json.gz` (Domestic baseline)
  - `internal/store/data/municipality_stats_intl.json.gz` (International common baseline)
  - `internal/store/data/municipality_stats_meta.json` (Provenance & target years)

## 2. Step-by-Step Update Procedure
1. **Check & refresh raw open data** (requires network access outside sandbox):
   - Run `python3 scripts/ranking_data/fetch_sources.py --force`
   - Run `python3 scripts/ranking_data/fetch_more.py` and `python3 scripts/ranking_data/fetch_more3.py`
   - For NPA crime statistics PDF: check `https://www.npa.go.jp/publications/statistics/safetylife/jousei.html` for the latest `rXXkeihouhantoukeisiryou.pdf` and update `build_ranking_data.py` if the year filename changed.
   - For MLIT Land Price (`L01`): check `https://nlftp.mlit.go.jp/ksj/gml/data/L01/` for the latest `L01-XX_GML.zip`.
   - For J-SHIS / USGS Vs30: `python3 scripts/ranking_data/fetch_geo_hazards.py` only fetches missing IDs; delete `cache/jshis_munis.json` or `cache/usgs_vs30.json` only if a full refresh is needed.
2. **Rebuild embedded `.json.gz` & metadata**:
   - Run `python3 scripts/ranking_data/build_ranking_data.py`
   - Inspect printed `Parsed counts` and sample outputs (`13101`, `01101`, `JPN`, `USA`) to confirm no regression or missing fields.
3. **Verify Go backend & tests**:
   - Run `go test ./internal/store/... ./internal/analysis/... ./internal/mcp/...`
   - Confirm `TestDualBaseline12Factors` passes for both `domestic` and `international` modes.

## 3. Notes on PDF Extraction
- On macOS, `parsers/parse_safety.py` uses `/usr/bin/swift -module-cache-path /tmp/swift_mod` with `PDFKit` to extract prefectural crime rates (`図表：１－５－２`) from the NPA PDF without external Python dependencies.
- If a ministry changes table column order in a new fiscal year's PDF/Excel, inspect the extracted text/rows first and adjust the column index or regex in `parsers/parse_safety.py` or `parsers/parse_livability.py`.
