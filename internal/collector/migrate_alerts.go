package collector

import (
	"strconv"
	"strings"

	"github.com/twsnmp/twearth/internal/store"
)

const alertMigrationKeyV2 = "alert_classification_v2"

// migrateAlertsIfNeeded repairs legacy misclassified JMA extra entries (e.g. advisories and
// cancellations tagged as critical) and backfills BaseSeverity / distance-adjusted Severity on
// stored events once per database.
func (m *Manager) migrateAlertsIfNeeded() {
	if m == nil || m.store == nil {
		return
	}
	if val, ok, err := m.store.GetMetaValue(alertMigrationKeyV2); err == nil && ok && val == "1" {
		return
	}

	cfg, err := m.store.GetConfig()
	if err != nil {
		cfg = store.DefaultConfig()
	}

	_ = m.store.RewriteDisasters("jma_extra", func(rec store.DisasterRecord) (store.DisasterRecord, bool, bool) {
		cat, sev, alertLvl, keep := classifyJmaExtraEntry(rec.Title, rec.Detail)
		if !keep {
			return rec, false, false
		}
		lat, lon := lookupJmaOfficeCoord(rec.AreaName, rec.Title+" "+rec.Detail)
		changed := rec.Category != cat ||
			rec.Severity != sev ||
			rec.AlertLevel != alertLvl ||
			rec.Latitude != lat ||
			rec.Longitude != lon
		if changed {
			rec.Category = cat
			rec.Severity = sev
			rec.AlertLevel = alertLvl
			rec.Latitude = lat
			rec.Longitude = lon
		}
		return rec, changed, true
	})

	_ = m.store.RewriteEvents(func(ev store.EventRecord) (store.EventRecord, bool, bool) {
		switch {
		case strings.HasPrefix(ev.ID, "dis-jma_extra-"):
			_, baseSev, _, keep := classifyJmaExtraEntry(ev.Title, ev.Detail)
			if !keep {
				return ev, false, false
			}
			lat, lon := lookupJmaOfficeCoord("", ev.Title+" "+ev.Detail)
			effSev, _, _ := AdjustSeverityByDistance(baseSev, AlertSeverityMeta{
				Source:    "jma_extra",
				Category:  "disaster",
				Latitude:  lat,
				Longitude: lon,
			}, cfg)
			if effSev == "info" {
				return ev, false, false
			}
			changed := ev.BaseSeverity != baseSev || ev.Severity != effSev || ev.Latitude != lat || ev.Longitude != lon
			ev.BaseSeverity = baseSev
			ev.Severity = effSev
			ev.Latitude = lat
			ev.Longitude = lon
			return ev, changed, true

		case strings.HasPrefix(ev.ID, "dis-mlit_river-"):
			baseSev := ev.BaseSeverity
			if baseSev == "" {
				baseSev = normalizeSeverity(ev.Severity)
			}
			effSev, _, _ := AdjustSeverityByDistance(baseSev, AlertSeverityMeta{
				Source:    "mlit_river",
				Category:  "disaster",
				Latitude:  ev.Latitude,
				Longitude: ev.Longitude,
			}, cfg)
			if effSev == "info" {
				return ev, false, false
			}
			changed := ev.BaseSeverity != baseSev || ev.Severity != effSev
			ev.BaseSeverity = baseSev
			ev.Severity = effSev
			return ev, changed, true

		case strings.Contains(strings.ToUpper(ev.Type), "QUAKE"):
			q := quakeFromEventRecord(ev)
			baseSev := classifyQuakeSeverity(q, cfg.QuakeMinIntensity)
			effSev, _, _ := AdjustQuakeSeverityByDistance(baseSev, q, cfg)
			changed := ev.BaseSeverity != baseSev || ev.Severity != effSev
			ev.BaseSeverity = baseSev
			ev.Severity = effSev
			return ev, changed, true

		default:
			baseSev := ev.BaseSeverity
			if baseSev == "" {
				baseSev = normalizeSeverity(ev.Severity)
			}
			cat := eventTypeToCategory(ev.Type)
			effSev, _, _ := AdjustSeverityByDistance(baseSev, AlertSeverityMeta{
				Category:  cat,
				Latitude:  ev.Latitude,
				Longitude: ev.Longitude,
			}, cfg)
			changed := ev.BaseSeverity != baseSev || ev.Severity != effSev
			ev.BaseSeverity = baseSev
			ev.Severity = effSev
			return ev, changed, true
		}
	})

	_ = m.store.SetMetaValue(alertMigrationKeyV2, "1")
}

func quakeFromEventRecord(ev store.EventRecord) QuakeEvent {
	p := ev.Params
	q := QuakeEvent{
		ID:         ev.ID,
		Title:      ev.Title,
		Hypocenter: ev.Detail,
		Latitude:   ev.Latitude,
		Longitude:  ev.Longitude,
		OccurredAt: ev.Timestamp,
	}
	if p != nil {
		q.Source = p["source"]
		q.MaxScale = p["maxScale"]
		q.Tsunami = p["tsunami"]
		if mag, err := strconv.ParseFloat(p["magnitude"], 64); err == nil {
			q.Magnitude = mag
		}
		if code, err := strconv.Atoi(p["code"]); err == nil {
			q.Code = code
		}
	}
	if q.Code == 0 {
		switch ev.TitleKey {
		case "event.tsunami.title", "event.tsunamiMajor.title", "event.tsunamiWarning.title", "event.tsunamiWatch.title":
			q.Code = 552
		case "event.eew.title":
			q.Code = 556
		default:
			q.Code = 551
		}
	}
	if q.Source == "" {
		if q.MaxScale != "" && q.MaxScale != "-" {
			q.Source = "p2pquake"
		} else if strings.HasPrefix(ev.ID, "usgs-") {
			q.Source = "usgs"
		} else {
			q.Source = "p2pquake"
		}
	}
	return q
}

func eventTypeToCategory(evType string) string {
	up := strings.ToUpper(evType)
	switch {
	case strings.Contains(up, "SPACE"):
		return "space"
	case strings.Contains(up, "LIGHTNING"):
		return "lightning"
	case strings.Contains(up, "PRESSURE"):
		return "pressure"
	case strings.Contains(up, "PRECIP"):
		return "precip"
	case strings.Contains(up, "VOLCANO"):
		return "volcano"
	case strings.Contains(up, "DISASTER"):
		return "disaster"
	default:
		return "other"
	}
}

const alertAmedasI18nKey = "alert_amedas_i18n_v1"

// backfillAmedasAlertI18n populates TitleKey, DetailKey, AreaNameEn, and Params.stationEn
// on previously persisted mlit_river alerts once the AMeDAS station master table is loaded.
func (m *Manager) backfillAmedasAlertI18n() {
	if m == nil || m.store == nil || m.mlitRiver == nil || !m.mlitRiver.HasStations() {
		return
	}
	if val, ok, err := m.store.GetMetaValue(alertAmedasI18nKey); err == nil && ok && val == "1" {
		return
	}

	resolveEn := func(stationID, stationName string) string {
		if en := m.mlitRiver.LookupStationEnByID(stationID); en != "" {
			return en
		}
		return m.mlitRiver.LookupStationEn(stationName)
	}

	var disChanged bool
	_ = m.store.RewriteDisasters("mlit_river", func(rec store.DisasterRecord) (store.DisasterRecord, bool, bool) {
		if rec.TitleKey != "" && rec.Params["stationEn"] != "" && rec.AreaNameEn != "" {
			return rec, false, true
		}
		station, rain1h, rain24h, titleKey := parseLegacyAmedasAlert(rec.Title, rec.Detail, rec.AreaName, rec.Severity)
		stationID := extractAmedasStationIDFromRecordID(rec.ID)
		stationEn := resolveEn(stationID, station)
		if stationEn == "" {
			return rec, false, true
		}
		rec.TitleKey = titleKey
		rec.DetailKey = "event.amedasRain.detail"
		rec.AreaNameEn = stationEn
		if rec.Params == nil {
			rec.Params = make(map[string]string)
		}
		rec.Params["station"] = station
		rec.Params["stationEn"] = stationEn
		if rain1h != "" {
			rec.Params["rain1h"] = rain1h
		}
		if rain24h != "" {
			rec.Params["rain24h"] = rain24h
		}
		disChanged = true
		return rec, true, true
	})

	_ = m.store.RewriteEvents(func(ev store.EventRecord) (store.EventRecord, bool, bool) {
		if !strings.HasPrefix(ev.ID, "dis-mlit_river-") {
			return ev, false, true
		}
		if ev.TitleKey != "" && ev.Params["stationEn"] != "" {
			return ev, false, true
		}
		station, rain1h, rain24h, titleKey := parseLegacyAmedasAlert(ev.Title, ev.Detail, "", ev.BaseSeverity)
		stationID := extractAmedasStationIDFromRecordID(strings.TrimPrefix(ev.ID, "dis-mlit_river-"))
		stationEn := resolveEn(stationID, station)
		if stationEn == "" {
			return ev, false, true
		}
		ev.TitleKey = titleKey
		ev.DetailKey = "event.amedasRain.detail"
		if ev.Params == nil {
			ev.Params = make(map[string]string)
		}
		ev.Params["station"] = station
		ev.Params["stationEn"] = stationEn
		if rain1h != "" {
			ev.Params["rain1h"] = rain1h
		}
		if rain24h != "" {
			ev.Params["rain24h"] = rain24h
		}
		return ev, true, true
	})

	if disChanged {
		if recent, err := m.store.ListRecentDisasters(200, false); err == nil {
			m.mu.Lock()
			m.lastDisasters = recent
			m.mu.Unlock()
			m.emit("twearth:disasters-updated", recent)
		}
	}
	_ = m.store.SetMetaValue(alertAmedasI18nKey, "1")
}

func extractAmedasStationIDFromRecordID(id string) string {
	// Format: amedas-<stationID>-<YYYYMMDDHH>
	if !strings.HasPrefix(id, "amedas-") {
		return ""
	}
	rest := strings.TrimPrefix(id, "amedas-")
	if idx := strings.IndexByte(rest, '-'); idx > 0 {
		return rest[:idx]
	}
	return ""
}

func parseLegacyAmedasAlert(title, detail, areaName, severity string) (station, rain1h, rain24h, titleKey string) {
	station = strings.TrimSpace(areaName)
	if idx := strings.Index(title, ":"); idx > 0 {
		if station == "" {
			station = strings.TrimSpace(title[:idx])
		}
		after := strings.TrimSpace(title[idx+1:])
		if mmIdx := strings.Index(after, "mm/h"); mmIdx > 0 {
			rain1h = strings.TrimSpace(after[:mmIdx])
		}
	}
	if strings.Contains(title, "非常に激しい雨") || strings.Contains(title, "氾濫・土砂危険") || severity == "critical" {
		titleKey = "event.amedasRain.dangerTitle"
	} else {
		titleKey = "event.amedasRain.warningTitle"
	}
	// Detail format: "1時間降水量 0.0 mm / 24時間降水量 284.0 mm"
	if parts := strings.Split(detail, "/"); len(parts) == 2 {
		p1 := strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(parts[0]), "1時間降水量"))
		p1 = strings.TrimSpace(strings.TrimSuffix(p1, "mm"))
		p2 := strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(parts[1]), "24時間降水量"))
		p2 = strings.TrimSpace(strings.TrimSuffix(p2, "mm"))
		if rain1h == "" {
			rain1h = p1
		}
		rain24h = p2
	}
	return station, rain1h, rain24h, titleKey
}
