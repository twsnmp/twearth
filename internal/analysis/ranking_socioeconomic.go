package analysis

import (
	"context"
	"fmt"
	"math"
	"time"

	"github.com/twsnmp/twearth/internal/store"
)

func granularityLabel(g string) string {
	switch g {
	case "municipality":
		return "市区町村統計"
	case "designated_city":
		return "政令市統計"
	case "prefecture":
		return "都道府県統計"
	case "nearest":
		return "近隣市区町村補間"
	default:
		return "統計データ"
	}
}

func granularityLabelEn(g string) string {
	switch g {
	case "municipality":
		return "Municipal stats"
	case "designated_city":
		return "Designated city stats"
	case "prefecture":
		return "Prefectural stats"
	case "nearest":
		return "Nearest-municipality interpolation"
	default:
		return "Official stats"
	}
}

var jshisTerrainEn = map[string]string{
	"三角州・海岸低地": "Delta / Coastal Lowland",
	"丘陵":       "Hills",
	"埋立地":      "Reclaimed Land",
	"山地":       "Mountains",
	"山麓地":      "Foothills",
	"岩石台地":     "Rock Terrace",
	"干拓地":      "Polder / Drained Land",
	"後背湿地":     "Backmarsh",
	"扇状地":      "Alluvial Fan",
	"旧河道・旧池沼":  "Former River Channel / Pond",
	"河原":       "Riverbed",
	"沿岸海域":     "Coastal Waters",
	"湖沼":       "Lake / Marsh",
	"火山地":      "Volcanic Terrain",
	"火山山麓地":    "Volcanic Footslope",
	"火山性丘陵":    "Volcanic Hills",
	"火山灰台地":    "Volcanic Ash Plateau",
	"砂丘":       "Sand Dune",
	"砂丘・砂州間低地": "Inter-Dune Lowland",
	"砂州・砂礫州":   "Sandbar / Gravel Bar",
	"砂礫質台地":    "Gravelly Terrace",
	"磯・岩礁":     "Rocky Shore / Reef",
	"自然堤防":     "Natural Levee",
	"谷底低地":     "Valley Bottom Lowland",
}

func terrainLabelEn(t string) string {
	if en, ok := jshisTerrainEn[t]; ok {
		return en
	}
	return ""
}

// ---------------------------------------------------------------------------
// 6. Ground & Seismic/Flood Hazard Factor (地盤の硬さ・将来地震確率・水害復旧負荷)
// ---------------------------------------------------------------------------

type groundFactorProvider struct{}

func (groundFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "ground",
		Category:      "safety",
		DefaultWeight: 15,
	}
}

func (groundFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		_, vs30, ok := store.ResolveIntlStats(muni)
		if !ok || vs30 <= 0 {
			return RankingFactorScore{
				FactorID:   "ground",
				Score:      65,
				Applicable: false,
				Summary:    "Vs30データなし",
				SummaryEn:  "No Vs30 data",
			}
		}
		score := clampScore(25.0 + (vs30-120.0)*0.14)
		return RankingFactorScore{
			FactorID:   "ground",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("Vs30 %.0f m/s (USGS)", vs30),
			SummaryEn:  fmt.Sprintf("Vs30 %.0f m/s (USGS)", vs30),
			Metrics: map[string]float64{
				"vs30": vs30,
			},
			Highlights: []string{
				fmt.Sprintf("表層地盤S波速度 Vs30: %.0f m/s (値が高いほど地盤が硬く揺れにくい)", vs30),
				"出典: USGS Global Vs30 Mosaic (国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("Time-averaged shear-wave velocity Vs30: %.0f m/s (higher = firmer ground)", vs30),
				"Source: USGS Global Vs30 Mosaic (International baseline)",
			},
		}
	}

	if muni.Group != "japan" {
		return RankingFactorScore{
			FactorID:   "ground",
			Score:      70,
			Applicable: false,
			Summary:    "N/A",
			SummaryEn:  "N/A",
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	// For user-added custom locations inside Japan, try on-demand J-SHIS lookup (cached in bbolt)
	if muni.JISCode == "" && ctx.JSHISFetcher != nil {
		lctx, cancel := context.WithTimeout(context.Background(), 6*time.Second)
		rec, jOK := ctx.JSHISFetcher(lctx, muni.Latitude, muni.Longitude)
		cancel()
		if jOK {
			if rec.ARV > 0 {
				v := rec.ARV
				jp.ARV = &v
			}
			if rec.AVS30 > 0 {
				v := rec.AVS30
				jp.AVS30 = &v
			}
			if rec.Terrain != "" {
				jp.Terrain = rec.Terrain
			}
			if rec.Prob30YrI55 > 0 {
				v := rec.Prob30YrI55
				jp.Prob30YrI55 = &v
			}
			ok = true
		}
	}

	if !ok || (jp.ARV == nil && jp.Prob30YrI55 == nil) {
		return RankingFactorScore{
			FactorID:   "ground",
			Score:      70,
			Applicable: false,
			Summary:    "地盤データなし",
			SummaryEn:  "No ground data",
		}
	}

	arv := 1.2
	if jp.ARV != nil {
		arv = *jp.ARV
	}
	prob55 := 0.0
	if jp.Prob30YrI55 != nil {
		prob55 = *jp.Prob30YrI55
	}
	recPct := 0.0
	if jp.DisasterRecoveryPct != nil {
		recPct = *jp.DisasterRecoveryPct
	}

	arvPenalty := math.Min(45.0, math.Max(0, arv-0.9)*32.0)
	probPenalty := math.Min(35.0, prob55*45.0)
	floodPenalty := math.Min(20.0, recPct*4.0)
	score := clampScore(100.0 - arvPenalty - probPenalty - floodPenalty)

	terrainJa := ""
	terrainEn := ""
	if jp.Terrain != "" {
		terrainJa = " (" + jp.Terrain + ")"
		if tEn := terrainLabelEn(jp.Terrain); tEn != "" {
			terrainEn = " (" + tEn + ")"
		}
	}

	highlights := []string{
		fmt.Sprintf("表層地盤増幅率 ARV: %.2f%s", arv, terrainJa),
		fmt.Sprintf("今後30年 震度6弱以上超過確率: %.1f%%", prob55*100.0),
	}
	highlightsEn := []string{
		fmt.Sprintf("Surface ground amplification ARV: %.2f%s", arv, terrainEn),
		fmt.Sprintf("30-yr prob. of JMA Shindo 6- or higher: %.1f%%", prob55*100.0),
	}
	if jp.DisasterRecoveryPct != nil {
		highlights = append(highlights, fmt.Sprintf("自治体歳出に占める災害復旧費率: %.2f%%", recPct))
		highlightsEn = append(highlightsEn, fmt.Sprintf("Municipal disaster recovery expenditure share: %.2f%%", recPct))
	}
	highlights = append(highlights, fmt.Sprintf("出典: 防災科研 J-SHIS / 統計センター SSDSE-A (%s)", granularityLabel(gran)))
	highlightsEn = append(highlightsEn, fmt.Sprintf("Source: NIED J-SHIS / e-Stat SSDSE-A (%s)", granularityLabelEn(gran)))

	metrics := map[string]float64{
		"arv":                 arv,
		"prob30YrI55Pct":      math.Round(prob55*1000) / 10,
		"disasterRecoveryPct": recPct,
	}
	if jp.AVS30 != nil {
		metrics["avs30"] = *jp.AVS30
	}

	return RankingFactorScore{
		FactorID:     "ground",
		Score:        score,
		Applicable:   true,
		Summary:      fmt.Sprintf("増幅率 %.2f / 30年震度6弱 %.1f%%", arv, prob55*100.0),
		SummaryEn:    fmt.Sprintf("ARV %.2f / 30yr I6- %.1f%%", arv, prob55*100.0),
		Metrics:      metrics,
		Highlights:   highlights,
		HighlightsEn: highlightsEn,
	}
}

// ---------------------------------------------------------------------------
// 7. Crime / Public Safety Factor (治安・防犯)
// ---------------------------------------------------------------------------

type crimeFactorProvider struct{}

func (crimeFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "crime",
		Category:      "safety",
		DefaultWeight: 10,
	}
}

func (crimeFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		intl, _, ok := store.ResolveIntlStats(muni)
		if !ok || intl.HomicidePer100k == nil {
			return RankingFactorScore{
				FactorID:   "crime",
				Score:      70,
				Applicable: false,
				Summary:    "治安統計なし",
				SummaryEn:  "No public safety stats",
			}
		}
		rate := *intl.HomicidePer100k
		score := clampScore(100.0 - math.Min(85.0, rate*6.2))
		return RankingFactorScore{
			FactorID:   "crime",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("殺人発生率 %.2f/10万人", rate),
			SummaryEn:  fmt.Sprintf("Homicide %.2f/100k", rate),
			Metrics: map[string]float64{
				"homicidePer100k": rate,
			},
			Highlights: []string{
				fmt.Sprintf("人口10万人当たり意図的殺人発生率: %.2f件", rate),
				"出典: World Bank / UNODC (VC.IHR.PSRC.P5, 国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("Intentional homicides per 100k pop.: %.2f", rate),
				"Source: World Bank / UNODC (VC.IHR.PSRC.P5, International baseline)",
			},
		}
	}

	jp, _, ok := store.ResolveJapanStats(muni)
	if !ok || jp.CrimePer100k == nil {
		return RankingFactorScore{
			FactorID:   "crime",
			Score:      70,
			Applicable: false,
			Summary:    "犯罪統計なし",
			SummaryEn:  "No crime stats",
		}
	}
	rate := *jp.CrimePer100k
	score := clampScore(100.0 - math.Max(0, rate-180.0)*0.065)
	return RankingFactorScore{
		FactorID:   "crime",
		Score:      score,
		Applicable: true,
		Summary:    fmt.Sprintf("刑法犯 %.1f件/10万人", rate),
		SummaryEn:  fmt.Sprintf("Penal offenses %.1f/100k", rate),
		Metrics: map[string]float64{
			"crimePer100k": rate,
		},
		Highlights: []string{
			fmt.Sprintf("人口10万人当たり刑法犯認知件数: %.1f件 (都道府県別)", rate),
			"出典: 警察庁 令和7年の刑法犯に関する統計資料 (PDF抽出)",
		},
		HighlightsEn: []string{
			fmt.Sprintf("Recognized penal code offenses per 100k pop.: %.1f (Prefectural)", rate),
			"Source: National Police Agency Crime Statistics 2025",
		},
	}
}

// ---------------------------------------------------------------------------
// 8. Traffic Accident Factor (交通事故の少なさ)
// ---------------------------------------------------------------------------

type accidentFactorProvider struct{}

func (accidentFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "accident",
		Category:      "safety",
		DefaultWeight: 10,
	}
}

func (accidentFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		intl, _, ok := store.ResolveIntlStats(muni)
		if !ok || intl.TrafficDeathPer100k == nil {
			return RankingFactorScore{
				FactorID:   "accident",
				Score:      70,
				Applicable: false,
				Summary:    "交通事故統計なし",
				SummaryEn:  "No traffic accident stats",
			}
		}
		rate := *intl.TrafficDeathPer100k
		score := clampScore(100.0 - math.Min(85.0, rate*3.4))
		return RankingFactorScore{
			FactorID:   "accident",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("交通死亡率 %.1f/10万人", rate),
			SummaryEn:  fmt.Sprintf("Road deaths %.1f/100k", rate),
			Metrics: map[string]float64{
				"trafficDeathPer100k": rate,
			},
			Highlights: []string{
				fmt.Sprintf("人口10万人当たり交通事故死亡率: %.1f人", rate),
				"出典: World Bank / WHO (SH.STA.TRAF.P5, 国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("Road traffic mortality per 100k pop.: %.1f", rate),
				"Source: World Bank / WHO (SH.STA.TRAF.P5, International baseline)",
			},
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	if !ok || jp.TrafficPer10k == nil {
		return RankingFactorScore{
			FactorID:   "accident",
			Score:      70,
			Applicable: false,
			Summary:    "事故統計なし",
			SummaryEn:  "No accident stats",
		}
	}
	rate := *jp.TrafficPer10k
	score := clampScore(100.0 - math.Min(80.0, rate*1.15))

	accCnt := 0
	if jp.TrafficAccidents != nil {
		accCnt = *jp.TrafficAccidents
	}
	fatal := 0
	if jp.TrafficFatalities != nil {
		fatal = *jp.TrafficFatalities
	}

	return RankingFactorScore{
		FactorID:   "accident",
		Score:      score,
		Applicable: true,
		Summary:    fmt.Sprintf("人身事故 %.1f件/万人", rate),
		SummaryEn:  fmt.Sprintf("Injury crashes %.1f/10k", rate),
		Metrics: map[string]float64{
			"trafficPer10k":     rate,
			"trafficAccidents":  float64(accCnt),
			"trafficFatalities": float64(fatal),
		},
		Highlights: []string{
			fmt.Sprintf("人口1万人当たり人身交通事故: %.1f件 (年間 %d件 / 死者 %d人)", rate, accCnt, fatal),
			fmt.Sprintf("出典: 警察庁 交通事故統計情報オープンデータ 2025 (%s)", granularityLabel(gran)),
		},
		HighlightsEn: []string{
			fmt.Sprintf("Injury traffic crashes per 10k pop.: %.1f (%d/yr, %d fatalities)", rate, accCnt, fatal),
			fmt.Sprintf("Source: NPA Open Traffic Accident Statistics 2025 (%s)", granularityLabelEn(gran)),
		},
	}
}

// ---------------------------------------------------------------------------
// 9. Land / Housing Affordability Factor (地価・住居の手頃さ)
// ---------------------------------------------------------------------------

type landFactorProvider struct{}

func (landFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "land",
		Category:      "livability",
		DefaultWeight: 10,
	}
}

func (landFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		intl, _, ok := store.ResolveIntlStats(muni)
		if !ok || intl.BISPropertyIndex == nil {
			return RankingFactorScore{
				FactorID:   "land",
				Score:      65,
				Applicable: false,
				Summary:    "住宅価格指数なし",
				SummaryEn:  "No housing price index",
			}
		}
		idx := *intl.BISPropertyIndex
		yoy := 0.0
		if intl.BISPropertyYoYPct != nil {
			yoy = *intl.BISPropertyYoYPct
		}
		score := clampScore(100.0 - math.Max(0, (idx-85.0)*0.48) - math.Max(0, yoy*1.2))
		return RankingFactorScore{
			FactorID:   "land",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("住宅価格指数 %.1f (%+.1f%%)", idx, yoy),
			SummaryEn:  fmt.Sprintf("Property idx %.1f (%+.1f%%)", idx, yoy),
			Metrics: map[string]float64{
				"bisPropertyIndex":  idx,
				"bisPropertyYoYPct": yoy,
			},
			Highlights: []string{
				fmt.Sprintf("実質住宅価格指数 (2010=100): %.1f (前年比 %+.1f%%, %s)", idx, yoy, intl.BISPeriod),
				"出典: BIS Selected Residential Property Prices (国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("Real residential property price index (2010=100): %.1f (YoY %+.1f%%, %s)", idx, yoy, intl.BISPeriod),
				"Source: BIS Selected Residential Property Prices (International baseline)",
			},
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	if !ok || jp.LandPriceJpySqm == nil || *jp.LandPriceJpySqm <= 0 {
		return RankingFactorScore{
			FactorID:   "land",
			Score:      75,
			Applicable: false,
			Summary:    "地価データなし",
			SummaryEn:  "No land price data",
		}
	}
	price := *jp.LandPriceJpySqm
	yoy := 0.0
	if jp.LandPriceYoYPct != nil {
		yoy = *jp.LandPriceYoYPct
	}
	// Log10 scale: 10,000 JPY/m2 (~4.0) -> ~94, 100,000 (~5.0) -> ~66, 1,000,000 (~6.0) -> ~38
	score := clampScore(100.0 - math.Max(0, (math.Log10(price)-3.8)*28.0))
	tsuboMan := (price * 3.305785) / 10000.0

	return RankingFactorScore{
		FactorID:   "land",
		Score:      score,
		Applicable: true,
		Summary:    fmt.Sprintf("%.1f万円/㎡ (坪%.1f万)", price/10000.0, tsuboMan),
		SummaryEn:  fmt.Sprintf("¥%.0f/m² (YoY %+.1f%%)", price, yoy),
		Metrics: map[string]float64{
			"landPriceJpySqm": price,
			"landPriceYoYPct": yoy,
		},
		Highlights: []string{
			fmt.Sprintf("住宅地平均公示地価: %.0f円/㎡ (約%.1f万円/坪, 前年比 %+.2f%%)", price, tsuboMan, yoy),
			fmt.Sprintf("出典: 国土交通省 地価公示データ L01-25 (%s)", granularityLabel(gran)),
		},
		HighlightsEn: []string{
			fmt.Sprintf("Avg. official residential land price: ¥%.0f/m² (~¥%.0fk/tsubo, YoY %+.2f%%)", price, tsuboMan*10.0, yoy),
			fmt.Sprintf("Source: MLIT Official Land Price L01-25 (%s)", granularityLabelEn(gran)),
		},
	}
}

// ---------------------------------------------------------------------------
// 10. Consumer Price Level Factor (物価の安さ・安定性)
// ---------------------------------------------------------------------------

type priceFactorProvider struct{}

func (priceFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "price",
		Category:      "livability",
		DefaultWeight: 10,
	}
}

func (priceFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		intl, _, ok := store.ResolveIntlStats(muni)
		if !ok || intl.PriceLevelRatioUS == nil {
			return RankingFactorScore{
				FactorID:   "price",
				Score:      65,
				Applicable: false,
				Summary:    "物価水準データなし",
				SummaryEn:  "No price level data",
			}
		}
		ratio := *intl.PriceLevelRatioUS
		infl := 0.0
		if intl.CPIInflationPct != nil {
			infl = *intl.CPIInflationPct
		}
		score := clampScore(100.0 - math.Max(0, (ratio-0.30)*48.0) - math.Min(25.0, math.Max(0, infl-2.0)*2.5))
		return RankingFactorScore{
			FactorID:   "price",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("物価水準 %.2f (US=1) / インフレ %.1f%%", ratio, infl),
			SummaryEn:  fmt.Sprintf("PPP %.2f (US=1) / Infl %.1f%%", ratio, infl),
			Metrics: map[string]float64{
				"priceLevelRatioUS": ratio,
				"cpiInflationPct":   infl,
			},
			Highlights: []string{
				fmt.Sprintf("PPP物価水準比 (米国=1.00): %.3f / 消費者物価インフレ率: %.2f%%", ratio, infl),
				"出典: World Bank ICP & WDI (PA.NUS.PPP / FP.CPI.TOTL.ZG, 国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("PPP price level ratio (US=1.00): %.3f / CPI inflation: %.2f%%", ratio, infl),
				"Source: World Bank ICP & WDI (PA.NUS.PPP / FP.CPI.TOTL.ZG, International baseline)",
			},
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	if !ok || jp.CPIIndexExRent == nil {
		return RankingFactorScore{
			FactorID:   "price",
			Score:      75,
			Applicable: false,
			Summary:    "物価指数なし",
			SummaryEn:  "No CPI data",
		}
	}
	idx := *jp.CPIIndexExRent
	score := clampScore(75.0 - (idx-100.0)*4.5)

	highlights := []string{
		fmt.Sprintf("消費者物価地域差指数 (家賃除く総合・全国=100): %.1f", idx),
	}
	highlightsEn := []string{
		fmt.Sprintf("Regional CPI difference index (excl. rent, Japan=100): %.1f", idx),
	}
	metrics := map[string]float64{
		"cpiIndexExRent": idx,
	}
	if jp.CPIFoodIndex != nil {
		metrics["cpiFoodIndex"] = *jp.CPIFoodIndex
		highlights = append(highlights, fmt.Sprintf("食料指数: %.1f", *jp.CPIFoodIndex))
		highlightsEn = append(highlightsEn, fmt.Sprintf("Food price index: %.1f", *jp.CPIFoodIndex))
	}
	if jp.CPIUtilityIndex != nil {
		metrics["cpiUtilityIndex"] = *jp.CPIUtilityIndex
		highlights = append(highlights, fmt.Sprintf("光熱・水道指数: %.1f", *jp.CPIUtilityIndex))
		highlightsEn = append(highlightsEn, fmt.Sprintf("Utilities & water index: %.1f", *jp.CPIUtilityIndex))
	}
	highlights = append(highlights, fmt.Sprintf("出典: 総務省統計局 小売物価統計調査(構造編) 2024 (%s)", granularityLabel(gran)))
	highlightsEn = append(highlightsEn, fmt.Sprintf("Source: MIC Retail Price Survey (Structural) 2024 (%s)", granularityLabelEn(gran)))

	return RankingFactorScore{
		FactorID:     "price",
		Score:        score,
		Applicable:   true,
		Summary:      fmt.Sprintf("物価指数 %.1f (全国=100)", idx),
		SummaryEn:    fmt.Sprintf("Regional CPI %.1f (JP=100)", idx),
		Metrics:      metrics,
		Highlights:   highlights,
		HighlightsEn: highlightsEn,
	}
}

// ---------------------------------------------------------------------------
// 11. Local Tax & Fiscal Soundness Factor (税負担の軽さ・自治体財政健全度)
// ---------------------------------------------------------------------------

type taxFactorProvider struct{}

func (taxFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "tax",
		Category:      "livability",
		DefaultWeight: 10,
	}
}

func (taxFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		intl, _, ok := store.ResolveIntlStats(muni)
		if !ok || (intl.GovSpendPctGdp == nil && intl.TaxRevenuePctGdp == nil) {
			return RankingFactorScore{
				FactorID:   "tax",
				Score:      65,
				Applicable: false,
				Summary:    "税・財政統計なし",
				SummaryEn:  "No tax / fiscal stats",
			}
		}
		if intl.GovSpendPctGdp != nil {
			gp := *intl.GovSpendPctGdp
			score := clampScore(95.0 - math.Max(0, gp-10.0)*2.1)
			return RankingFactorScore{
				FactorID:   "tax",
				Score:      score,
				Applicable: true,
				Summary:    fmt.Sprintf("政府支出対GDP比 %.1f%%", gp),
				SummaryEn:  fmt.Sprintf("Gov spend %.1f%% of GDP", gp),
				Metrics: map[string]float64{
					"govSpendPctGdp": gp,
				},
				Highlights: []string{
					fmt.Sprintf("一般政府最終消費支出対GDP比: %.1f%% (公的負担・政府規模の国際比較指標)", gp),
					"出典: World Bank WDI (NE.CON.GOVT.ZS, 国際共通基準)",
				},
				HighlightsEn: []string{
					fmt.Sprintf("General government final consumption expenditure: %.1f%% of GDP", gp),
					"Source: World Bank WDI (NE.CON.GOVT.ZS, International baseline)",
				},
			}
		}
		taxPct := *intl.TaxRevenuePctGdp
		score := clampScore(95.0 - math.Max(0, taxPct-10.0)*1.8)
		return RankingFactorScore{
			FactorID:   "tax",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("税収対GDP比 %.1f%%", taxPct),
			SummaryEn:  fmt.Sprintf("Tax revenue %.1f%% of GDP", taxPct),
			Metrics: map[string]float64{
				"taxRevenuePctGdp": taxPct,
			},
			Highlights: []string{
				fmt.Sprintf("国の税収対GDP比: %.1f%% (低いほど直接・間接税負担が軽い)", taxPct),
				"出典: World Bank / IMF (GC.TAX.TOTL.GD.ZS, 国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("Tax revenue as share of GDP: %.1f%% (lower = lighter tax burden)", taxPct),
				"Source: World Bank / IMF (GC.TAX.TOTL.GD.ZS, International baseline)",
			},
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	if !ok || jp.FiscalCapIndex == nil {
		return RankingFactorScore{
			FactorID:   "tax",
			Score:      70,
			Applicable: false,
			Summary:    "財政指標なし",
			SummaryEn:  "No fiscal indicators",
		}
	}
	fci := *jp.FiscalCapIndex
	cb := 92.0
	if jp.CurrentBalancePct != nil {
		cb = *jp.CurrentBalancePct
	}
	debt := 7.0
	if jp.RealDebtServicePct != nil {
		debt = *jp.RealDebtServicePct
	}

	score := clampScore(55.0 + math.Min(30.0, fci*28.0) - math.Max(0, cb-88.0)*1.1 - math.Max(0, debt-8.0)*1.5)

	highlights := []string{
		fmt.Sprintf("財政力指数: %.2f (高いほど自主財源が豊かで増税リスクが低い)", fci),
		fmt.Sprintf("経常収支比率: %.1f%% / 実質公債費比率: %.1f%%", cb, debt),
	}
	highlightsEn := []string{
		fmt.Sprintf("Fiscal capacity index: %.2f (higher = stronger own-source revenue)", fci),
		fmt.Sprintf("Ordinary balance ratio: %.1f%% / Real debt service ratio: %.1f%%", cb, debt),
	}
	metrics := map[string]float64{
		"fiscalCapIndex":     fci,
		"currentBalancePct":  cb,
		"realDebtServicePct": debt,
	}
	if jp.LocalTaxPerCapitaK != nil {
		metrics["localTaxPerCapitaK"] = *jp.LocalTaxPerCapitaK
		highlights = append(highlights, fmt.Sprintf("住民1人当たり地方税収: %.1f千円", *jp.LocalTaxPerCapitaK))
		highlightsEn = append(highlightsEn, fmt.Sprintf("Local tax revenue per resident: ¥%.1fk", *jp.LocalTaxPerCapitaK))
	}
	highlights = append(highlights, fmt.Sprintf("出典: 総務省 令和6年度地方公共団体の主要財政指標一覧 (%s)", granularityLabel(gran)))
	highlightsEn = append(highlightsEn, fmt.Sprintf("Source: MIC FY2024 Municipal Fiscal Indicators (%s)", granularityLabelEn(gran)))

	return RankingFactorScore{
		FactorID:     "tax",
		Score:        score,
		Applicable:   true,
		Summary:      fmt.Sprintf("財政力 %.2f / 経常収支 %.1f%%", fci, cb),
		SummaryEn:    fmt.Sprintf("Fiscal idx %.2f / Balance %.1f%%", fci, cb),
		Metrics:      metrics,
		Highlights:   highlights,
		HighlightsEn: highlightsEn,
	}
}

// ---------------------------------------------------------------------------
// 12. Social Insurance Burden Factor (介護保険・国民健康保険・公的医療負担)
// ---------------------------------------------------------------------------

type insuranceFactorProvider struct{}

func (insuranceFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "insurance",
		Category:      "livability",
		DefaultWeight: 10,
	}
}

func (insuranceFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		intl, _, ok := store.ResolveIntlStats(muni)
		if !ok || intl.HealthOutOfPocketPct == nil {
			return RankingFactorScore{
				FactorID:   "insurance",
				Score:      65,
				Applicable: false,
				Summary:    "医療保険統計なし",
				SummaryEn:  "No health insurance stats",
			}
		}
		oop := *intl.HealthOutOfPocketPct
		pub := 0.0
		if intl.HealthPublicPctGdp != nil {
			pub = *intl.HealthPublicPctGdp
		}
		score := clampScore(95.0 - math.Min(65.0, oop*1.35) + math.Min(12.0, pub*1.2))
		return RankingFactorScore{
			FactorID:   "insurance",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("医療自己負担 %.1f%%", oop),
			SummaryEn:  fmt.Sprintf("Out-of-pocket %.1f%%", oop),
			Metrics: map[string]float64{
				"healthOutOfPocketPct": oop,
				"healthPublicPctGdp":   pub,
			},
			Highlights: []string{
				fmt.Sprintf("医療費の自己負担割合: %.1f%% (低いほど公的保険が手厚い)", oop),
				fmt.Sprintf("公的医療支出対GDP比: %.1f%%", pub),
				"出典: World Bank / WHO (SH.XPD.OOPC.CH.ZS, 国際共通基準)",
			},
			HighlightsEn: []string{
				fmt.Sprintf("Out-of-pocket health expenditure share: %.1f%% (lower = stronger public coverage)", oop),
				fmt.Sprintf("Public health expenditure: %.1f%% of GDP", pub),
				"Source: World Bank / WHO (SH.XPD.OOPC.CH.ZS, International baseline)",
			},
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	if !ok || (jp.CareInsuranceMonthly == nil && jp.NHIStdIndex == nil) {
		return RankingFactorScore{
			FactorID:   "insurance",
			Score:      70,
			Applicable: false,
			Summary:    "保険料データなし",
			SummaryEn:  "No insurance premium data",
		}
	}

	var parts []float64
	var highlights []string
	var highlightsEn []string
	metrics := map[string]float64{}

	if jp.CareInsuranceMonthly != nil {
		m := *jp.CareInsuranceMonthly
		careScore := clampScore(100.0 - math.Max(0, (m-3500.0)*0.011))
		parts = append(parts, careScore)
		metrics["careInsuranceMonthly"] = m
		highlights = append(highlights, fmt.Sprintf("第9期 介護保険第1号基準月額: %.0f円", m))
		highlightsEn = append(highlightsEn, fmt.Sprintf("9th-term long-term care base monthly premium: ¥%.0f", m))
	}
	if jp.NHIStdIndex != nil {
		idx := *jp.NHIStdIndex
		nhiScore := clampScore(100.0 - math.Max(0, (idx-0.65)*62.0))
		parts = append(parts, nhiScore)
		metrics["nhiStdIndex"] = idx
		highlights = append(highlights, fmt.Sprintf("国民健康保険 保険料標準化指数 (全国=1.00): %.3f", idx))
		highlightsEn = append(highlightsEn, fmt.Sprintf("National Health Insurance standardized premium index (JP=1.00): %.3f", idx))
	}
	sum := 0.0
	for _, p := range parts {
		sum += p
	}
	score := clampScore(sum / float64(len(parts)))
	highlights = append(highlights, fmt.Sprintf("出典: 厚生労働省 第9期介護保険料 / 国保地域差分析 (%s)", granularityLabel(gran)))
	highlightsEn = append(highlightsEn, fmt.Sprintf("Source: MHLW 9th Care Insurance & NHI Regional Analysis (%s)", granularityLabelEn(gran)))

	summary := ""
	summaryEn := ""
	if jp.CareInsuranceMonthly != nil && jp.NHIStdIndex != nil {
		summary = fmt.Sprintf("介護 %.0f円/月 / 国保指数 %.2f", *jp.CareInsuranceMonthly, *jp.NHIStdIndex)
		summaryEn = fmt.Sprintf("Care ¥%.0f/mo / NHI idx %.2f", *jp.CareInsuranceMonthly, *jp.NHIStdIndex)
	} else if jp.CareInsuranceMonthly != nil {
		summary = fmt.Sprintf("介護 %.0f円/月", *jp.CareInsuranceMonthly)
		summaryEn = fmt.Sprintf("Care ¥%.0f/mo", *jp.CareInsuranceMonthly)
	} else {
		summary = fmt.Sprintf("国保指数 %.2f", *jp.NHIStdIndex)
		summaryEn = fmt.Sprintf("NHI idx %.2f", *jp.NHIStdIndex)
	}

	return RankingFactorScore{
		FactorID:     "insurance",
		Score:        score,
		Applicable:   true,
		Summary:      summary,
		SummaryEn:    summaryEn,
		Metrics:      metrics,
		Highlights:   highlights,
		HighlightsEn: highlightsEn,
	}
}
