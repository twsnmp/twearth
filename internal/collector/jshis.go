package collector

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"time"

	"github.com/twsnmp/twearth/internal/store"
)

// JSHISClient fetches surface ground amplification (ARV/AVS30) and 30-year seismic hazard
// on demand for user-added custom coordinates inside Japan, caching results in bbolt.
type JSHISClient struct {
	Client  *http.Client
	Limiter *RateLimiter
	Cache   *HTTPCache
	Store   *store.Store
}

// NewJSHISClient creates a JSHISClient with polite rate limiting and bbolt caching.
func NewJSHISClient(rl *RateLimiter, cache *HTTPCache, st *store.Store) *JSHISClient {
	return &JSHISClient{
		Client:  newHTTPClient(15 * time.Second),
		Limiter: rl,
		Cache:   cache,
		Store:   st,
	}
}

type jshisGeoJSON struct {
	Features []struct {
		Properties map[string]any `json:"properties"`
	} `json:"features"`
}

// Lookup fetches or returns cached J-SHIS ground and 30-year seismic probability metrics for (lat, lon).
func (c *JSHISClient) Lookup(ctx context.Context, lat, lon float64) (store.JSHISCacheRecord, bool) {
	key := fmt.Sprintf("%.4f,%.4f", lat, lon)
	if c.Store != nil {
		if cached, ok, err := c.Store.GetJSHISCache(key); err == nil && ok {
			return cached, true
		}
	}

	rec := store.JSHISCacheRecord{Key: key, UpdatedAt: time.Now().UTC()}
	gotAny := false

	sstrctURL := fmt.Sprintf("https://www.j-shis.bosai.go.jp/map/api/sstrct/V4/meshinfo.geojson?position=%.5f,%.5f&epsg=4326", lon, lat)
	if raw, _, err := fetchBytesConditional(ctx, c.Client, c.Limiter, ProviderJSHIS, c.Cache, sstrctURL); err == nil {
		var gj jshisGeoJSON
		if json.Unmarshal(raw, &gj) == nil && len(gj.Features) > 0 {
			props := gj.Features[0].Properties
			if v, ok := propFloat(props, "ARV"); ok {
				rec.ARV = v
				gotAny = true
			}
			if v, ok := propFloat(props, "AVS"); ok {
				rec.AVS30 = v
				gotAny = true
			}
			if t := propString(props, "JNAME"); t != "" {
				rec.Terrain = t
			}
		}
	}

	pshmURL := fmt.Sprintf("https://www.j-shis.bosai.go.jp/map/api/pshm/Y2023/AVR/TTL_MTTL/meshinfo.geojson?position=%.5f,%.5f&epsg=4326", lon, lat)
	if raw, _, err := fetchBytesConditional(ctx, c.Client, c.Limiter, ProviderJSHIS, c.Cache, pshmURL); err == nil {
		var gj jshisGeoJSON
		if json.Unmarshal(raw, &gj) == nil && len(gj.Features) > 0 {
			props := gj.Features[0].Properties
			if v, ok := propFloat(props, "T30_I55_PS"); ok {
				rec.Prob30YrI55 = v
				gotAny = true
			}
		}
	}

	if gotAny && c.Store != nil {
		_ = c.Store.SaveJSHISCache(rec)
	}
	return rec, gotAny
}

func propFloat(m map[string]any, key string) (float64, bool) {
	v, ok := m[key]
	if !ok || v == nil {
		return 0, false
	}
	switch n := v.(type) {
	case float64:
		return n, true
	case int:
		return float64(n), true
	case string:
		var f float64
		if _, err := fmt.Sscanf(n, "%f", &f); err == nil {
			return f, true
		}
	}
	return 0, false
}
