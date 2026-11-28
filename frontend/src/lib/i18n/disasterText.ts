import { i18nState, t } from "./index.svelte";
import { localizeHypocenter } from "./quakeText";

const ALERT_LEVEL_EN: Record<string, string> = {
  "非常に激しい雨 (氾濫・土砂危険)": "Very Heavy Rain (Flood/Landslide)",
  "激しい雨 (浸水・増水警戒)": "Heavy Rain (Flood Watch)",
  "特別警報": "Emergency Warning",
  "警報": "Warning",
  "注意報": "Advisory",
  "土砂災害警戒情報": "Landslide Alert",
  "記録的短時間大雨情報": "Record Heavy Rain",
  "氾濫発生": "Flooding Occurring",
  "氾濫危険": "Flood Danger",
  "氾濫警戒": "Flood Warning",
  "氾濫注意": "Flood Advisory",
  "竜巻注意情報": "Tornado Watch",
  "なだれ注意報": "Avalanche Advisory",
};

const JMA_TERMS_EN: [string, string][] = [
  ["気象特別警報・警報・注意報", "Weather Emergency Warning / Warning / Advisory"],
  ["気象警報・注意報", "Weather Warning / Advisory"],
  ["土砂災害警戒情報", "Landslide Alert"],
  ["記録的短時間大雨情報", "Record Short-Term Heavy Rain Information"],
  ["顕著な大雨に関する情報", "Significant Heavy Rain Information"],
  ["指定河川洪水予報", "Designated River Flood Forecast"],
  ["竜巻注意情報", "Tornado Watch"],
  ["地方気象台", " Local Meteorological Office"],
  ["気象台", " Meteorological Office"],
  ["管区気象台", " Regional Meteorological Observatory"],
  ["気象庁", "JMA"],
  ["大雨特別警報", "Heavy Rain Emergency Warning"],
  ["暴風特別警報", "Storm Emergency Warning"],
  ["大雪特別警報", "Heavy Snow Emergency Warning"],
  ["波浪特別警報", "High Wave Emergency Warning"],
  ["高潮特別警報", "Storm Surge Emergency Warning"],
  ["大雨警報", "Heavy Rain Warning"],
  ["洪水警報", "Flood Warning"],
  ["暴風警報", "Storm Warning"],
  ["暴風雪警報", "Snowstorm Warning"],
  ["大雪警報", "Heavy Snow Warning"],
  ["波浪警報", "High Wave Warning"],
  ["高潮警報", "Storm Surge Warning"],
  ["大雨注意報", "Heavy Rain Advisory"],
  ["洪水注意報", "Flood Advisory"],
  ["強風注意報", "Gale Advisory"],
  ["風雪注意報", "Gale and Snow Advisory"],
  ["大雪注意報", "Heavy Snow Advisory"],
  ["雷注意報", "Thunderstorm Advisory"],
  ["波浪注意報", "High Wave Advisory"],
  ["高潮注意報", "Storm Surge Advisory"],
  ["濃霧注意報", "Dense Fog Advisory"],
  ["乾燥注意報", "Dry Air Advisory"],
  ["なだれ注意報", "Avalanche Advisory"],
  ["低温注意報", "Low Temperature Advisory"],
  ["霜注意報", "Frost Advisory"],
  ["着氷注意報", "Ice Accretion Advisory"],
  ["着雪注意報", "Snow Accretion Advisory"],
  ["融雪注意報", "Snowmelt Advisory"],
  ["特別警報", "Emergency Warning"],
  ["氾濫発生情報", "Flooding Occurring Information"],
  ["氾濫危険情報", "Flood Danger Information"],
  ["氾濫警戒情報", "Flood Warning Information"],
  ["氾濫注意情報", "Flood Advisory Information"],
  ["火口周辺警報", "Crater Area Warning"],
  ["噴火警報", "Eruption Warning"],
  ["噴火予報", "Eruption Forecast"],
  ["入山規制", "Mountain Entry Restricted"],
  ["火口周辺規制", "Crater Area Restricted"],
  ["活火山であることに留意", "Active Volcano (Caution)"],
  ["避難", "Evacuation"],
  ["警戒してください", "Exercise caution / stay alert"],
  ["注意してください", "Take caution"],
  ["発表しました", "Issued"],
  ["発表", "Issued"],
  ["継続", "Continuing"],
  ["切り替え", "Switched"],
  ["解除", "Cancelled"],
  ["では、", ": "],
  ["では", ": "],
  ["に警戒", " — alert"],
  ["に注意", " — caution"],
  ["、", ", "],
  ["。", ". "],
];

export function localizeAlertLevel(level: string): string {
  if (!level || i18nState.lang !== "en") return level;
  return ALERT_LEVEL_EN[level] ?? localizeJmaDisasterText(level);
}

export function localizeJmaDisasterText(raw: string): string {
  if (!raw || i18nState.lang !== "en") return raw;
  let out = raw;
  for (const [jaToken, enToken] of JMA_TERMS_EN) {
    if (out.includes(jaToken)) {
      out = out.split(jaToken).join(` ${enToken} `);
    }
  }
  out = localizeHypocenter(out);
  return out.replace(/\s+/g, " ").replace(/\s+([,.)\]])/g, "$1").trim();
}

const AMEDAS_STATION_FALLBACK_EN: Record<string, string> = {
  "東": "Higashi",
  "奥": "Oku",
  "国頭": "Kunigami",
  "名護": "Nago",
  "本部": "Motobu",
  "読谷": "Yomitan",
  "胡差": "Koza",
  "渡嘉敷": "Tokashiki",
  "那覇": "Naha",
  "糸数": "Itokazu",
  "安次嶺": "Ashimine",
  "久米島": "Kumejima",
  "北原": "Kitahara",
  "慶良間": "Kerama",
  "伊是名": "Izena",
  "伊江島": "Iejima",
  "粟国": "Aguni",
  "渡名喜": "Tonaki",
  "南大東": "Minamidaito",
  "北大東": "Kitadaito",
  "旧東": "Kyuto",
};

function localizeStationFallback(name: string): string {
  const trimmed = name.trim();
  if (AMEDAS_STATION_FALLBACK_EN[trimmed]) {
    return AMEDAS_STATION_FALLBACK_EN[trimmed];
  }
  return localizeHypocenter(trimmed);
}

export function localizeLegacyDisasterTitle(raw: string): string {
  if (!raw || i18nState.lang !== "en") return raw;

  // Match legacy AMeDAS rain alert: "<station>: <rain1h> mm/h (<level>)"
  const amedasMatch = raw.match(/^(.+?):\s*([0-9.]+)\s*mm\/h\s*\((.+)\)$/);
  if (amedasMatch) {
    const station = localizeStationFallback(amedasMatch[1]);
    const rain1h = amedasMatch[2];
    const lvl = amedasMatch[3];
    const key = lvl.includes("非常に激しい雨") || lvl.includes("氾濫・土砂危険")
      ? "events.amedasRainDangerTitle"
      : "events.amedasRainWarningTitle";
    return t(key, { station, rain1h });
  }

  // Match legacy volcano alert: "<volcano>: 噴火警戒レベル <level> (<warning>)"
  const volMatch = raw.match(/^(.+?):\s*噴火警戒レベル\s*(\d+)\s*\((.+)\)$/);
  if (volMatch) {
    return t("events.volcanoTitle", {
      volcano: localizeHypocenter(volMatch[1]),
      level: volMatch[2],
      warning: localizeJmaDisasterText(volMatch[3]),
    });
  }

  return localizeJmaDisasterText(raw);
}

export function localizeLegacyDisasterDetail(raw: string): string {
  if (!raw || i18nState.lang !== "en") return raw;

  // Match legacy AMeDAS detail: "1時間降水量 <rain1h> mm / 24時間降水量 <rain24h> mm"
  const rainMatch = raw.match(/^1時間降水量\s*([0-9.]+)\s*mm\s*\/\s*24時間降水量\s*([0-9.]+)\s*mm$/);
  if (rainMatch) {
    return t("events.amedasRainDetail", {
      rain1h: rainMatch[1],
      rain24h: rainMatch[2],
    });
  }

  return localizeJmaDisasterText(raw);
}
