<script lang="ts">
  import { onMount } from "svelte";
  import * as maplibregl from "maplibre-gl";
  import "maplibre-gl/dist/maplibre-gl.css";
  import { Events } from "@wailsio/runtime";
  import * as AppService from "../../../bindings/github.com/twsnmp/twearth/internal/app/appservice";
  import type {
    RankingHeatmapSnapshot,
  } from "../../../bindings/github.com/twsnmp/twearth/internal/app/models";
  import type { RankingResultItem } from "../../../bindings/github.com/twsnmp/twearth/internal/analysis/models";

  interface SyncViewPayload {
    sourceWinId: string;
    lat: number;
    lon: number;
    zoom: number;
  }
  import {
    appState,
    getWindowId,
    getWindowInitialParams,
  } from "../stores/appState.svelte";
  import { i18nState, t } from "../i18n/index.svelte";
  import { buildRadarGeometry, CANONICAL_FACTOR_ORDER, scoreTierClass } from "../rankingRadar";

  let mapEl: HTMLDivElement;
  let map: maplibregl.Map | null = null;
  let mapLoaded = $state(false);
  let snapshot = $state<RankingHeatmapSnapshot | null>(null);
  let loading = $state(true);
  let errorMsg = $state("");

  let selectedMetric = $state("total");
  let minScore = $state(0);
  let topLimit = $state(0); // 0 = all
  let basemap = $state<"osm" | "gsi">("gsi");
  let syncView = $state(true);
  let suppressSync = false;

  const winId = getWindowId();
  const initial = getWindowInitialParams();

  function escapeHtml(str: string): string {
    return str.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch] ?? ch));
  }

  function factorLabel(factorId: string): string {
    const key = `ranking.factors.${factorId}`;
    const translated = t(key);
    return translated === key ? factorId : translated;
  }

  function buildPopupRadarSvg(item: RankingResultItem): string {
    const scores = item.factorScores;
    if (!scores) return "";

    const orderedIds = [
      ...CANONICAL_FACTOR_ORDER.filter((id) => scores[id]?.applicable),
      ...Object.keys(scores)
        .filter((id) => !(CANONICAL_FACTOR_ORDER as readonly string[]).includes(id) && scores[id]?.applicable)
        .sort(),
    ];

    const radar = buildRadarGeometry(
      orderedIds.map((id) => ({
        id,
        label: factorLabel(id),
        score: scores[id]?.score ?? 0,
      })),
      { cx: 115, cy: 96, maxR: 60, labelR: 78 }
    );
    if (!radar) return "";

    const titleText = escapeHtml(`${muniDisplayName(item)} — ${t("ranking.colBreakdown")}`);
    const ringsHtml = radar.rings
      .map((ring) => `<polygon class="rhm-radar-ring" points="${ring.points}"></polygon>`)
      .join("");
    const axesHtml = radar.axes
      .map(
        (axis) =>
          `<line class="rhm-radar-axis" x1="${radar.cx}" y1="${radar.cy}" x2="${axis.axisX.toFixed(1)}" y2="${axis.axisY.toFixed(1)}"></line>`
      )
      .join("");
    const nodesHtml = radar.axes
      .map((axis) => {
        const tip = escapeHtml(`${axis.abbr} ${axis.label}: ${axis.score.toFixed(1)}`);
        const cls = scoreTierClass(axis.score);
        return `<g class="rhm-radar-node">
          <title>${tip}</title>
          <circle class="rhm-radar-dot ${cls}" cx="${axis.x.toFixed(1)}" cy="${axis.y.toFixed(1)}" r="3"></circle>
          <text class="rhm-radar-label" x="${axis.lx.toFixed(1)}" y="${axis.ly.toFixed(1)}" text-anchor="${axis.textAnchor}" dominant-baseline="central">${escapeHtml(axis.abbr)}</text>
        </g>`;
      })
      .join("");

    const legendHtml = radar.axes
      .map((axis) => {
        const cls = scoreTierClass(axis.score);
        return `<div class="rhm-leg-item" title="${escapeHtml(`${axis.abbr}: ${axis.label} (${axis.score.toFixed(1)})`)}">
          <span class="rhm-leg-tag">${escapeHtml(axis.abbr)}</span>
          <span class="rhm-leg-name">${escapeHtml(axis.label)}</span>
          <span class="rhm-leg-score ${cls}">${axis.score.toFixed(0)}</span>
        </div>`;
      })
      .join("");

    return `<svg class="rhm-radar-svg" viewBox="0 0 230 192" role="img" aria-label="${titleText}">
      <title>${titleText}</title>
      ${ringsHtml}
      ${axesHtml}
      <polygon class="rhm-radar-area" points="${radar.polygonPoints}"></polygon>
      ${nodesHtml}
    </svg>
    <div class="rhm-radar-legend">${legendHtml}</div>`;
  }

  function muniDisplayName(item: RankingResultItem): string {
    const m = item.municipality;
    if (i18nState.lang === "en") {
      const name = m.nameEn || m.name;
      const pref = m.prefectureEn || m.prefecture;
      return pref ? `${name}, ${pref}` : name;
    }
    return m.prefecture ? `${m.prefecture} ${m.name}` : m.name;
  }

  function itemMetricScore(item: RankingResultItem, metric: string): number {
    if (metric === "total") return item.totalScore ?? 0;
    return item.factorScores?.[metric]?.score ?? 0;
  }

  const availableFactors = $derived.by(() => {
    const first = snapshot?.items?.[0];
    if (!first?.factorScores) return [] as string[];
    return Object.keys(first.factorScores).sort();
  });

  const filteredPoints = $derived.by(() => {
    if (!snapshot?.items) return [] as Array<{ item: RankingResultItem; score: number }>;
    const list = snapshot.items
      .filter((it) => Number.isFinite(it.municipality?.latitude) && Number.isFinite(it.municipality?.longitude))
      .map((item) => ({ item, score: itemMetricScore(item, selectedMetric) }))
      .filter((entry) => entry.score >= minScore)
      .sort((a, b) => b.score - a.score);
    if (topLimit > 0 && list.length > topLimit) {
      return list.slice(0, topLimit);
    }
    return list;
  });

  const statsSummary = $derived.by(() => {
    const pts = filteredPoints;
    if (pts.length === 0) return { count: 0, avg: 0, max: 0 };
    let sum = 0;
    let max = -Infinity;
    for (const p of pts) {
      sum += p.score;
      if (p.score > max) max = p.score;
    }
    return {
      count: pts.length,
      avg: sum / pts.length,
      max,
    };
  });

  function rangeLabel(rk: string): string {
    switch (rk) {
      case "1y":
        return t("ranking.heatmap.range1y");
      case "3y":
        return t("ranking.heatmap.range3y");
      case "5y":
        return t("ranking.heatmap.range5y");
      case "10y":
        return t("ranking.heatmap.range10y");
      case "all":
        return t("ranking.heatmap.rangeAll");
      default:
        return rk;
    }
  }

  function regionLabel(reg: string): string {
    const key = `ranking.regions.${reg}`;
    const translated = t(key);
    return translated === key ? reg : translated;
  }

  const configSummary = $derived.by(() => {
    if (!snapshot?.config) return "";
    const cfg = snapshot.config;
    const scopeMap: Record<string, string> = {
      japan_all: t("ranking.scopeJapanAll"),
      japan_region: cfg.region && cfg.region !== "all" ? regionLabel(cfg.region) : t("ranking.scopeJapanRegion"),
      japan_pref: cfg.prefecture || t("ranking.scopeJapanPref"),
      global: cfg.region && cfg.region !== "all" ? regionLabel(cfg.region) : t("ranking.scopeGlobal"),
      custom: t("ranking.scopeCustom"),
      all: t("ranking.scopeAll"),
    };
    const scopeText = scopeMap[cfg.scope] ?? cfg.scope;
    const topWeights = Object.entries(cfg.weights ?? {})
      .filter((entry): entry is [string, number] => typeof entry[1] === "number" && entry[1] > 0)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 3)
      .map(([k, w]) => `${factorLabel(k)}:${Math.round(w)}`)
      .join(" ");
    const base = `${scopeText} · ${rangeLabel(cfg.rangeKey)}`;
    return topWeights ? `${base} · ${topWeights}` : base;
  });

  $effect(() => {
    const label = snapshot?.label?.trim();
    if (label) {
      appState.windowSubtitle = label;
    } else if (configSummary) {
      appState.windowSubtitle = configSummary;
    }
  });

  function syncMapData() {
    if (!map) return;
    const src = map.getSource("ranking-heatmap-src") as maplibregl.GeoJSONSource | undefined;
    if (!src) return;
    const features = filteredPoints.map(({ item, score }) => ({
      type: "Feature" as const,
      properties: {
        id: item.municipality.id,
        name: muniDisplayName(item),
        rank: item.rank,
        score: Number(score.toFixed(2)),
        totalScore: Number((item.totalScore ?? 0).toFixed(2)),
      },
      geometry: {
        type: "Point" as const,
        coordinates: [item.municipality.longitude, item.municipality.latitude] as [number, number],
      },
    }));
    src.setData({ type: "FeatureCollection", features });
  }

  function syncBasemap() {
    if (!map) return;
    if (map.getLayer("osm-layer")) {
      map.setLayoutProperty("osm-layer", "visibility", basemap === "osm" ? "visible" : "none");
    }
    if (map.getLayer("gsi-layer")) {
      map.setLayoutProperty("gsi-layer", "visibility", basemap === "gsi" ? "visible" : "none");
    }
  }

  function fitToSnapshot(items: RankingResultItem[]) {
    if (!map || items.length === 0) return;
    let minLon = Infinity;
    let maxLon = -Infinity;
    let minLat = Infinity;
    let maxLat = -Infinity;
    for (const it of items) {
      const lat = it.municipality?.latitude;
      const lon = it.municipality?.longitude;
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      if (lon < minLon) minLon = lon;
      if (lon > maxLon) maxLon = lon;
      if (lat < minLat) minLat = lat;
      if (lat > maxLat) maxLat = lat;
    }
    if (!Number.isFinite(minLon)) return;
    if (Math.abs(maxLon - minLon) < 0.05 && Math.abs(maxLat - minLat) < 0.05) {
      suppressSync = true;
      map.jumpTo({ center: [minLon, minLat], zoom: 9 });
      suppressSync = false;
      return;
    }
    suppressSync = true;
    map.fitBounds(
      [
        [minLon, minLat],
        [maxLon, maxLat],
      ],
      { padding: 48, maxZoom: 10, duration: 0 }
    );
    suppressSync = false;
  }

  $effect(() => {
    void filteredPoints;
    void mapLoaded;
    syncMapData();
  });

  $effect(() => {
    void basemap;
    void mapLoaded;
    syncBasemap();
  });

  onMount(() => {
    let disposed = false;
    let offSync: (() => void) | undefined;

    map = new maplibregl.Map({
      container: mapEl,
      center: [137.5, 36.5],
      zoom: 4.8,
      attributionControl: false,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: [`${window.location.origin}/api/tiles/osm/{z}/{x}/{y}.png`],
            tileSize: 256,
            maxzoom: 19,
          },
          gsi: {
            type: "raster",
            tiles: ["https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png"],
            tileSize: 256,
            maxzoom: 18,
          },
          "ranking-heatmap-src": {
            type: "geojson",
            data: { type: "FeatureCollection", features: [] },
          },
        },
        layers: [
          {
            id: "osm-layer",
            type: "raster",
            source: "osm",
            layout: { visibility: basemap === "osm" ? "visible" : "none" },
          },
          {
            id: "gsi-layer",
            type: "raster",
            source: "gsi",
            layout: { visibility: basemap === "gsi" ? "visible" : "none" },
          },
          {
            id: "ranking-heatmap",
            type: "heatmap",
            source: "ranking-heatmap-src",
            paint: {
              "heatmap-weight": [
                "interpolate",
                ["linear"],
                ["get", "score"],
                0, 0,
                45, 0.08,
                65, 0.35,
                80, 0.72,
                100, 1,
              ],
              "heatmap-intensity": [
                "interpolate",
                ["linear"],
                ["zoom"],
                3, 0.85,
                6, 1.25,
                9, 1.7,
                11, 2.0,
              ],
              "heatmap-radius": [
                "interpolate",
                ["linear"],
                ["zoom"],
                3, 14,
                5, 22,
                7, 30,
                10, 42,
              ],
              "heatmap-color": [
                "interpolate",
                ["linear"],
                ["heatmap-density"],
                0, "rgba(0, 0, 0, 0)",
                0.15, "rgba(56, 189, 248, 0.42)",
                0.35, "rgba(34, 197, 94, 0.65)",
                0.6, "rgba(250, 204, 21, 0.82)",
                0.82, "rgba(249, 115, 22, 0.92)",
                1, "rgba(239, 68, 68, 0.98)",
              ],
              "heatmap-opacity": [
                "interpolate",
                ["linear"],
                ["zoom"],
                7, 0.9,
                10, 0.5,
                12, 0.2,
              ],
            },
          },
          {
            id: "ranking-points",
            type: "circle",
            source: "ranking-heatmap-src",
            paint: {
              "circle-radius": [
                "interpolate",
                ["linear"],
                ["zoom"],
                4, 3.2,
                7, 5,
                10, 8,
              ],
              "circle-color": [
                "interpolate",
                ["linear"],
                ["get", "score"],
                0, "#475569",
                45, "#38bdf8",
                65, "#22c55e",
                80, "#facc15",
                92, "#ef4444",
              ],
              "circle-opacity": [
                "interpolate",
                ["linear"],
                ["zoom"],
                4.5, 0.45,
                7, 0.75,
                9, 0.92,
              ],
              "circle-stroke-width": [
                "interpolate",
                ["linear"],
                ["zoom"],
                6, 0.5,
                9, 1.5,
              ],
              "circle-stroke-color": "#06070f",
            },
          },
        ],
      },
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

    const onReady = () => {
      if (!map || disposed || mapLoaded) return;
      mapLoaded = true;
      syncBasemap();
      if (snapshot?.items) {
        fitToSnapshot(snapshot.items);
        syncMapData();
      }
    };

    map.on("error", (e) => {
      const msg = e?.error?.message ?? "";
      if (msg && !msg.includes("tile") && !msg.includes("Failed to fetch")) {
        errorMsg = `Map error: ${msg}`;
      }
    });

    map.on("style.load", onReady);
    map.on("load", onReady);
    if (map.isStyleLoaded()) {
      onReady();
    }

    map.on("mouseenter", "ranking-points", () => {
      if (map) map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "ranking-points", () => {
      if (map) map.getCanvas().style.cursor = "";
    });

    map.on("click", "ranking-points", (e) => {
      const f = e.features?.[0];
      if (!f || !map) return;
      const p = f.properties as { id?: string; name?: string; rank?: number; score?: number; totalScore?: number };
      const coords = (f.geometry as GeoJSON.Point).coordinates as [number, number];
      const metricName = selectedMetric === "total" ? t("ranking.heatmap.totalScore") : factorLabel(selectedMetric);
      const item = p.id ? snapshot?.items?.find((it) => it.municipality?.id === p.id) : undefined;
      const radarSvg = item ? buildPopupRadarSvg(item) : "";
      new maplibregl.Popup({ closeButton: true, maxWidth: "310px" })
        .setLngLat(coords)
        .setHTML(
          `<div class="rhm-popup">
            <div class="rhm-pop-title">#${escapeHtml(String(p.rank ?? "-"))} ${escapeHtml(String(p.name ?? ""))}</div>
            <div class="rhm-pop-row">${escapeHtml(metricName)}: <strong>${escapeHtml(String(p.score ?? 0))}</strong></div>
            ${
              selectedMetric !== "total"
                ? `<div class="rhm-pop-row">${escapeHtml(t("ranking.heatmap.totalScore"))}: <strong>${escapeHtml(String(p.totalScore ?? 0))}</strong></div>`
                : ""
            }
            ${radarSvg}
          </div>`
        )
        .addTo(map);
    });

    map.on("moveend", () => {
      if (!map || !syncView || suppressSync || !winId) return;
      const c = map.getCenter();
      const z = map.getZoom();
      void AppService.SyncRankingHeatmapView(winId, c.lat, c.lng, z);
    });

    offSync = Events.On("twearth:ranking-heatmap-sync-view", (ev) => {
      if (!map || !syncView) return;
      const payload = ev.data as SyncViewPayload | undefined;
      if (!payload || payload.sourceWinId === winId) return;
      suppressSync = true;
      map.jumpTo({
        center: [payload.lon, payload.lat],
        zoom: payload.zoom,
      });
      suppressSync = false;
    });

    void (async () => {
      if (!initial.cacheKey) {
        errorMsg = t("ranking.heatmap.notFound");
        loading = false;
        return;
      }
      try {
        const snap = await AppService.GetRankingHeatmapSnapshot(initial.cacheKey);
        if (disposed) return;
        snapshot = snap;
        if (map && snap?.items) {
          fitToSnapshot(snap.items);
          syncMapData();
        }
      } catch (e) {
        errorMsg = e instanceof Error ? e.message : t("ranking.heatmap.notFound");
      } finally {
        loading = false;
      }
    })();

    return () => {
      disposed = true;
      offSync?.();
      map?.remove();
      map = null;
    };
  });
</script>

<div class="rhm-root">
  <div class="rhm-toolbar">
    <div class="rhm-cond" title={snapshot?.label || configSummary}>
      {#if snapshot?.label}
        <span class="rhm-badge">{snapshot.label}</span>
      {:else if configSummary}
        <span class="rhm-summary">{configSummary}</span>
      {/if}
    </div>

    <div class="rhm-controls">
      <label class="rhm-field">
        <span>{t("ranking.heatmap.metricLabel")}</span>
        <select bind:value={selectedMetric}>
          <option value="total">{t("ranking.heatmap.totalScore")}</option>
          {#each availableFactors as fid}
            <option value={fid}>{factorLabel(fid)}</option>
          {/each}
        </select>
      </label>

      <label class="rhm-field">
        <span>{t("ranking.heatmap.minScoreLabel")}: <strong>{minScore}</strong></span>
        <input type="range" min="0" max="95" step="5" bind:value={minScore} />
      </label>

      <label class="rhm-field">
        <span>{t("ranking.heatmap.topNLabel")}</span>
        <select bind:value={topLimit}>
          <option value={0}>{t("ranking.heatmap.topNAll")}</option>
          <option value={50}>50</option>
          <option value={100}>100</option>
          <option value={200}>200</option>
          <option value={500}>500</option>
        </select>
      </label>

      <div class="rhm-seg">
        <button type="button" class:active={basemap === "gsi"} onclick={() => (basemap = "gsi")}>
          {t("ranking.heatmap.basemapGsi")}
        </button>
        <button type="button" class:active={basemap === "osm"} onclick={() => (basemap = "osm")}>
          {t("ranking.heatmap.basemapOsm")}
        </button>
      </div>

      <button
        type="button"
        class="rhm-sync-btn"
        class:active={syncView}
        title={t("ranking.heatmap.syncViewTitle")}
        onclick={() => (syncView = !syncView)}
      >
        {t("ranking.heatmap.syncView")}
      </button>
    </div>
  </div>

  <div class="rhm-map-wrap">
    <div class="rhm-map" bind:this={mapEl}></div>

    {#if loading}
      <div class="rhm-overlay-msg">{t("ranking.heatmap.loading")}</div>
    {:else if errorMsg}
      <div class="rhm-overlay-msg error">{errorMsg}</div>
    {/if}

    <div class="rhm-legend">
      <div class="rhm-stats">
        <span>{t("ranking.heatmap.pointsCount")}: <strong>{statsSummary.count}</strong></span>
        <span>{t("ranking.heatmap.avgScore")}: <strong>{statsSummary.avg.toFixed(1)}</strong></span>
        <span>{t("ranking.heatmap.maxScore")}: <strong>{statsSummary.max.toFixed(1)}</strong></span>
      </div>
      <div class="rhm-bar-row">
        <span>{t("ranking.heatmap.legendLow")}</span>
        <div class="rhm-bar"></div>
        <span>{t("ranking.heatmap.legendHigh")}</span>
      </div>
    </div>
  </div>
</div>

<style>
  .rhm-root {
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
    background: #06070f;
    color: #e2e8f0;
  }

  .rhm-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 12px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    background: rgba(15, 23, 42, 0.85);
  }

  .rhm-cond {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    overflow: hidden;
    flex: 1 1 220px;
  }

  .rhm-badge {
    display: inline-block;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.18);
    border: 1px solid rgba(56, 189, 248, 0.4);
    color: #7dd3fc;
    font-size: 11px;
    font-weight: 600;
  }

  .rhm-summary {
    font-size: 12px;
    color: #94a3b8;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .rhm-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  .rhm-field {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: #cbd5e1;
  }

  .rhm-field select {
    background: rgba(15, 23, 42, 0.95);
    color: #e2e8f0;
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
  }

  .rhm-field input[type="range"] {
    width: 84px;
    accent-color: #38bdf8;
  }

  .rhm-seg {
    display: inline-flex;
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 6px;
    overflow: hidden;
  }

  .rhm-seg button,
  .rhm-sync-btn {
    background: rgba(15, 23, 42, 0.8);
    color: #94a3b8;
    border: none;
    padding: 4px 9px;
    font-size: 12px;
    cursor: pointer;
  }

  .rhm-sync-btn {
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 6px;
  }

  .rhm-seg button.active,
  .rhm-sync-btn.active {
    background: rgba(56, 189, 248, 0.22);
    color: #e0f2fe;
    border-color: rgba(56, 189, 248, 0.45);
  }

  .rhm-map-wrap {
    position: relative;
    flex: 1 1 auto;
    min-height: 0;
  }

  .rhm-map {
    width: 100%;
    height: 100%;
  }

  .rhm-overlay-msg {
    position: absolute;
    top: 16px;
    left: 50%;
    transform: translateX(-50%);
    padding: 8px 14px;
    border-radius: 8px;
    background: rgba(15, 23, 42, 0.92);
    border: 1px solid rgba(148, 163, 184, 0.3);
    font-size: 13px;
    z-index: 10;
  }

  .rhm-overlay-msg.error {
    border-color: rgba(239, 68, 68, 0.6);
    color: #fca5a5;
  }

  .rhm-legend {
    position: absolute;
    left: 12px;
    bottom: 12px;
    padding: 8px 12px;
    border-radius: 8px;
    background: rgba(6, 7, 15, 0.86);
    border: 1px solid rgba(148, 163, 184, 0.22);
    backdrop-filter: blur(8px);
    font-size: 11px;
    z-index: 5;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .rhm-stats {
    display: flex;
    gap: 10px;
    color: #cbd5e1;
  }

  .rhm-bar-row {
    display: flex;
    align-items: center;
    gap: 6px;
    color: #94a3b8;
  }

  .rhm-bar {
    width: 130px;
    height: 8px;
    border-radius: 999px;
    background: linear-gradient(90deg, rgba(56, 189, 248, 0.6), #22c55e, #facc15, #f97316, #ef4444);
  }

  :global(.rhm-popup) {
    color: #0f172a;
    font-size: 12px;
    line-height: 1.45;
  }

  :global(.rhm-pop-title) {
    font-weight: 700;
    margin-bottom: 4px;
  }

  :global(.rhm-radar-svg) {
    display: block;
    width: 220px;
    height: auto;
    margin: 6px auto 0;
  }

  :global(.rhm-radar-ring) {
    fill: none;
    stroke: rgba(15, 23, 42, 0.16);
    stroke-width: 1;
  }

  :global(.rhm-radar-axis) {
    stroke: rgba(15, 23, 42, 0.16);
    stroke-width: 1;
  }

  :global(.rhm-radar-area) {
    fill: rgba(2, 132, 199, 0.22);
    stroke: #0284c7;
    stroke-width: 1.75;
    stroke-linejoin: round;
  }

  :global(.rhm-radar-dot) {
    stroke: #ffffff;
    stroke-width: 1.25;
  }
  :global(.rhm-radar-dot.score-high) {
    fill: #16a34a;
  }
  :global(.rhm-radar-dot.score-mid) {
    fill: #d97706;
  }
  :global(.rhm-radar-dot.score-low) {
    fill: #e11d48;
  }

  :global(.rhm-radar-label) {
    fill: #334155;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }

  :global(.rhm-radar-legend) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 3px 8px;
    margin-top: 6px;
    padding-top: 6px;
    border-top: 1px solid rgba(15, 23, 42, 0.12);
    font-size: 10px;
  }

  :global(.rhm-leg-item) {
    display: flex;
    align-items: center;
    gap: 4px;
    min-width: 0;
  }

  :global(.rhm-leg-tag) {
    flex-shrink: 0;
    padding: 0 4px;
    border-radius: 3px;
    background: rgba(2, 132, 199, 0.12);
    color: #0369a1;
    font-weight: 700;
    font-size: 9.5px;
    line-height: 1.4;
  }

  :global(.rhm-leg-name) {
    flex: 1 1 auto;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: #334155;
  }

  :global(.rhm-leg-score) {
    flex-shrink: 0;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
  :global(.rhm-leg-score.score-high) {
    color: #15803d;
  }
  :global(.rhm-leg-score.score-mid) {
    color: #b45309;
  }
  :global(.rhm-leg-score.score-low) {
    color: #be123c;
  }
</style>
