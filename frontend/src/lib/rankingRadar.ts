export interface RadarFactorInput {
  id: string;
  label: string;
  score: number;
}

export interface RadarAxis {
  id: string;
  abbr: string;
  label: string;
  score: number;
  x: number;
  y: number;
  axisX: number;
  axisY: number;
  lx: number;
  ly: number;
  textAnchor: "start" | "middle" | "end";
}

export interface RadarRing {
  pct: number;
  points: string;
}

export interface RadarGeometry {
  cx: number;
  cy: number;
  axes: RadarAxis[];
  rings: RadarRing[];
  polygonPoints: string;
}

export const CANONICAL_FACTOR_ORDER = [
  "climate",
  "quake",
  "disaster",
  "lore",
  "volcano",
  "ground",
  "crime",
  "accident",
  "nuclear",
  "radiation",
  "defense",
  "land",
  "price",
  "tax",
  "insurance",
] as const;

/** Two-letter uppercase abbreviation for a ranking factor ID. */
export function factorAbbr(factorId: string): string {
  return factorId.slice(0, 2).toUpperCase();
}

/** Score tier CSS class name matching RankingPanel thresholds. */
export function scoreTierClass(score: number): "score-high" | "score-mid" | "score-low" {
  if (score >= 80) return "score-high";
  if (score >= 65) return "score-mid";
  return "score-low";
}

/** Compute polygon, rings, and axis coordinates for a factor-score radar chart. */
export function buildRadarGeometry(
  factors: RadarFactorInput[],
  opts: { cx?: number; cy?: number; maxR?: number; labelR?: number } = {}
): RadarGeometry | null {
  if (factors.length < 3) return null;

  const cx = opts.cx ?? 130;
  const cy = opts.cy ?? 110;
  const maxR = opts.maxR ?? 72;
  const labelR = opts.labelR ?? 92;
  const n = factors.length;

  const axes: RadarAxis[] = factors.map((f, i) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * i) / n;
    const cos = Math.cos(angle);
    const sin = Math.sin(angle);
    const clamped = Math.max(0, Math.min(100, f.score));
    const r = (clamped / 100) * maxR;
    const textAnchor: "start" | "middle" | "end" =
      Math.abs(cos) < 0.2 ? "middle" : cos > 0 ? "start" : "end";
    return {
      id: f.id,
      abbr: factorAbbr(f.id),
      label: f.label,
      score: f.score,
      x: cx + r * cos,
      y: cy + r * sin,
      axisX: cx + maxR * cos,
      axisY: cy + maxR * sin,
      lx: cx + labelR * cos,
      ly: cy + labelR * sin,
      textAnchor,
    };
  });

  const rings: RadarRing[] = [25, 50, 75, 100].map((pct) => {
    const r = (pct / 100) * maxR;
    const points = axes
      .map((_, i) => {
        const angle = -Math.PI / 2 + (2 * Math.PI * i) / n;
        return `${(cx + r * Math.cos(angle)).toFixed(1)},${(cy + r * Math.sin(angle)).toFixed(1)}`;
      })
      .join(" ");
    return { pct, points };
  });

  const polygonPoints = axes.map((a) => `${a.x.toFixed(1)},${a.y.toFixed(1)}`).join(" ");

  return { cx, cy, axes, rings, polygonPoints };
}
