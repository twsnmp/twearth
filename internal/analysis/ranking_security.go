package analysis

import (
	"fmt"
	"math"

	"github.com/twsnmp/twearth/internal/store"
)

// ---------------------------------------------------------------------------
// 13. Nuclear Facility Proximity Factor (原子力施設からの距離)
// ---------------------------------------------------------------------------

type nuclearFactorProvider struct{}

func (nuclearFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "nuclear",
		Category:      "safety",
		DefaultWeight: 0,
	}
}

func nuclearStatusJa(status, category string) string {
	if category == "fuel_cycle" {
		if status == "decommissioning" {
			return "核燃料サイクル・廃止措置"
		}
		return "核燃料サイクル施設"
	}
	switch status {
	case "decommissioning":
		return "廃炉作業中"
	case "under_construction":
		return "建設中"
	default:
		return "商業炉(運転/停止中)"
	}
}

func nuclearStatusEn(status, category string) string {
	if category == "fuel_cycle" {
		if status == "decommissioning" {
			return "Fuel cycle / decommissioning"
		}
		return "Fuel cycle facility"
	}
	switch status {
	case "decommissioning":
		return "Decommissioning"
	case "under_construction":
		return "Under construction"
	default:
		return "Power reactor"
	}
}

func (nuclearFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	facilities := ctx.NuclearFacilities
	if len(facilities) == 0 {
		facilities = store.NuclearFacilities()
	}
	if len(facilities) == 0 {
		return RankingFactorScore{
			FactorID:   "nuclear",
			Score:      95,
			Applicable: false,
			Summary:    "原子力施設データなし",
			SummaryEn:  "No nuclear facility data",
		}
	}

	nearestDist := math.MaxFloat64
	var nearest store.NuclearFacility
	within30 := 0
	within50 := 0
	within100 := 0

	for _, f := range facilities {
		d := haversineKmAnalysis(muni.Latitude, muni.Longitude, f.Latitude, f.Longitude)
		if d <= 30.0 {
			within30++
		}
		if d <= 50.0 {
			within50++
		}
		if d <= 100.0 {
			within100++
		}
		if d < nearestDist {
			nearestDist = d
			nearest = f
		}
	}

	penalty := 0.0
	if nearestDist < 30.0 {
		// Inside 30 km (UPZ guideline zone): steep penalty up to 65 pts + base 25
		penalty = 25.0 + ((30.0-nearestDist)/30.0)*65.0
	} else if nearestDist < 100.0 {
		// 30..100 km: gradual decay from 25 down to 0
		penalty = ((100.0 - nearestDist) / 70.0) * 25.0
	}
	if nearest.Status == "decommissioning" {
		penalty *= 0.8
	}
	if within50 > 1 {
		penalty += math.Min(15.0, float64(within50-1)*4.0)
	}

	score := clampScore(100.0 - math.Min(95.0, penalty))
	nameJa := nearest.Name
	if nameJa == "" {
		nameJa = nearest.NameEn
	}
	nameEn := nearest.NameEn
	if nameEn == "" {
		nameEn = nearest.Name
	}

	highlights := []string{
		fmt.Sprintf("最寄り原子力施設: %s (約%.1fkm, %s)", nameJa, nearestDist, nuclearStatusJa(nearest.Status, nearest.Category)),
		fmt.Sprintf("半径30km圏内: %d箇所 / 50km圏内: %d箇所 / 100km圏内: %d箇所", within30, within50, within100),
	}
	highlightsEn := []string{
		fmt.Sprintf("Nearest nuclear facility: %s (~%.1fkm, %s)", nameEn, nearestDist, nuclearStatusEn(nearest.Status, nearest.Category)),
		fmt.Sprintf("Facilities within 30km: %d / 50km: %d / 100km: %d", within30, within50, within100),
	}

	return RankingFactorScore{
		FactorID:   "nuclear",
		Score:      score,
		Applicable: true,
		Summary:    fmt.Sprintf("最寄り %.0fkm (%s)", nearestDist, nameJa),
		SummaryEn:  fmt.Sprintf("Nearest %.0fkm (%s)", nearestDist, nameEn),
		Metrics: map[string]float64{
			"nearestNuclearKm":   math.Round(nearestDist*10) / 10,
			"nuclearWithin30Km":  float64(within30),
			"nuclearWithin50Km":  float64(within50),
			"nuclearWithin100Km": float64(within100),
		},
		Highlights:   highlights,
		HighlightsEn: highlightsEn,
	}
}

// ---------------------------------------------------------------------------
// 14. Ambient Radiation Dose Rate Factor (空間放射線量率)
// ---------------------------------------------------------------------------

type radiationFactorProvider struct{}

func (radiationFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "radiation",
		Category:      "safety",
		DefaultWeight: 0,
	}
}

func scoreRadiationUSvH(usv float64) float64 {
	if usv <= 0.08 {
		return 100.0
	}
	if usv <= 0.15 {
		return clampScore(100.0 - ((usv-0.08)/0.07)*15.0)
	}
	if usv <= 0.23 {
		return clampScore(85.0 - ((usv-0.15)/0.08)*25.0)
	}
	return clampScore(60.0 - math.Min(55.0, (usv-0.23)*80.0))
}

func (radiationFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if ctx.BaselineMode == "international" {
		usv, ok := store.ResolveIntlRadiation(muni)
		if !ok || usv <= 0 {
			return RankingFactorScore{
				FactorID:   "radiation",
				Score:      75,
				Applicable: false,
				Summary:    "放射線データなし",
				SummaryEn:  "No radiation data",
			}
		}
		score := scoreRadiationUSvH(usv)
		srcJa := "Safecast オープンデータ (CC0)"
		srcEn := "Safecast Open Radiation Data (CC0)"
		if muni.Group == "japan" {
			srcJa = "原子力規制委員会 ENVRADDB / Safecast"
			srcEn = "NRA ENVRADDB / Safecast"
		}
		return RankingFactorScore{
			FactorID:   "radiation",
			Score:      score,
			Applicable: true,
			Summary:    fmt.Sprintf("%.3f μSv/h", usv),
			SummaryEn:  fmt.Sprintf("%.3f μSv/h", usv),
			Metrics: map[string]float64{
				"ambientRadiationUSvH": math.Round(usv*10000) / 10000,
			},
			Highlights: []string{
				fmt.Sprintf("空間放射線量率(中央値): %.3f μSv/h (除染目安基準: 0.23 μSv/h)", usv),
				"出典: " + srcJa,
			},
			HighlightsEn: []string{
				fmt.Sprintf("Ambient radiation dose rate (median): %.3f μSv/h (benchmark: 0.23 μSv/h)", usv),
				"Source: " + srcEn,
			},
		}
	}

	if muni.Group != "japan" {
		return RankingFactorScore{
			FactorID:   "radiation",
			Score:      75,
			Applicable: false,
			Summary:    "N/A",
			SummaryEn:  "N/A",
		}
	}

	jp, gran, ok := store.ResolveJapanStats(muni)
	if !ok || jp.RadiationUSvH == nil || *jp.RadiationUSvH <= 0 {
		return RankingFactorScore{
			FactorID:   "radiation",
			Score:      75,
			Applicable: false,
			Summary:    "放射線データなし",
			SummaryEn:  "No radiation data",
		}
	}

	usv := *jp.RadiationUSvH
	score := scoreRadiationUSvH(usv)

	return RankingFactorScore{
		FactorID:   "radiation",
		Score:      score,
		Applicable: true,
		Summary:    fmt.Sprintf("%.3f μSv/h", usv),
		SummaryEn:  fmt.Sprintf("%.3f μSv/h", usv),
		Metrics: map[string]float64{
			"ambientRadiationUSvH": math.Round(usv*10000) / 10000,
		},
		Highlights: []string{
			fmt.Sprintf("空間放射線量率(中央値): %.3f μSv/h (除染目安基準: 0.23 μSv/h)", usv),
			fmt.Sprintf("出典: 原子力規制委員会 ENVRADDB (%s)", granularityLabel(gran)),
		},
		HighlightsEn: []string{
			fmt.Sprintf("Ambient radiation dose rate (median): %.3f μSv/h (benchmark: 0.23 μSv/h)", usv),
			fmt.Sprintf("Source: NRA ENVRADDB (%s)", granularityLabelEn(gran)),
		},
	}
}

// ---------------------------------------------------------------------------
// 15. Defense Facility Proximity Factor (防衛・軍事施設からの距離 - 国内専用)
// ---------------------------------------------------------------------------

type defenseFactorProvider struct{}

func (defenseFactorProvider) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "defense",
		Category:      "safety",
		DefaultWeight: 0,
		JapanOnly:     true,
	}
}

func defenseBranchLabel(branch string) (string, string) {
	switch branch {
	case "gsdf":
		return "陸上自衛隊", "JGSDF"
	case "msdf":
		return "海上自衛隊", "JMSDF"
	case "asdf":
		return "航空自衛隊", "JASDF"
	case "usfj":
		return "在日米軍", "USFJ"
	default:
		return "防衛施設", "Defense"
	}
}

func (defenseFactorProvider) Evaluate(ctx *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	if muni.Group != "japan" || ctx.BaselineMode == "international" {
		return RankingFactorScore{
			FactorID:   "defense",
			Score:      80,
			Applicable: false,
			Summary:    "N/A (国際基準では対象外)",
			SummaryEn:  "N/A (Excluded in international baseline)",
		}
	}

	facilities := ctx.DefenseFacilities
	if len(facilities) == 0 {
		facilities = store.JapanDefenseFacilities()
	}
	if len(facilities) == 0 {
		return RankingFactorScore{
			FactorID:   "defense",
			Score:      90,
			Applicable: false,
			Summary:    "防衛施設データなし",
			SummaryEn:  "No defense facility data",
		}
	}

	nearestDist := math.MaxFloat64
	var nearest store.DefenseFacility
	within15 := 0
	within30 := 0

	for _, f := range facilities {
		d := haversineKmAnalysis(muni.Latitude, muni.Longitude, f.Latitude, f.Longitude)
		if d <= 15.0 {
			within15++
		}
		if d <= 30.0 {
			within30++
		}
		if d < nearestDist {
			nearestDist = d
			nearest = f
		}
	}

	penalty := 0.0
	if nearestDist < 15.0 {
		penalty = 15.0 + ((15.0-nearestDist)/15.0)*45.0
	} else if nearestDist < 30.0 {
		penalty = ((30.0 - nearestDist) / 15.0) * 15.0
	}
	if within15 > 1 {
		penalty += math.Min(20.0, float64(within15-1)*5.0)
	}

	score := clampScore(100.0 - math.Min(90.0, penalty))
	branchJa, branchEn := defenseBranchLabel(nearest.Branch)
	nameEn := nearest.NameEn
	if nameEn == "" || hasNonASCII(nameEn) {
		switch nearest.Branch {
		case "gsdf":
			nameEn = "JGSDF Garrison"
		case "msdf":
			nameEn = "JMSDF Base"
		case "asdf":
			nameEn = "JASDF Base"
		default:
			nameEn = "Defense Facility"
		}
	}

	return RankingFactorScore{
		FactorID:   "defense",
		Score:      score,
		Applicable: true,
		Summary:    fmt.Sprintf("最寄り %.1fkm (%s)", nearestDist, nearest.Name),
		SummaryEn:  fmt.Sprintf("Nearest %.1fkm (%s)", nearestDist, nameEn),
		Metrics: map[string]float64{
			"nearestDefenseKm":  math.Round(nearestDist*10) / 10,
			"defenseWithin15Km": float64(within15),
			"defenseWithin30Km": float64(within30),
		},
		Highlights: []string{
			fmt.Sprintf("最寄り防衛・軍事施設: %s [%s] (約%.1fkm)", nearest.Name, branchJa, nearestDist),
			fmt.Sprintf("半径15km圏内: %d箇所 / 30km圏内: %d箇所", within15, within30),
		},
		HighlightsEn: []string{
			fmt.Sprintf("Nearest defense facility: %s [%s] (~%.1fkm)", nameEn, branchEn, nearestDist),
			fmt.Sprintf("Facilities within 15km: %d / 30km: %d", within15, within30),
		},
	}
}

func hasNonASCII(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] >= 0x80 {
			return true
		}
	}
	return false
}
