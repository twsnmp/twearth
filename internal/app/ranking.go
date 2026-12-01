package app

import (
	"fmt"
	"time"

	"github.com/twsnmp/twearth/internal/analysis"
	"github.com/twsnmp/twearth/internal/platform"
	"github.com/twsnmp/twearth/internal/store"
)

// RankingHeatmapSnapshot stores an immutable snapshot of ranking results and config for a heatmap window.
type RankingHeatmapSnapshot struct {
	ID        string                       `json:"id"`
	Label     string                       `json:"label,omitempty"`
	Config    analysis.RankingConfig       `json:"config"`
	Items     []analysis.RankingResultItem `json:"items"`
	CreatedAt time.Time                    `json:"createdAt"`
}

// RankingHeatmapSyncViewEvent is emitted when a heatmap window syncs its map viewport to peer heatmap windows.
type RankingHeatmapSyncViewEvent struct {
	SourceWinID string  `json:"sourceWinId"`
	Lat         float64 `json:"lat"`
	Lon         float64 `json:"lon"`
	Zoom        float64 `json:"zoom"`
}

// GetMunicipalityRankingCatalog returns available ranking factors, regions, prefectures, and custom municipalities.
func (s *AppService) GetMunicipalityRankingCatalog() (analysis.RankingCatalog, error) {
	if platform.GetInfo().IsMobile {
		return analysis.RankingCatalog{}, fmt.Errorf("municipality ranking is only supported on desktop")
	}
	return analysis.BuildRankingCatalog(s.store), nil
}

// StartMunicipalityRanking starts a new municipality safety & livability ranking analysis job.
func (s *AppService) StartMunicipalityRanking(cfg analysis.RankingConfig) error {
	if platform.GetInfo().IsMobile {
		return fmt.Errorf("municipality ranking is only supported on desktop")
	}
	if s.ranking == nil {
		return fmt.Errorf("ranking manager is not initialized")
	}
	return s.ranking.Start(cfg)
}

// PauseMunicipalityRanking pauses the active municipality ranking job and saves its cursor.
func (s *AppService) PauseMunicipalityRanking() error {
	if platform.GetInfo().IsMobile || s.ranking == nil {
		return nil
	}
	return s.ranking.Pause()
}

// ResumeMunicipalityRanking resumes a paused or interrupted municipality ranking job.
func (s *AppService) ResumeMunicipalityRanking() error {
	if platform.GetInfo().IsMobile {
		return fmt.Errorf("municipality ranking is only supported on desktop")
	}
	if s.ranking == nil {
		return fmt.Errorf("ranking manager is not initialized")
	}
	return s.ranking.Resume()
}

// GetMunicipalityRankingStatus returns the current municipality ranking progress and config.
func (s *AppService) GetMunicipalityRankingStatus() (analysis.RankingProgress, error) {
	if platform.GetInfo().IsMobile {
		return analysis.RankingProgress{}, fmt.Errorf("municipality ranking is only supported on desktop")
	}
	if s.ranking == nil {
		return analysis.RankingProgress{}, fmt.Errorf("ranking manager is not initialized")
	}
	return s.ranking.Status(), nil
}

// ListMunicipalityRankingResults returns all cached municipality ranking results sorted by total score descending.
func (s *AppService) ListMunicipalityRankingResults() ([]analysis.RankingResultItem, error) {
	if platform.GetInfo().IsMobile || s.ranking == nil {
		return nil, nil
	}
	return s.ranking.ListResults()
}

// ClearMunicipalityRankingCache clears cached ranking results (and optionally climate cache).
func (s *AppService) ClearMunicipalityRankingCache(clearClimate bool) error {
	if platform.GetInfo().IsMobile || s.ranking == nil {
		return nil
	}
	return s.ranking.ClearCache(clearClimate)
}

// AddCustomMunicipality registers a custom municipality/city into the ranking catalog.
func (s *AppService) AddCustomMunicipality(entry store.MunicipalityEntry) (store.MunicipalityEntry, error) {
	if s.store == nil {
		return entry, fmt.Errorf("store is not initialized")
	}
	return s.store.SaveCustomMunicipality(entry)
}

// RemoveCustomMunicipality deletes a user-registered custom municipality from the ranking catalog.
func (s *AppService) RemoveCustomMunicipality(id string) error {
	if s.store == nil {
		return nil
	}
	return s.store.DeleteCustomMunicipality(id)
}

// ShutdownMunicipalityRanking pauses any active ranking worker cleanly during app shutdown.
func (s *AppService) ShutdownMunicipalityRanking() {
	if s.ranking != nil {
		s.ranking.Shutdown()
	}
}

// CreateRankingHeatmapSnapshot saves a snapshot of the current ranking results and config for a separate heatmap window.
func (s *AppService) CreateRankingHeatmapSnapshot(label string) (string, error) {
	if platform.GetInfo().IsMobile {
		return "", fmt.Errorf("municipality ranking is only supported on desktop")
	}
	if s.ranking == nil {
		return "", fmt.Errorf("ranking manager is not initialized")
	}
	items, err := s.ranking.ListResults()
	if err != nil {
		return "", err
	}
	if len(items) == 0 {
		return "", fmt.Errorf("no ranking results available")
	}
	prog := s.ranking.Status()

	s.rankingSnapshotMu.Lock()
	s.rankingSnapshotSeq++
	id := fmt.Sprintf("rhm-%d", s.rankingSnapshotSeq)
	if s.rankingSnapshots == nil {
		s.rankingSnapshots = make(map[string]RankingHeatmapSnapshot)
	}
	s.rankingSnapshots[id] = RankingHeatmapSnapshot{
		ID:        id,
		Label:     label,
		Config:    prog.Config,
		Items:     items,
		CreatedAt: time.Now().UTC(),
	}
	s.rankingSnapshotMu.Unlock()
	return id, nil
}

// GetRankingHeatmapSnapshot returns a previously created ranking heatmap snapshot by ID.
func (s *AppService) GetRankingHeatmapSnapshot(id string) (RankingHeatmapSnapshot, error) {
	if id == "" {
		return RankingHeatmapSnapshot{}, fmt.Errorf("snapshot id is required")
	}
	s.rankingSnapshotMu.RLock()
	snap, ok := s.rankingSnapshots[id]
	s.rankingSnapshotMu.RUnlock()
	if !ok {
		return RankingHeatmapSnapshot{}, fmt.Errorf("ranking heatmap snapshot not found: %s", id)
	}
	return snap, nil
}

// SyncRankingHeatmapView broadcasts map viewport coordinates to other open ranking heatmap windows.
func (s *AppService) SyncRankingHeatmapView(sourceWinID string, lat, lon, zoom float64) {
	if s.app == nil {
		return
	}
	s.app.Event.Emit("twearth:ranking-heatmap-sync-view", RankingHeatmapSyncViewEvent{
		SourceWinID: sourceWinID,
		Lat:         lat,
		Lon:         lon,
		Zoom:        zoom,
	})
}
