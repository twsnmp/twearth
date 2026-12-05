package store

import (
	"bytes"
	"compress/gzip"
	_ "embed"
	"encoding/json"
	"io"
	"math"
	"strings"
	"sync"
	"time"

	bolt "go.etcd.io/bbolt"
)

//go:embed data/municipality_stats_jp.json.gz
var embeddedStatsJPGz []byte

//go:embed data/municipality_stats_intl.json.gz
var embeddedStatsIntlGz []byte

//go:embed data/municipality_stats_meta.json
var embeddedStatsMetaJSON []byte

//go:embed data/nuclear_facilities.json.gz
var embeddedNuclearFacilitiesGz []byte

//go:embed data/jp_defense_facilities.json.gz
var embeddedDefenseFacilitiesGz []byte

// JapanMunicipalityStats holds embedded official safety and livability metrics for a Japanese municipality or prefecture.
type JapanMunicipalityStats struct {
	JISCode              string   `json:"jisCode"`
	PrefCode             string   `json:"prefCode"`
	Population           *int     `json:"population,omitempty"`
	LocalTaxPerCapitaK   *float64 `json:"localTaxPerCapitaK,omitempty"`
	ClinicsPer10k        *float64 `json:"clinicsPer10k,omitempty"`
	DisasterRecoveryPct  *float64 `json:"disasterRecoveryPct,omitempty"`
	LocalTaxSharePct     *float64 `json:"localTaxSharePct,omitempty"`
	ARV                  *float64 `json:"arv,omitempty"`
	AVS30                *float64 `json:"avs30,omitempty"`
	Terrain              string   `json:"terrain,omitempty"`
	Prob30YrI55          *float64 `json:"t30_i55_ps,omitempty"`
	Prob30YrI60          *float64 `json:"t30_i60_ps,omitempty"`
	Prob30YrI50          *float64 `json:"t30_i50_ps,omitempty"`
	TrafficAccidents     *int     `json:"trafficAccidents,omitempty"`
	TrafficFatalities    *int     `json:"trafficFatalities,omitempty"`
	TrafficInjuries      *int     `json:"trafficInjuries,omitempty"`
	TrafficPer10k        *float64 `json:"trafficPer10k,omitempty"`
	CrimePer100k         *float64 `json:"crimePer100k,omitempty"`
	CrimeYear            *int     `json:"crimeYear,omitempty"`
	LandPriceJpySqm      *float64 `json:"landPriceJpySqm,omitempty"`
	LandSampleCount      *int     `json:"landSampleCount,omitempty"`
	LandPriceYoYPct      *float64 `json:"landPriceYoYPct,omitempty"`
	CPIIndexExRent       *float64 `json:"cpiIndexExRent,omitempty"`
	CPIIndexTotal        *float64 `json:"cpiIndexTotal,omitempty"`
	CPIFoodIndex         *float64 `json:"cpiFoodIndex,omitempty"`
	CPIUtilityIndex      *float64 `json:"cpiUtilityIndex,omitempty"`
	FiscalCapIndex       *float64 `json:"fiscalCapIndex,omitempty"`
	CurrentBalancePct    *float64 `json:"currentBalancePct,omitempty"`
	RealDebtServicePct   *float64 `json:"realDebtServicePct,omitempty"`
	FutureBurdenPct      *float64 `json:"futureBurdenPct,omitempty"`
	CareInsuranceMonthly *float64 `json:"careInsuranceMonthly,omitempty"`
	NHIStdIndex          *float64 `json:"nhiStdIndex,omitempty"`
	NHIStdAmount         *float64 `json:"nhiStdAmount,omitempty"`
	RadiationUSvH        *float64 `json:"radiationUSvH,omitempty"`
}

// IntlCountryStats holds international open-data baseline metrics keyed by ISO 3166-1 alpha-3 country code.
type IntlCountryStats struct {
	HomicidePer100k      *float64 `json:"homicidePer100k,omitempty"`
	TrafficDeathPer100k  *float64 `json:"trafficDeathPer100k,omitempty"`
	PriceLevelRatioUS    *float64 `json:"priceLevelRatioUS,omitempty"`
	CPIInflationPct      *float64 `json:"cpiInflationPct,omitempty"`
	GovSpendPctGdp       *float64 `json:"govSpendPctGdp,omitempty"`
	TaxRevenuePctGdp     *float64 `json:"taxRevenuePctGdp,omitempty"`
	HealthOutOfPocketPct *float64 `json:"healthOutOfPocketPct,omitempty"`
	HealthPublicPctGdp   *float64 `json:"healthPublicPctGdp,omitempty"`
	BISPropertyIndex     *float64 `json:"bisPropertyIndex,omitempty"`
	BISPeriod            string   `json:"bisPeriod,omitempty"`
	BISPropertyYoYPct    *float64 `json:"bisPropertyYoYPct,omitempty"`
}

// StatsSourceMeta describes a single dataset's official attribution and target year.
type StatsSourceMeta struct {
	Name string `json:"name"`
	Year string `json:"year"`
}

// MunicipalityStatsMeta describes the embedded datasets' freshness and provenance.
type MunicipalityStatsMeta struct {
	UpdatedAt          string                                `json:"updatedAt"`
	JapanCount         int                                   `json:"japanCount"`
	IntlCountriesCount int                                   `json:"intlCountriesCount"`
	IntlVs30Count      int                                   `json:"intlVs30Count"`
	Sources            map[string]map[string]StatsSourceMeta `json:"sources"`
}

type jpStatsBundle struct {
	Municipalities map[string]JapanMunicipalityStats `json:"municipalities"`
	Prefectures    map[string]JapanMunicipalityStats `json:"prefectures"`
}

type intlStatsBundle struct {
	Countries map[string]IntlCountryStats `json:"countries"`
	Vs30      map[string]float64          `json:"vs30"`
	Radiation map[string]float64          `json:"radiation"`
}

// NuclearFacility represents a nuclear power plant or fuel-cycle facility.
type NuclearFacility struct {
	ID         string  `json:"id"`
	Name       string  `json:"name"`
	NameEn     string  `json:"nameEn"`
	Country    string  `json:"country"`
	Latitude   float64 `json:"latitude"`
	Longitude  float64 `json:"longitude"`
	CapacityMW float64 `json:"capacityMw"`
	Category   string  `json:"category"` // "power_plant" | "fuel_cycle" | "research_prototype"
	Status     string  `json:"status"`   // "active_or_suspended" | "decommissioning" | "under_construction"
}

// DefenseFacility represents a published JSDF garrison/base or USFJ facility in Japan.
type DefenseFacility struct {
	ID        string  `json:"id"`
	Name      string  `json:"name"`
	NameEn    string  `json:"nameEn"`
	Branch    string  `json:"branch"` // "gsdf" | "msdf" | "asdf" | "usfj"
	Latitude  float64 `json:"latitude"`
	Longitude float64 `json:"longitude"`
}

var (
	statsLoadOnce     sync.Once
	jpStatsData       jpStatsBundle
	intlStatsData     intlStatsBundle
	statsMeta         MunicipalityStatsMeta
	nuclearFacilities []NuclearFacility
	defenseFacilities []DefenseFacility
)

func decodeGzipJSON(raw []byte, dst any) {
	if len(raw) == 0 {
		return
	}
	if gr, err := gzip.NewReader(bytes.NewReader(raw)); err == nil {
		if b, err := io.ReadAll(gr); err == nil {
			_ = json.Unmarshal(b, dst)
		}
		_ = gr.Close()
	}
}

func loadEmbeddedStats() {
	statsLoadOnce.Do(func() {
		decodeGzipJSON(embeddedStatsJPGz, &jpStatsData)
		decodeGzipJSON(embeddedStatsIntlGz, &intlStatsData)
		decodeGzipJSON(embeddedNuclearFacilitiesGz, &nuclearFacilities)
		decodeGzipJSON(embeddedDefenseFacilitiesGz, &defenseFacilities)
		if len(embeddedStatsMetaJSON) > 0 {
			_ = json.Unmarshal(embeddedStatsMetaJSON, &statsMeta)
		}
	})
}

// NuclearFacilities returns the embedded list of global nuclear power plants and Japanese nuclear facilities.
func NuclearFacilities() []NuclearFacility {
	loadEmbeddedStats()
	out := make([]NuclearFacility, len(nuclearFacilities))
	copy(out, nuclearFacilities)
	return out
}

// JapanDefenseFacilities returns the embedded list of JSDF garrisons/bases and major USFJ facilities in Japan.
func JapanDefenseFacilities() []DefenseFacility {
	loadEmbeddedStats()
	out := make([]DefenseFacility, len(defenseFacilities))
	copy(out, defenseFacilities)
	return out
}

// GetMunicipalityStatsMeta returns provenance and freshness metadata for the embedded datasets.
func GetMunicipalityStatsMeta() MunicipalityStatsMeta {
	loadEmbeddedStats()
	return statsMeta
}

func mergeJPStats(dst *JapanMunicipalityStats, src JapanMunicipalityStats) {
	if dst.Population == nil {
		dst.Population = src.Population
	}
	if dst.LocalTaxPerCapitaK == nil {
		dst.LocalTaxPerCapitaK = src.LocalTaxPerCapitaK
	}
	if dst.ClinicsPer10k == nil {
		dst.ClinicsPer10k = src.ClinicsPer10k
	}
	if dst.DisasterRecoveryPct == nil {
		dst.DisasterRecoveryPct = src.DisasterRecoveryPct
	}
	if dst.LocalTaxSharePct == nil {
		dst.LocalTaxSharePct = src.LocalTaxSharePct
	}
	if dst.ARV == nil {
		dst.ARV = src.ARV
	}
	if dst.AVS30 == nil {
		dst.AVS30 = src.AVS30
	}
	if dst.Terrain == "" {
		dst.Terrain = src.Terrain
	}
	if dst.Prob30YrI55 == nil {
		dst.Prob30YrI55 = src.Prob30YrI55
	}
	if dst.Prob30YrI60 == nil {
		dst.Prob30YrI60 = src.Prob30YrI60
	}
	if dst.Prob30YrI50 == nil {
		dst.Prob30YrI50 = src.Prob30YrI50
	}
	if dst.TrafficAccidents == nil {
		dst.TrafficAccidents = src.TrafficAccidents
	}
	if dst.TrafficFatalities == nil {
		dst.TrafficFatalities = src.TrafficFatalities
	}
	if dst.TrafficInjuries == nil {
		dst.TrafficInjuries = src.TrafficInjuries
	}
	if dst.TrafficPer10k == nil {
		dst.TrafficPer10k = src.TrafficPer10k
	}
	if dst.CrimePer100k == nil {
		dst.CrimePer100k = src.CrimePer100k
	}
	if dst.CrimeYear == nil {
		dst.CrimeYear = src.CrimeYear
	}
	if dst.LandPriceJpySqm == nil {
		dst.LandPriceJpySqm = src.LandPriceJpySqm
	}
	if dst.LandSampleCount == nil {
		dst.LandSampleCount = src.LandSampleCount
	}
	if dst.LandPriceYoYPct == nil {
		dst.LandPriceYoYPct = src.LandPriceYoYPct
	}
	if dst.CPIIndexExRent == nil {
		dst.CPIIndexExRent = src.CPIIndexExRent
	}
	if dst.CPIIndexTotal == nil {
		dst.CPIIndexTotal = src.CPIIndexTotal
	}
	if dst.CPIFoodIndex == nil {
		dst.CPIFoodIndex = src.CPIFoodIndex
	}
	if dst.CPIUtilityIndex == nil {
		dst.CPIUtilityIndex = src.CPIUtilityIndex
	}
	if dst.FiscalCapIndex == nil {
		dst.FiscalCapIndex = src.FiscalCapIndex
	}
	if dst.CurrentBalancePct == nil {
		dst.CurrentBalancePct = src.CurrentBalancePct
	}
	if dst.RealDebtServicePct == nil {
		dst.RealDebtServicePct = src.RealDebtServicePct
	}
	if dst.FutureBurdenPct == nil {
		dst.FutureBurdenPct = src.FutureBurdenPct
	}
	if dst.CareInsuranceMonthly == nil {
		dst.CareInsuranceMonthly = src.CareInsuranceMonthly
	}
	if dst.NHIStdIndex == nil {
		dst.NHIStdIndex = src.NHIStdIndex
	}
	if dst.NHIStdAmount == nil {
		dst.NHIStdAmount = src.NHIStdAmount
	}
	if dst.RadiationUSvH == nil {
		dst.RadiationUSvH = src.RadiationUSvH
	}
}

// ResolveJapanStats resolves domestic statistics with 3-tier JIS fallback:
// Municipality JIS -> Parent Designated City JIS -> Prefecture average (or nearest built-in municipality for custom points).
func ResolveJapanStats(m MunicipalityEntry) (JapanMunicipalityStats, string, bool) {
	loadEmbeddedStats()
	if m.Group != "japan" {
		return JapanMunicipalityStats{}, "", false
	}

	jis := strings.TrimSpace(m.JISCode)
	parentJIS := strings.TrimSpace(m.ParentJISCode)
	prefCode := strings.TrimSpace(m.PrefCode)
	granularity := "municipality"

	if jis == "" {
		// Custom/observed location inside Japan: snap to nearest built-in Japanese municipality within 40km
		best, ok := nearestJapanMunicipality(m.Latitude, m.Longitude, 40.0)
		if !ok {
			return JapanMunicipalityStats{}, "", false
		}
		jis = best.JISCode
		parentJIS = best.ParentJISCode
		prefCode = best.PrefCode
		granularity = "nearest"
	}

	var merged JapanMunicipalityStats
	found := false
	if s, ok := jpStatsData.Municipalities[jis]; ok {
		merged = s
		found = true
	}
	if parentJIS != "" {
		if ps, ok := jpStatsData.Municipalities[parentJIS]; ok {
			mergeJPStats(&merged, ps)
			found = true
		}
	}
	if prefCode == "" && len(jis) >= 2 {
		prefCode = jis[:2]
	}
	if prefCode != "" {
		if pfs, ok := jpStatsData.Prefectures[prefCode]; ok {
			mergeJPStats(&merged, pfs)
			found = true
		}
	}
	return merged, granularity, found
}

func nearestJapanMunicipality(lat, lon, maxKm float64) (MunicipalityEntry, bool) {
	all := BuiltinMunicipalities()
	bestDist := math.MaxFloat64
	var best MunicipalityEntry
	found := false
	for _, bm := range all {
		if bm.Group != "japan" || bm.JISCode == "" {
			continue
		}
		dLat := (bm.Latitude - lat) * 111.0
		dLon := (bm.Longitude - lon) * 111.0 * math.Cos(lat*math.Pi/180.0)
		d := math.Hypot(dLat, dLon)
		if d < bestDist && d <= maxKm {
			bestDist = d
			best = bm
			found = true
		}
	}
	return best, found
}

// ResolveIntlStats resolves international common-baseline country stats and USGS Vs30 for a municipality.
func ResolveIntlStats(m MunicipalityEntry) (IntlCountryStats, float64, bool) {
	loadEmbeddedStats()
	code := strings.TrimSpace(m.CountryCode)
	if code == "" {
		if m.Group == "japan" {
			code = "JPN"
		} else {
			code = countryEnToISO3Fallback(m.CountryEn)
		}
	}
	st, ok := intlStatsData.Countries[code]
	vs30 := intlStatsData.Vs30[m.ID]
	if vs30 == 0 && m.Group == "japan" {
		// Fall back to J-SHIS AVS30 if USGS pixel was coastal NoData
		if jp, _, jpOK := ResolveJapanStats(m); jpOK && jp.AVS30 != nil && *jp.AVS30 > 0 {
			vs30 = *jp.AVS30
		}
	}
	return st, vs30, ok || vs30 > 0
}

// ResolveIntlRadiation resolves ambient radiation dose rate (uSv/h) for international baseline comparison.
func ResolveIntlRadiation(m MunicipalityEntry) (float64, bool) {
	loadEmbeddedStats()
	if v, ok := intlStatsData.Radiation[m.ID]; ok && v > 0 {
		return v, true
	}
	if m.Group == "japan" {
		if jp, _, jpOK := ResolveJapanStats(m); jpOK && jp.RadiationUSvH != nil && *jp.RadiationUSvH > 0 {
			return *jp.RadiationUSvH, true
		}
	}
	return 0, false
}

func countryEnToISO3Fallback(c string) string {
	switch strings.ToLower(strings.TrimSpace(c)) {
	case "japan":
		return "JPN"
	case "usa", "united states":
		return "USA"
	case "uk", "united kingdom":
		return "GBR"
	case "france":
		return "FRA"
	case "germany":
		return "DEU"
	case "china":
		return "CHN"
	case "south korea", "korea":
		return "KOR"
	case "australia":
		return "AUS"
	case "canada":
		return "CAN"
	case "singapore":
		return "SGP"
	default:
		return ""
	}
}

// JSHISCacheRecord stores on-demand J-SHIS hazard lookup results for custom coordinates in bbolt.
type JSHISCacheRecord struct {
	Key         string    `json:"key"`
	ARV         float64   `json:"arv"`
	AVS30       float64   `json:"avs30"`
	Terrain     string    `json:"terrain,omitempty"`
	Prob30YrI55 float64   `json:"prob30YrI55"`
	UpdatedAt   time.Time `json:"updatedAt"`
}

// GetJSHISCache retrieves cached J-SHIS data for a rounded coordinate key.
func (s *Store) GetJSHISCache(key string) (JSHISCacheRecord, bool, error) {
	var out JSHISCacheRecord
	if s == nil || s.db == nil || key == "" {
		return out, false, nil
	}
	var found bool
	err := s.db.View(func(tx *bolt.Tx) error {
		b := tx.Bucket(bucketJSHISCache)
		if b == nil {
			return nil
		}
		raw := b.Get([]byte(key))
		if raw == nil {
			return nil
		}
		found = true
		return json.Unmarshal(raw, &out)
	})
	return out, found, err
}

// SaveJSHISCache persists on-demand J-SHIS hazard data in bbolt.
func (s *Store) SaveJSHISCache(rec JSHISCacheRecord) error {
	if s == nil || s.db == nil || rec.Key == "" {
		return nil
	}
	if rec.UpdatedAt.IsZero() {
		rec.UpdatedAt = time.Now().UTC()
	}
	raw, err := json.Marshal(rec)
	if err != nil {
		return err
	}
	return s.db.Update(func(tx *bolt.Tx) error {
		b := tx.Bucket(bucketJSHISCache)
		if b == nil {
			return nil
		}
		return b.Put([]byte(rec.Key), raw)
	})
}
