# 地域ランキング分析 埋め込みデータ更新ガイド

`twearth` の地域ランキング分析は、すべて**ユーザー登録不要・APIキー不要**の公的オープンデータを事前集計し、`internal/store/data/` に埋め込んでいます（カスタム追加座標の J-SHIS 地盤・30年震度確率のみオンデマンド取得＋`bbolt`キャッシュ）。

また、比較対象に応じて2つの基準データを自動的に切り替えます：
- **国内精密基準 (`domestic`)**: 日本の市区町村同士を比較するときに使用（市区町村別・都道府県別の日本の省庁統計）
- **国際共通基準 (`international`)**: 海外都市を含む比較（`global` / `all` 等）のときに使用（日本も海外63カ国・122都市も同じ USGS / World Bank / BIS の国際基準データで評価）

---

## 1. 収録データソース一覧と更新周期

### 国内精密基準 (`municipality_stats_jp.json.gz`)
| 評価軸 | データソース | 形式 | 更新周期 | パーサ |
| :--- | :--- | :--- | :--- | :--- |
| `ground` | 防災科研 J-SHIS Web API (`sstrct/V4`, `pshm`) | REST GeoJSON | 年1回 | `fetch_geo_hazards.py` / `parse_safety.py` |
| `ground` / 財政補助 | 統計センター SSDSE-A (教育用標準データセット) | CSV | 年1回 | `parse_safety.py` |
| `crime` | 警察庁「刑法犯に関する統計資料」(図表1-5-2) | **PDF** | 年1回(8月頃) | `parse_safety.py` (Swift PDFKit) |
| `accident` | 警察庁「交通事故統計情報オープンデータ」(本票) | CSV | 年1回 | `parse_safety.py` |
| `land` | 国土交通省 国土数値情報 地価公示 (`L01`) | GeoJSON ZIP | 年1回(3月) | `parse_livability.py` |
| `price` | 総務省統計局「消費者物価地域差指数」(e-Stat) | Excel | 年1回 | `parse_livability.py` |
| `tax` | 総務省「地方公共団体の主要財政指標一覧」 | Excel | 年1回 | `parse_livability.py` |
| `insurance` | 厚生労働省 第9期介護保険料 / 市町村国保地域差分析 | Excel | 3年毎 / 基準 | `parse_livability.py` |
| `nuclear` | WRI Global Power Plant Database / 原子力規制委員会公表施設 | CSV / JSON | 年1回 | `fetch_security_radiation.py` (`nuclear_facilities.json.gz`) |
| `radiation` | 原子力規制委員会 環境放射能・放射線データベース (ENVRADDB) | JSON / API | 年1回 | `fetch_security_radiation.py` |
| `defense` | 防衛省・各自衛隊駐屯地・基地 / 在日米軍施設一覧 | 公開データ | 年1回 | `fetch_security_radiation.py` (`jp_defense_facilities.json.gz`) |

### 国際共通基準 (`municipality_stats_intl.json.gz`)
| 評価軸 | データソース | 形式 | 更新周期 |
| :--- | :--- | :--- | :--- |
| `ground` | USGS Global Vs30 Hybrid Mosaic | ArcGIS REST JSON | 随時 |
| `crime` | World Bank API v2 / UNODC (`VC.IHR.PSRC.P5`) | JSON API | 年1回 |
| `accident` | World Bank API v2 / WHO (`SH.STA.TRAF.P5`) | JSON API | 年1回 |
| `land` | BIS Selected Residential Property Prices (`WS_SPP`) | SDMX CSV API | 四半期 |
| `price` | World Bank API v2 (`PA.NUS.PPP`, `PA.NUS.FCRF`, `FP.CPI.TOTL.ZG`) | JSON API | 年1回 |
| `tax` | World Bank API v2 (`NE.CON.GOVT.ZS`, `GC.TAX.TOTL.GD.ZS`) | JSON API | 年1回 |
| `insurance` | World Bank API v2 / WHO (`SH.XPD.OOPC.CH.ZS`, `SH.XPD.GHED.GD.ZS`) | JSON API | 年1回 |
| `nuclear` | WRI Global Power Plant Database (Nuclear) | CSV | 年1回 |
| `radiation` | Safecast Open Radiation Data (CC0) | JSON / API | 年1回 |

---

## 2. 更新手順（AIエージェント・開発者共通）

1. **最新データの取得**（`scripts/ranking_data/cache/` に保存、`.gitignore` 対象）:
   ```bash
   python3 scripts/ranking_data/fetch_sources.py --force
   python3 scripts/ranking_data/fetch_more.py
   python3 scripts/ranking_data/fetch_more3.py
   python3 scripts/ranking_data/fetch_geo_hazards.py
   python3 scripts/ranking_data/fetch_security_radiation.py
   ```
2. **（必要な場合）自治体カタログへのJIS/ISOコード再付与**:
   ```bash
   python3 scripts/ranking_data/enrich_municipalities.py
   ```
3. **埋め込みデータ再生成と検証**:
   ```bash
   python3 scripts/ranking_data/build_ranking_data.py
   go test ./internal/store/... ./internal/analysis/... ./internal/mcp/...
   ```
4. **PDF・Excel 抽出時の注意点**:
   - 警察庁犯罪統計PDFの表抽出は macOS 標準の `swift` + `PDFKit` を使用しており、追加の Python パッケージは不要です。
   - 年度更新時に総務省・厚労省のリンクURLや表の行・列位置が変わった場合は、`scripts/ranking_data/sources.json` と該当パーサを確認してください。
