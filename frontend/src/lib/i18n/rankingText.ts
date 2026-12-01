import type {
  RankingCatalog,
  RankingFactorScore,
  RankingProgress,
} from "../../../bindings/github.com/twsnmp/twearth/internal/analysis/models";
import { i18nState } from "./index.svelte";
import { localizeHypocenter } from "./quakeText";

const PREFECTURE_EN_MAP: Record<string, string> = {
  北海道: "Hokkaido",
  青森県: "Aomori",
  岩手県: "Iwate",
  宮城県: "Miyagi",
  秋田県: "Akita",
  山形県: "Yamagata",
  福島県: "Fukushima",
  茨城県: "Ibaraki",
  栃木県: "Tochigi",
  群馬県: "Gunma",
  埼玉県: "Saitama",
  千葉県: "Chiba",
  東京都: "Tokyo",
  神奈川県: "Kanagawa",
  新潟県: "Niigata",
  富山県: "Toyama",
  石川県: "Ishikawa",
  福井県: "Fukui",
  山梨県: "Yamanashi",
  長野県: "Nagano",
  岐阜県: "Gifu",
  静岡県: "Shizuoka",
  愛知県: "Aichi",
  三重県: "Mie",
  滋賀県: "Shiga",
  京都府: "Kyoto",
  大阪府: "Osaka",
  兵庫県: "Hyogo",
  奈良県: "Nara",
  和歌山県: "Wakayama",
  鳥取県: "Tottori",
  島根県: "Shimane",
  岡山県: "Okayama",
  広島県: "Hiroshima",
  山口県: "Yamaguchi",
  徳島県: "Tokushima",
  香川県: "Kagawa",
  愛媛県: "Ehime",
  高知県: "Kochi",
  福岡県: "Fukuoka",
  佐賀県: "Saga",
  長崎県: "Nagasaki",
  熊本県: "Kumamoto",
  大分県: "Oita",
  宮崎県: "Miyazaki",
  鹿児島県: "Kagoshima",
  沖縄県: "Okinawa",
};

const JSHIS_TERRAIN_EN: Record<string, string> = {
  "三角州・海岸低地": "Delta / Coastal Lowland",
  丘陵: "Hills",
  埋立地: "Reclaimed Land",
  山地: "Mountains",
  山麓地: "Foothills",
  岩石台地: "Rock Terrace",
  干拓地: "Polder / Drained Land",
  後背湿地: "Backmarsh",
  扇状地: "Alluvial Fan",
  "旧河道・旧池沼": "Former River Channel / Pond",
  河原: "Riverbed",
  沿岸海域: "Coastal Waters",
  湖沼: "Lake / Marsh",
  火山地: "Volcanic Terrain",
  火山山麓地: "Volcanic Footslope",
  火山性丘陵: "Volcanic Hills",
  火山灰台地: "Volcanic Ash Plateau",
  砂丘: "Sand Dune",
  "砂丘・砂州間低地": "Inter-Dune Lowland",
  "砂州・砂礫州": "Sandbar / Gravel Bar",
  砂礫質台地: "Gravelly Terrace",
  "磯・岩礁": "Rocky Shore / Reef",
  自然堤防: "Natural Levee",
  谷底低地: "Valley Bottom Lowland",
};

const GRANULARITY_EN: Record<string, string> = {
  市区町村統計: "Municipal stats",
  政令市統計: "Designated city stats",
  都道府県統計: "Prefectural stats",
  近隣市区町村補間: "Nearest-municipality interpolation",
  統計データ: "Official stats",
};

const VOLCANO_FALLBACK_EN: Record<string, string> = {
  知床硫黄山: "Shiretoko-Iozan",
  羅臼岳: "Rausudake",
  天頂山: "Tenchozan",
  摩周: "Mashu",
  アトサヌプリ: "Atosanupuri",
  雄阿寒岳: "Oakandake",
  雌阿寒岳: "Meakandake",
  丸山: "Maruyama",
  大雪山: "Taisetsuzan",
  十勝岳: "Tokachidake",
  樽前山: "Tarumaesan",
  倶多楽: "Kuttara",
  有珠山: "Usuzan",
  北海道駒ヶ岳: "Hokkaido-Komagatake",
  恵山: "Esan",
  渡島大島: "Oshima-Oshima",
  恐山: "Osorezan",
  岩木山: "Iwakisan",
  八甲田山: "Hakkodasan",
  十和田: "Towada",
  秋田焼山: "Akita-Yakeyama",
  岩手山: "Iwatesan",
  秋田駒ヶ岳: "Akita-Komagatake",
  鳥海山: "Chokaisan",
  栗駒山: "Kurikomayama",
  鳴子: "Naruko",
  肘折: "Hijiori",
  蔵王山: "Zaozan",
  吾妻山: "Azumayama",
  安達太良山: "Adatarayama",
  磐梯山: "Bandaisan",
  沼沢: "Numazawa",
  燧ヶ岳: "Hiuchigatake",
  高原山: "Takaharasan",
  那須岳: "Nasudake",
  日光白根山: "Nikko-Shiranesan",
  赤城山: "Akagisan",
  榛名山: "Harunasan",
  草津白根山: "Kusatsu-Shiranesan",
  浅間山: "Asamayama",
  新潟焼山: "Niigata-Yakeyama",
  妙高山: "Myokosan",
  弥陀ヶ原: "Midagahara",
  焼岳: "Yakedake",
  アカンダナ山: "Akandanayama",
  乗鞍岳: "Norikuradake",
  御嶽山: "Ontakesan",
  白山: "Hakusan",
  富士山: "Fujisan",
  箱根山: "Hakoneyama",
  伊豆東部火山群: "Izu-Tobu Volcanoes",
  伊豆大島: "Izu-Oshima",
  利島: "Toshima",
  新島: "Niijima",
  神津島: "Kozushima",
  御蔵島: "Mikurajima",
  三宅島: "Miyakejima",
  八丈島: "Hachijojima",
  青ヶ島: "Aogashima",
  硫黄島: "Ioto",
  三瓶山: "Sanbesan",
  阿武火山群: "Abu Volcanoes",
  "鶴見岳・伽藍岳": "Tsurumidake and Garandake",
  九重山: "Kujusan",
  阿蘇山: "Asosan",
  雲仙岳: "Unzendake",
  霧島山: "Kirishimayama",
  桜島: "Sakurajima",
  開聞岳: "Kaimondake",
  薩摩硫黄島: "Satsuma-Iojima",
  口永良部島: "Kuchinoerabujima",
  口之島: "Kuchinoshima",
  中之島: "Nakanoshima",
  諏訪之瀬島: "Suwanosejima",
  硫黄鳥島: "Iotorishima",
  西表島北北東海底火山: "Submarine Volcano NNE of Iriomotejima",
};

function translateVolcanoName(raw: string): string {
  const trimmed = raw.trim();
  if (VOLCANO_FALLBACK_EN[trimmed]) {
    return VOLCANO_FALLBACK_EN[trimmed];
  }
  const hypo = localizeHypocenter(trimmed).replace(/[\u3000-\u9fff\uff00-\uffef]/g, "").trim();
  return hypo || "Active Volcano";
}

function translateLoreKind(kind: string): string {
  if (kind.includes("津波")) return "Tsunami";
  if (kind.includes("高潮")) return "Storm surge";
  if (kind.includes("洪水") || kind.includes("水害") || kind.includes("豪雨")) return "Flood";
  if (kind.includes("土砂") || kind.includes("山津波") || kind.includes("地すべり")) return "Landslide";
  if (kind.includes("噴火") || kind.includes("火山")) return "Volcanic eruption";
  if (kind.includes("地震")) return "Earthquake";
  return "Natural disaster";
}

function localizeLegacyHighlightLine(raw: string): string {
  let m: RegExpMatchArray | null;

  // Climate
  m = raw.match(/^平均気温\s*([-\d.]+)°C\s*\(最高\s*([-\d.]+)°C\s*\/\s*最低\s*([-\d.]+)°C\)$/);
  if (m) return `Mean temp ${m[1]}°C (Max ${m[2]}°C / Min ${m[3]}°C)`;

  m = raw.match(/^猛暑日\s*(\d+)日\/年\s*・\s*真夏日\s*(\d+)日\/年$/);
  if (m) return `Extreme hot (≥35°C) ${m[1]}d/yr · Hot (≥30°C) ${m[2]}d/yr`;

  m = raw.match(/^冬日\s*(\d+)日\/年\s*・\s*年間降雪\s*([-\d.]+)cm$/);
  if (m) return `Freezing (<0°C) ${m[1]}d/yr · Annual snow ${m[2]}cm`;

  m = raw.match(/^年間降水\s*([-\d.]+)mm\s*\(大雨日\s*(\d+)日\/年\)$/);
  if (m) return `Annual precip ${m[1]}mm (Heavy rain ${m[2]}d/yr)`;

  // Quake
  m = raw.match(/^半径([\d.]+)km圏内の地震:\s*(\d+)回\s*\(M5以上\s*(\d+)回\s*\/\s*M6以上\s*(\d+)回\)$/);
  if (m) return `Quakes within ${m[1]}km: ${m[2]} (M5+ ${m[3]} / M6+ ${m[4]})`;

  m = raw.match(/^最大規模:\s*M([\d.]+)\s*(.*?)\s*\(([\d.]+)km\)$/);
  if (m) {
    const hypo = localizeHypocenter(m[2])
      .replace(/[\u3000-\u9fff\uff00-\uffef]/g, "")
      .replace(/\s+/g, " ")
      .trim();
    return hypo
      ? `Largest event: M${m[1]} ${hypo} (${m[3]}km)`
      : `Largest event: M${m[1]} (${m[3]}km)`;
  }

  if (raw === "集計期間内に近傍の主要地震なし") {
    return "No notable earthquakes within radius in period";
  }

  // Disaster
  m = raw.match(/^半径([\d.]+)km圏内の災害・警報履歴:\s*(\d+)件\s*\(緊急\s*(\d+)件\s*\/\s*警戒\s*(\d+)件\)$/);
  if (m) return `Disasters & alerts within ${m[1]}km: ${m[2]} (Critical ${m[3]} / Warning ${m[4]})`;

  if (raw.startsWith("内訳: ")) {
    return "Breakdown: " + raw.slice("内訳: ".length);
  }

  // Lore
  m = raw.match(/^半径([\d.]+)km圏内の自然災害伝承碑:\s*(\d+)基\s*\(津波:(\d+)\s*\/\s*水害:(\d+)\s*\/\s*土砂:(\d+)\)$/);
  if (m) return `Disaster monuments within ${m[1]}km: ${m[2]} (Tsunami:${m[3]} / Flood:${m[4]} / Landslide:${m[5]})`;

  m = raw.match(/^最寄り伝承碑:\s*(.+?)\s*\((.*),\s*([\d.]+)km\)$/);
  if (m) {
    return `Nearest monument: ${translateLoreKind(m[2])} monument (${m[3]}km)`;
  }

  // Volcano
  m = raw.match(/^最寄り活火山:\s*(.+?)\s*\(約([\d.]+)km,\s*警戒レベル(\d+)\)$/);
  if (m) {
    return `Nearest active volcano: ${translateVolcanoName(m[1])} (~${m[2]}km, Alert Level ${m[3]})`;
  }

  // Ground
  m = raw.match(/^表層地盤S波速度\s*Vs30:\s*([\d.]+)\s*m\/s/);
  if (m) return `Time-averaged shear-wave velocity Vs30: ${m[1]} m/s (higher = firmer ground)`;

  m = raw.match(/^表層地盤増幅率\s*ARV:\s*([\d.]+)(?:\s*\((.+)\))?$/);
  if (m) {
    const tEn = m[2] ? JSHIS_TERRAIN_EN[m[2]] : "";
    return `Surface ground amplification ARV: ${m[1]}${tEn ? ` (${tEn})` : ""}`;
  }

  m = raw.match(/^今後30年\s*震度6弱以上超過確率:\s*([\d.]+)%$/);
  if (m) return `30-yr prob. of JMA Shindo 6- or higher: ${m[1]}%`;

  m = raw.match(/^自治体歳出に占める災害復旧費率:\s*([\d.]+)%$/);
  if (m) return `Municipal disaster recovery expenditure share: ${m[1]}%`;

  // Crime
  m = raw.match(/^人口10万人当たり意図的殺人発生率:\s*([\d.]+)件$/);
  if (m) return `Intentional homicides per 100k pop.: ${m[1]}`;

  m = raw.match(/^人口10万人当たり刑法犯認知件数:\s*([\d.]+)件/);
  if (m) return `Recognized penal code offenses per 100k pop.: ${m[1]} (Prefectural)`;

  // Traffic
  m = raw.match(/^人口10万人当たり交通事故死亡率:\s*([\d.]+)人$/);
  if (m) return `Road traffic mortality per 100k pop.: ${m[1]}`;

  m = raw.match(/^人口1万人当たり人身交通事故:\s*([\d.]+)件\s*\(年間\s*(\d+)件\s*\/\s*死者\s*(\d+)人\)$/);
  if (m) return `Injury traffic crashes per 10k pop.: ${m[1]} (${m[2]}/yr, ${m[3]} fatalities)`;

  // Land
  m = raw.match(/^実質住宅価格指数\s*\(2010=100\):\s*([\d.]+)\s*\(前年比\s*([+-]?[\d.]+)%,\s*(.+)\)$/);
  if (m) return `Real residential property price index (2010=100): ${m[1]} (YoY ${m[2]}%, ${m[3]})`;

  m = raw.match(/^住宅地平均公示地価:\s*([\d.]+)円\/㎡\s*\(約([\d.]+)万円\/坪,\s*前年比\s*([+-]?[\d.]+)%\)$/);
  if (m) {
    const tsuboK = Math.round(Number(m[2]) * 10);
    return `Avg. official residential land price: ¥${m[1]}/m² (~¥${tsuboK}k/tsubo, YoY ${m[3]}%)`;
  }

  // Price
  m = raw.match(/^PPP物価水準比\s*\(米国=1\.00\):\s*([\d.]+)\s*\/\s*消費者物価インフレ率:\s*([+-]?[\d.]+)%$/);
  if (m) return `PPP price level ratio (US=1.00): ${m[1]} / CPI inflation: ${m[2]}%`;

  m = raw.match(/^消費者物価地域差指数\s*\(家賃除く総合・全国=100\):\s*([\d.]+)$/);
  if (m) return `Regional CPI difference index (excl. rent, Japan=100): ${m[1]}`;

  m = raw.match(/^食料指数:\s*([\d.]+)$/);
  if (m) return `Food price index: ${m[1]}`;

  m = raw.match(/^光熱・水道指数:\s*([\d.]+)$/);
  if (m) return `Utilities & water index: ${m[1]}`;

  // Tax & Fiscal
  m = raw.match(/^一般政府最終消費支出対GDP比:\s*([\d.]+)%/);
  if (m) return `General government final consumption expenditure: ${m[1]}% of GDP`;

  m = raw.match(/^国の税収対GDP比:\s*([\d.]+)%/);
  if (m) return `Tax revenue as share of GDP: ${m[1]}% (lower = lighter tax burden)`;

  m = raw.match(/^財政力指数:\s*([\d.]+)/);
  if (m) return `Fiscal capacity index: ${m[1]} (higher = stronger own-source revenue)`;

  m = raw.match(/^経常収支比率:\s*([\d.]+)%\s*\/\s*実質公債費比率:\s*([\d.]+)%$/);
  if (m) return `Ordinary balance ratio: ${m[1]}% / Real debt service ratio: ${m[2]}%`;

  m = raw.match(/^住民1人当たり地方税収:\s*([\d.]+)千円$/);
  if (m) return `Local tax revenue per resident: ¥${m[1]}k`;

  // Insurance
  m = raw.match(/^医療費の自己負担割合:\s*([\d.]+)%/);
  if (m) return `Out-of-pocket health expenditure share: ${m[1]}% (lower = stronger public coverage)`;

  m = raw.match(/^公的医療支出対GDP比:\s*([\d.]+)%$/);
  if (m) return `Public health expenditure: ${m[1]}% of GDP`;

  m = raw.match(/^第9期\s*介護保険第1号基準月額:\s*([\d.]+)円$/);
  if (m) return `9th-term long-term care base monthly premium: ¥${m[1]}`;

  m = raw.match(/^国民健康保険\s*保険料標準化指数\s*\(全国=1\.00\):\s*([\d.]+)$/);
  if (m) return `National Health Insurance standardized premium index (JP=1.00): ${m[1]}`;

  // Provenance / Source lines
  if (raw.startsWith("出典: ")) {
    const body = raw.slice("出典: ".length);
    const granMatch = body.match(/\(([^()]+)\)$/);
    const granEn = granMatch ? GRANULARITY_EN[granMatch[1]] ?? granMatch[1].replace("国際共通基準", "International baseline") : "";
    if (body.includes("USGS Global Vs30")) return "Source: USGS Global Vs30 Mosaic (International baseline)";
    if (body.includes("J-SHIS")) return `Source: NIED J-SHIS / e-Stat SSDSE-A (${granEn})`;
    if (body.includes("UNODC")) return "Source: World Bank / UNODC (VC.IHR.PSRC.P5, International baseline)";
    if (body.includes("刑法犯")) return "Source: National Police Agency Crime Statistics 2025";
    if (body.includes("SH.STA.TRAF")) return "Source: World Bank / WHO (SH.STA.TRAF.P5, International baseline)";
    if (body.includes("交通事故統計")) return `Source: NPA Open Traffic Accident Statistics 2025 (${granEn})`;
    if (body.includes("BIS Selected")) return "Source: BIS Selected Residential Property Prices (International baseline)";
    if (body.includes("地価公示")) return `Source: MLIT Official Land Price L01-25 (${granEn})`;
    if (body.includes("PA.NUS.PPP")) return "Source: World Bank ICP & WDI (PA.NUS.PPP / FP.CPI.TOTL.ZG, International baseline)";
    if (body.includes("小売物価統計")) return `Source: MIC Retail Price Survey (Structural) 2024 (${granEn})`;
    if (body.includes("NE.CON.GOVT")) return "Source: World Bank WDI (NE.CON.GOVT.ZS, International baseline)";
    if (body.includes("GC.TAX.TOTL")) return "Source: World Bank / IMF (GC.TAX.TOTL.GD.ZS, International baseline)";
    if (body.includes("主要財政指標")) return `Source: MIC FY2024 Municipal Fiscal Indicators (${granEn})`;
    if (body.includes("SH.XPD.OOPC")) return "Source: World Bank / WHO (SH.XPD.OOPC.CH.ZS, International baseline)";
    if (body.includes("介護保険料")) return `Source: MHLW 9th Care Insurance & NHI Regional Analysis (${granEn})`;
    return "Source: " + body.replace("国際共通基準", "International baseline");
  }

  return raw;
}

const LEGACY_SUMMARY_EXACT_EN: Record<string, string> = {
  気候データなし: "No climate data",
  "N/A (国際比較時は除外)": "N/A (Excluded in international baseline)",
  活火山データなし: "No active volcano data",
  Vs30データなし: "No Vs30 data",
  地盤データなし: "No ground data",
  治安統計なし: "No public safety stats",
  犯罪統計なし: "No crime stats",
  交通事故統計なし: "No traffic accident stats",
  事故統計なし: "No accident stats",
  住宅価格指数なし: "No housing price index",
  地価データなし: "No land price data",
  物価水準データなし: "No price level data",
  物価指数なし: "No CPI data",
  "税・財政統計なし": "No tax / fiscal stats",
  財政指標なし: "No fiscal indicators",
  医療保険統計なし: "No health insurance stats",
  保険料データなし: "No insurance premium data",
};

function localizeLegacySummary(raw: string): string {
  if (LEGACY_SUMMARY_EXACT_EN[raw]) return LEGACY_SUMMARY_EXACT_EN[raw];
  let m: RegExpMatchArray | null;

  m = raw.match(/^([-\d.]+)°C\s*\/\s*降雪([-\d.]+)cm\s*\/\s*大雨(\d+)日$/);
  if (m) return `${m[1]}°C / Snow ${m[2]}cm / Heavy rain ${m[3]}d`;

  m = raw.match(/^(\d+)回\s*\/\s*最大M([\d.]+)$/);
  if (m) return `${m[1]} quakes / Max M${m[2]}`;

  m = raw.match(/^災害・警報\s*(\d+)件\s*\(緊急(\d+)\)$/);
  if (m) return `${m[1]} alerts (Critical ${m[2]})`;

  m = raw.match(/^伝承碑\s*(\d+)基$/);
  if (m) return `${m[1]} monuments`;

  m = raw.match(/^最寄り\s*([\d.]+)km\s*\((.+)\)$/);
  if (m) return `Nearest ${m[1]}km (${translateVolcanoName(m[2])})`;

  m = raw.match(/^増幅率\s*([\d.]+)\s*\/\s*30年震度6弱\s*([\d.]+)%$/);
  if (m) return `ARV ${m[1]} / 30yr I6- ${m[2]}%`;

  m = raw.match(/^殺人発生率\s*([\d.]+)\/10万人$/);
  if (m) return `Homicide ${m[1]}/100k`;

  m = raw.match(/^刑法犯\s*([\d.]+)件\/10万人$/);
  if (m) return `Penal offenses ${m[1]}/100k`;

  m = raw.match(/^交通死亡率\s*([\d.]+)\/10万人$/);
  if (m) return `Road deaths ${m[1]}/100k`;

  m = raw.match(/^人身事故\s*([\d.]+)件\/万人$/);
  if (m) return `Injury crashes ${m[1]}/10k`;

  m = raw.match(/^住宅価格指数\s*([\d.]+)\s*\(([+-]?[\d.]+)%\)$/);
  if (m) return `Property idx ${m[1]} (${m[2]}%)`;

  m = raw.match(/^([\d.]+)万円\/㎡\s*\(坪([\d.]+)万\)$/);
  if (m) return `¥${Math.round(Number(m[1]) * 10000)}/m²`;

  m = raw.match(/^物価水準\s*([\d.]+)\s*\(US=1\)\s*\/\s*インフレ\s*([+-]?[\d.]+)%$/);
  if (m) return `PPP ${m[1]} (US=1) / Infl ${m[2]}%`;

  m = raw.match(/^物価指数\s*([\d.]+)\s*\(全国=100\)$/);
  if (m) return `Regional CPI ${m[1]} (JP=100)`;

  m = raw.match(/^政府支出対GDP比\s*([\d.]+)%$/);
  if (m) return `Gov spend ${m[1]}% of GDP`;

  m = raw.match(/^税収対GDP比\s*([\d.]+)%$/);
  if (m) return `Tax revenue ${m[1]}% of GDP`;

  m = raw.match(/^財政力\s*([\d.]+)\s*\/\s*経常収支\s*([\d.]+)%$/);
  if (m) return `Fiscal idx ${m[1]} / Balance ${m[2]}%`;

  m = raw.match(/^医療自己負担\s*([\d.]+)%$/);
  if (m) return `Out-of-pocket ${m[1]}%`;

  m = raw.match(/^介護\s*([\d.]+)円\/月\s*\/\s*国保指数\s*([\d.]+)$/);
  if (m) return `Care ¥${m[1]}/mo / NHI idx ${m[2]}`;

  m = raw.match(/^介護\s*([\d.]+)円\/月$/);
  if (m) return `Care ¥${m[1]}/mo`;

  m = raw.match(/^国保指数\s*([\d.]+)$/);
  if (m) return `NHI idx ${m[1]}`;

  return raw;
}

export function localizeFactorHighlights(fs: RankingFactorScore): string[] {
  if (i18nState.lang === "en") {
    if (fs.highlightsEn && fs.highlightsEn.length > 0) {
      return fs.highlightsEn;
    }
    return (fs.highlights ?? []).map(localizeLegacyHighlightLine);
  }
  return fs.highlights ?? [];
}

export function localizeFactorSummary(fs: RankingFactorScore): string {
  if (i18nState.lang === "en") {
    if (fs.summaryEn) return fs.summaryEn;
    return localizeLegacySummary(fs.summary ?? "");
  }
  if (fs.summary === "No climate data") return "気候データなし";
  return fs.summary ?? "";
}

export function localizePrefectureName(pref: string, catalog?: RankingCatalog): string {
  if (!pref) return "";
  if (i18nState.lang === "en") {
    if (PREFECTURE_EN_MAP[pref]) return PREFECTURE_EN_MAP[pref];
    const idx = catalog?.prefectures?.indexOf(pref) ?? -1;
    if (idx >= 0 && catalog?.prefecturesEn?.[idx]) {
      return catalog.prefecturesEn[idx];
    }
  }
  return pref;
}

export function localizeCurrentMunicipality(prog: RankingProgress): string {
  if (i18nState.lang === "en") {
    if (prog.currentMunicipalityEn) return prog.currentMunicipalityEn;
    const raw = prog.currentMunicipality ?? "";
    if (!raw) return "";
    return localizeHypocenter(raw);
  }
  return prog.currentMunicipality ?? "";
}
