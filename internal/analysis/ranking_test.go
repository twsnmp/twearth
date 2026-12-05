package analysis

import (
	"encoding/json"
	"testing"
	"time"

	"github.com/twsnmp/twearth/internal/store"
)

func containsJapaneseRune(s string) bool {
	for _, r := range s {
		if (r >= 0x3000 && r <= 0x9fff) || (r >= 0xff00 && r <= 0xffef) {
			return true
		}
	}
	return false
}

type customTestFactor struct{}

func (customTestFactor) Descriptor() RankingFactorDescriptor {
	return RankingFactorDescriptor{
		ID:            "future_air_quality",
		DefaultWeight: 15,
	}
}

func (customTestFactor) Evaluate(_ *RankingEvalContext, muni store.MunicipalityEntry) RankingFactorScore {
	score := 90.0
	if muni.Group == "global" {
		score = 60.0
	}
	return RankingFactorScore{
		FactorID:   "future_air_quality",
		Score:      score,
		Applicable: true,
		Summary:    "PM2.5 test factor",
		Metrics:    map[string]float64{"pm25": 8.5},
	}
}

func TestBuiltinMunicipalitiesCatalog(t *testing.T) {
	all := store.BuiltinMunicipalities()
	if len(all) < 1900 {
		t.Fatalf("expected at least 1900 built-in municipalities (Japan + Global), got %d", len(all))
	}
	var jpCount, globalCount int
	prefSet := make(map[string]bool)
	for _, m := range all {
		if m.ID == "" || m.Name == "" || m.NameEn == "" || (m.Latitude == 0 && m.Longitude == 0) {
			t.Fatalf("invalid municipality entry: %+v", m)
		}
		if containsJapaneseRune(m.NameEn) || containsJapaneseRune(m.PrefectureEn) || containsJapaneseRune(m.CountryEn) {
			t.Fatalf("expected English fields without Japanese runes for %s (%s): nameEn=%q prefEn=%q countryEn=%q",
				m.ID, m.Name, m.NameEn, m.PrefectureEn, m.CountryEn)
		}
		if m.Group == "japan" {
			jpCount++
			prefSet[m.Prefecture] = true
		} else if m.Group == "global" {
			globalCount++
		}
	}
	if jpCount < 1800 {
		t.Fatalf("expected at least 1800 Japanese municipalities, got %d", jpCount)
	}
	if len(prefSet) != 47 {
		t.Fatalf("expected all 47 Japanese prefectures, got %d", len(prefSet))
	}
	if globalCount < 100 {
		t.Fatalf("expected at least 100 major global cities, got %d", globalCount)
	}
}

func TestRankingManagerAndExtensibility(t *testing.T) {
	st, err := store.Open(t.TempDir())
	if err != nil {
		t.Fatalf("open store: %v", err)
	}
	defer func() { _ = st.Close() }()

	// Seed custom municipality
	added, err := st.SaveCustomMunicipality(store.MunicipalityEntry{
		Name:       "テスト安心市",
		NameEn:     "Test Safe City",
		Prefecture: "岡山県",
		Group:      "japan",
		Region:     "chugoku",
		Latitude:   34.66,
		Longitude:  133.93,
	})
	if err != nil {
		t.Fatalf("SaveCustomMunicipality: %v", err)
	}
	if added.ID == "" {
		t.Fatalf("expected generated ID for custom municipality")
	}

	// Seed earthquakes & disasters near a specific coordinate (e.g. 35.68, 139.75 Tokyo)
	now := time.Now().UTC()
	_ = st.SaveQuakeBatch([]store.QuakeRecord{
		{
			ID:         "q1",
			Source:     "p2pquake",
			Hypocenter: "東京湾",
			Magnitude:  6.2,
			MaxScale:   "5強",
			Latitude:   35.65,
			Longitude:  139.78,
			OccurredAt: now.Add(-10 * 24 * time.Hour),
		},
	})
	_ = st.SaveDisasterBatch([]store.DisasterRecord{
		{
			ID:        "d1",
			Source:    "jma_extra",
			Category:  "flood",
			Severity:  "critical",
			Title:     "大雨特別警報",
			Latitude:  35.68,
			Longitude: 139.75,
			StartedAt: now.Add(-5 * 24 * time.Hour),
			UpdatedAt: now.Add(-5 * 24 * time.Hour),
		},
	})

	// Register a future factor provider to verify plug-and-play extensibility
	RegisterRankingFactor(customTestFactor{})
	defer UnregisterRankingFactor("future_air_quality")

	cat := BuildRankingCatalog(st)
	foundCustomFactor := false
	for _, f := range cat.Factors {
		if f.ID == "future_air_quality" {
			foundCustomFactor = true
			break
		}
	}
	if !foundCustomFactor {
		t.Fatalf("expected newly registered factor 'future_air_quality' in RankingCatalog")
	}
	if cat.TotalCustomCount != 1 {
		t.Fatalf("expected TotalCustomCount=1, got %d", cat.TotalCustomCount)
	}

	doneCh := make(chan struct{}, 1)
	mgr := NewRankingManager(st, nil, nil, func(p RankingProgress) {
		if p.Status == "completed" {
			select {
			case doneCh <- struct{}{}:
			default:
			}
		}
	}, nil)

	cfg := defaultRankingConfig()
	cfg.Scope = "japan_pref"
	cfg.Prefecture = "岡山県"
	if err := mgr.Start(cfg); err != nil {
		t.Fatalf("mgr.Start: %v", err)
	}

	select {
	case <-doneCh:
	case <-time.After(5 * time.Second):
		t.Fatalf("timed out waiting for ranking completion")
	}

	results, err := mgr.ListResults()
	if err != nil {
		t.Fatalf("ListResults: %v", err)
	}
	if len(results) < 25 {
		t.Fatalf("expected at least 25 Okayama municipalities (including custom), got %d", len(results))
	}
	if results[0].Rank != 1 {
		t.Fatalf("expected top item to have Rank=1, got %d", results[0].Rank)
	}
	if _, ok := results[0].FactorScores["future_air_quality"]; !ok {
		t.Fatalf("expected 'future_air_quality' factor score in evaluated item")
	}
}

func TestDualBaseline12Factors(t *testing.T) {
	mgr := NewRankingManager(nil, nil, nil, nil, nil)
	chiyoda, ok := store.GetBuiltinMunicipality("jp-13-001")
	if !ok {
		t.Fatalf("expected jp-13-001 (Chiyoda-ku) in builtin catalog")
	}
	sapporoChuo, ok := store.GetBuiltinMunicipality("jp-01-002")
	if !ok {
		t.Fatalf("expected jp-01-002 (Sapporo Chuo-ku) in builtin catalog")
	}
	ny, ok := store.GetBuiltinMunicipality("global-new-york")
	if !ok {
		t.Fatalf("expected global-new-york in builtin catalog")
	}

	// 1. Domestic baseline mode (Japan only)
	domCfg := defaultRankingConfig()
	domCfg.Scope = "japan_all"
	domRes := mgr.EvaluateSubset(domCfg, []store.MunicipalityEntry{chiyoda, sapporoChuo})
	if len(domRes) != 2 {
		t.Fatalf("expected 2 domestic results, got %d", len(domRes))
	}
	for _, r := range domRes {
		if r.BaselineMode != "domestic" {
			t.Fatalf("expected domestic baselineMode, got %q", r.BaselineMode)
		}
		for _, fid := range []string{"ground", "crime", "accident", "land", "price", "tax", "insurance", "lore", "nuclear", "radiation", "defense"} {
			fs, exists := r.FactorScores[fid]
			if !exists || !fs.Applicable {
				t.Fatalf("expected %s to be applicable for %s in domestic mode, got %+v", fid, r.Municipality.ID, fs)
			}
		}
	}

	// 2. International baseline mode (Japan + Global city evaluated on identical open data)
	intlCfg := defaultRankingConfig()
	intlCfg.Scope = "all"
	intlRes := mgr.EvaluateSubset(intlCfg, []store.MunicipalityEntry{chiyoda, ny})
	if len(intlRes) != 2 {
		t.Fatalf("expected 2 international results, got %d", len(intlRes))
	}
	for _, r := range intlRes {
		if r.BaselineMode != "international" {
			t.Fatalf("expected international baselineMode, got %q", r.BaselineMode)
		}
		if r.FactorScores["lore"].Applicable {
			t.Fatalf("expected lore to be non-applicable in international mode")
		}
		if r.FactorScores["defense"].Applicable {
			t.Fatalf("expected defense to be non-applicable in international mode")
		}
		for _, fid := range []string{"ground", "crime", "accident", "land", "price", "tax", "insurance", "nuclear", "radiation"} {
			fs, exists := r.FactorScores[fid]
			if !exists || !fs.Applicable {
				t.Fatalf("expected %s to be applicable for %s in international mode, got %+v", fid, r.Municipality.ID, fs)
			}
		}
	}
}

func TestEnglishRankingSummariesAndLegacyCacheRefresh(t *testing.T) {
	st, err := store.Open(t.TempDir())
	if err != nil {
		t.Fatalf("open store: %v", err)
	}
	defer func() { _ = st.Close() }()

	wake, ok := store.GetBuiltinMunicipality("jp-33-020")
	if !ok {
		t.Fatalf("expected jp-33-020 (Wake-cho) in builtin catalog")
	}
	if wake.NameEn != "Wake-cho" {
		t.Fatalf("expected Wake-cho for jp-33-020, got %q", wake.NameEn)
	}

	now := time.Now().UTC()
	_ = st.SaveQuakeBatch([]store.QuakeRecord{
		{
			ID:         "q-tottori",
			Source:     "p2pquake",
			Hypocenter: "鳥取県東部",
			Magnitude:  2.7,
			MaxScale:   "1",
			Latitude:   35.35,
			Longitude:  134.25,
			OccurredAt: now.Add(-48 * time.Hour),
		},
	})
	_ = st.SaveDisasterLoreBatch([]store.DisasterLoreRecord{
		{
			ID:           "lore-1",
			Name:         "高潮記念碑",
			DisasterKind: "高潮・洪水",
			Category:     "flood",
			Year:         1934,
			Latitude:     wake.Latitude + 0.02,
			Longitude:    wake.Longitude + 0.02,
		},
	})

	mgr := NewRankingManager(st, nil, nil, nil, nil)
	res := mgr.EvaluateSubset(defaultRankingConfig(), []store.MunicipalityEntry{wake})
	if len(res) != 1 {
		t.Fatalf("expected 1 result, got %d", len(res))
	}
	for fid, fs := range res[0].FactorScores {
		if fs.SummaryEn == "" {
			t.Fatalf("expected non-empty SummaryEn for factor %s", fid)
		}
		if containsJapaneseRune(fs.SummaryEn) {
			t.Fatalf("unexpected Japanese rune in SummaryEn for %s: %q", fid, fs.SummaryEn)
		}
		if fs.Applicable && len(fs.HighlightsEn) == 0 {
			t.Fatalf("expected non-empty HighlightsEn for applicable factor %s", fid)
		}
		for _, h := range fs.HighlightsEn {
			if containsJapaneseRune(h) {
				t.Fatalf("unexpected Japanese rune in HighlightsEn for %s: %q", fid, h)
			}
		}
	}

	// Simulate a legacy cached item in bbolt with Japanese NameEn and verify ListResults refreshes it.
	legacyItem := res[0]
	legacyItem.Municipality.NameEn = "和気町 (Okayama)"
	rawLegacy, err := json.Marshal(legacyItem)
	if err != nil {
		t.Fatalf("marshal legacy item: %v", err)
	}
	if err := st.SaveRankingCacheBatch([]store.RankingCacheEntry{
		{
			ID:          wake.ID,
			TotalScore:  legacyItem.TotalScore,
			PayloadJSON: rawLegacy,
			UpdatedAt:   now,
		},
	}); err != nil {
		t.Fatalf("save legacy cache: %v", err)
	}

	loaded, err := mgr.ListResults()
	if err != nil {
		t.Fatalf("ListResults: %v", err)
	}
	if len(loaded) != 1 || loaded[0].Municipality.NameEn != "Wake-cho" {
		t.Fatalf("expected ListResults to refresh builtin NameEn to Wake-cho, got %+v", loaded)
	}
}

func TestSecurityAndRadiationFactors(t *testing.T) {
	if nucs := store.NuclearFacilities(); len(nucs) < 150 {
		t.Fatalf("expected embedded nuclear facilities >= 150, got %d", len(nucs))
	}
	if defs := store.JapanDefenseFacilities(); len(defs) < 100 {
		t.Fatalf("expected embedded Japan defense facilities >= 100, got %d", len(defs))
	}

	mgr := NewRankingManager(nil, nil, nil, nil, nil)
	rokkasho := store.MunicipalityEntry{
		ID:        "custom-rokkasho",
		Name:      "六ヶ所村",
		NameEn:    "Rokkasho",
		Group:     "japan",
		JISCode:   "02411",
		PrefCode:  "02",
		Latitude:  40.958,
		Longitude: 141.329,
	}
	chiyoda, ok := store.GetBuiltinMunicipality("jp-13-001")
	if !ok {
		t.Fatalf("expected jp-13-001 in builtin catalog")
	}

	cfg := defaultRankingConfig()
	for _, fid := range []string{"nuclear", "radiation", "defense"} {
		if cfg.Weights[fid] != 0 {
			t.Fatalf("expected default weight 0 for %s, got %v", fid, cfg.Weights[fid])
		}
	}

	res := mgr.EvaluateSubset(cfg, []store.MunicipalityEntry{rokkasho, chiyoda})
	if len(res) != 2 {
		t.Fatalf("expected 2 results, got %d", len(res))
	}
	var rokScore, chiScore RankingResultItem
	for _, r := range res {
		if r.Municipality.ID == rokkasho.ID {
			rokScore = r
		} else {
			chiScore = r
		}
	}
	if rokScore.FactorScores["nuclear"].Score >= chiScore.FactorScores["nuclear"].Score {
		t.Fatalf("expected Rokkasho nuclear score (%.1f) < Chiyoda nuclear score (%.1f)",
			rokScore.FactorScores["nuclear"].Score, chiScore.FactorScores["nuclear"].Score)
	}
	if rokScore.FactorScores["nuclear"].Metrics["nearestNuclearKm"] > 10 {
		t.Fatalf("expected Rokkasho nearest nuclear distance <= 10km, got %.1f",
			rokScore.FactorScores["nuclear"].Metrics["nearestNuclearKm"])
	}

	shibetsu, ok := store.GetBuiltinMunicipality("jp-01-030")
	if !ok {
		t.Fatalf("expected jp-01-030 (Shibetsu) in builtin catalog")
	}
	shibRes := mgr.EvaluateSubset(cfg, []store.MunicipalityEntry{shibetsu})
	if len(shibRes) != 1 {
		t.Fatalf("expected 1 result for Shibetsu, got %d", len(shibRes))
	}
	defScore := shibRes[0].FactorScores["defense"]
	if !defScore.Applicable || defScore.Metrics["nearestDefenseKm"] > 30.0 {
		t.Fatalf("expected Shibetsu nearest defense facility (Nayoro Garrison) within 30km, got %+v", defScore)
	}
}
