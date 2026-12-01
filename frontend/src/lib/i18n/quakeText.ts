import { i18nState, t } from "./index.svelte";

const PLACE_TOKENS: [string, string][] = [
  ["北海道", "Hokkaido"],
  ["青森県", "Aomori"],
  ["岩手県", "Iwate"],
  ["宮城県", "Miyagi"],
  ["秋田県", "Akita"],
  ["山形県", "Yamagata"],
  ["福島県", "Fukushima"],
  ["茨城県", "Ibaraki"],
  ["栃木県", "Tochigi"],
  ["群馬県", "Gunma"],
  ["埼玉県", "Saitama"],
  ["千葉県", "Chiba"],
  ["東京都", "Tokyo"],
  ["神奈川県", "Kanagawa"],
  ["新潟県", "Niigata"],
  ["富山県", "Toyama"],
  ["石川県", "Ishikawa"],
  ["福井県", "Fukui"],
  ["山梨県", "Yamanashi"],
  ["長野県", "Nagano"],
  ["岐阜県", "Gifu"],
  ["静岡県", "Shizuoka"],
  ["愛知県", "Aichi"],
  ["三重県", "Mie"],
  ["滋賀県", "Shiga"],
  ["京都府", "Kyoto"],
  ["大阪府", "Osaka"],
  ["兵庫県", "Hyogo"],
  ["奈良県", "Nara"],
  ["和歌山県", "Wakayama"],
  ["鳥取県", "Tottori"],
  ["島根県", "Shimane"],
  ["岡山県", "Okayama"],
  ["広島県", "Hiroshima"],
  ["山口県", "Yamaguchi"],
  ["徳島県", "Tokushima"],
  ["香川県", "Kagawa"],
  ["愛媛県", "Ehime"],
  ["高知県", "Kochi"],
  ["福岡県", "Fukuoka"],
  ["佐賀県", "Saga"],
  ["長崎県", "Nagasaki"],
  ["熊本県", "Kumamoto"],
  ["大分県", "Oita"],
  ["宮崎県", "Miyazaki"],
  ["鹿児島県", "Kagoshima"],
  ["沖縄本島", "Okinawa Main Island"],
  ["沖縄", "Okinawa"],
  ["トカラ列島", "Tokara Islands"],
  ["小笠原諸島", "Ogasawara Islands"],
  ["伊豆諸島", "Izu Islands"],
  ["千島列島", "Kuril Islands"],
  ["能登半島", "Noto Peninsula"],
  ["紀伊水道", "Kii Channel"],
  ["豊後水道", "Bungo Channel"],
  ["日向灘", "Hyuga-nada Sea"],
  ["伊予灘", "Iyo-nada Sea"],
  ["安芸灘", "Aki-nada Sea"],
  ["周防灘", "Suo-nada Sea"],
  ["播磨灘", "Harima-nada Sea"],
  ["瀬戸内海", "Seto Inland Sea"],
  ["相模湾", "Sagami Bay"],
  ["東京湾", "Tokyo Bay"],
  ["駿河湾", "Suruga Bay"],
  ["伊勢湾", "Ise Bay"],
  ["三河湾", "Mikawa Bay"],
  ["若狭湾", "Wakasa Bay"],
  ["富山湾", "Toyama Bay"],
  ["陸奥湾", "Mutsu Bay"],
  ["仙台湾", "Sendai Bay"],
  ["大阪湾", "Osaka Bay"],
  ["土佐湾", "Tosa Bay"],
  ["有明海", "Ariake Sea"],
  ["橘湾", "Tachibana Bay"],
  ["鹿児島湾", "Kagoshima Bay"],
  ["日本海", "Sea of Japan"],
  ["東シナ海", "East China Sea"],
  ["オホーツク海", "Sea of Okhotsk"],
  ["天草・芦北", "Amakusa-Ashikita"],
  ["会津", "Aizu"],
  ["中通り", "Nakadori"],
  ["浜通り", "Hamadori"],
  ["津軽", "Tsugaru"],
  ["下北", "Shimokita"],
  ["三八上北", "Sanhachi-Kamikita"],
  ["渡島", "Oshima"],
  ["檜山", "Hiyama"],
  ["後志", "Shiribeshi"],
  ["空知", "Sorachi"],
  ["石狩", "Ishikari"],
  ["上川", "Kamikawa"],
  ["留萌", "Rumoi"],
  ["宗谷", "Soya"],
  ["網走", "Abashiri"],
  ["日高", "Hidaka"],
  ["薩摩", "Satsuma"],
  ["大隅", "Osumi"],
  ["十勝", "Tokachi"],
  ["根室", "Nemuro"],
  ["釧路", "Kushiro"],
  ["浦河", "Urakawa"],
  ["胆振", "Iburi"],
  ["三陸", "Sanriku"],
  ["牡鹿", "Oshika"],
  ["佐渡", "Sado"],
  ["能登", "Noto"],
  ["加賀", "Kaga"],
  ["越前", "Echizen"],
  ["嶺北", "Reihoku"],
  ["嶺南", "Reinan"],
  ["美濃", "Mino"],
  ["飛騨", "Hida"],
  ["丹波", "Tamba"],
  ["但馬", "Tajima"],
  ["播磨", "Harima"],
  ["淡路島", "Awaji Island"],
  ["紀伊", "Kii"],
  ["隠岐", "Oki"],
  ["壱岐", "Iki"],
  ["対馬", "Tsushima"],
  ["五島列島", "Goto Islands"],
  ["島原半島", "Shimabara Peninsula"],
  ["種子島", "Tanegashima"],
  ["屋久島", "Yakushima"],
  ["奄美大島", "Amami-Oshima"],
  ["宮古島", "Miyakojima"],
  ["石垣島", "Ishigakijima"],
  ["西表島", "Iriomotejima"],
  ["与那国島", "Yonagunijima"],
  ["南大東島", "Minamidaitojima"],
  ["久米島", "Kumejima"],
  ["伊豆大島", "Izu-Oshima"],
  ["新島・神津島", "Niijima-Kozushima"],
  ["三宅島", "Miyakejima"],
  ["八丈島", "Hachijojima"],
  ["父島", "Chichijima"],
  ["母島", "Hahajima"],
  ["硫黄島", "Ioto"],
  ["鳥島", "Torishima"],
  ["房総", "Boso"],
  ["伊豆", "Izu"],
  ["東海道", "Tokaido"],
  ["南海", "Nankai"],
  ["北方", "Northern"],
  ["南方", "Southern"],
  ["東方", "Eastern"],
  ["西方", "Western"],
  ["北西部", "NW"],
  ["北東部", "NE"],
  ["南西部", "SW"],
  ["南東部", "SE"],
  ["中西部", "Central-West"],
  ["中東部", "Central-East"],
  ["北部", "North"],
  ["南部", "South"],
  ["東部", "East"],
  ["西部", "West"],
  ["中部", "Central"],
  ["中越", "Chuetsu"],
  ["上越", "Joetsu"],
  ["下越", "Kaetsu"],
  ["近海", " Near Sea"],
  ["遠方沖", " Far Offshore"],
  ["付近", " Area"],
  ["半島", " Peninsula"],
  ["諸島", " Islands"],
  ["列島", " Islands"],
  ["地方", " Region"],
  ["沿岸", " Coast"],
  ["沖", " Offshore"],
  ["湾", " Bay"],
  ["灘", " Sea"],
  ["海峡", " Strait"],
  ["水道", " Channel"],
  ["周辺", " Area"],
];

export function localizeScale(scale: string): string {
  if (i18nState.lang !== "en") return scale;
  return scale
    .replace("5弱", "5-")
    .replace("5強", "5+")
    .replace("6弱", "6-")
    .replace("6強", "6+");
}

export function localizeHypocenter(raw: string): string {
  if (!raw || i18nState.lang !== "en") return raw;
  let out = raw;
  for (const [jaToken, enToken] of PLACE_TOKENS) {
    if (out.includes(jaToken)) {
      out = out.split(jaToken).join(` ${enToken} `);
    }
  }
  return out.replace(/\s+/g, " ").trim();
}

export function localizeLegacyEventText(raw: string): string {
  if (!raw || i18nState.lang !== "en") return raw;

  if (raw === "津波予報発表") return t("events.tsunamiTitle");
  if (raw === "大津波警報発表") return t("events.tsunamiMajorTitle");
  if (raw === "津波警報発表") return t("events.tsunamiWarningTitle");
  if (raw === "津波注意報発表") return t("events.tsunamiWatchTitle");
  if (raw === "津波予報解除") return t("events.tsunamiCancelledTitle");
  if (raw === "緊急地震速報 (EEW)") return t("events.eewTitle");

  // Match "地震 <hypocenter> M<mag> 最大震度<scale>"
  const qMatch = raw.match(/^地震\s+(.+?)\s+M([0-9.]+)\s+最大震度(.+)$/);
  if (qMatch) {
    return t("events.quakeTitle", {
      hypocenter: localizeHypocenter(qMatch[1]),
      magnitude: qMatch[2],
      maxScale: localizeScale(qMatch[3]),
    });
  }

  // Match "宇宙天気アラート Kp=<kp> / フレア=<flare>"
  const spMatch = raw.match(/^宇宙天気アラート\s+Kp=([0-9.]+)\s+\/\s+フレア=(.+)$/);
  if (spMatch) {
    return t("events.spaceTitle", { kp: spMatch[1], flare: spMatch[2] });
  }

  // Match "<loc> <radius>km 圏内で落雷検知 (<count>件)"
  const lidMatch = raw.match(/^(.+?)\s+([0-9.]+)km\s+圏内で落雷検知\s+\((\d+)件\)$/);
  if (lidMatch) {
    return t("events.lightningTitle", {
      location: lidMatch[1],
      radius: lidMatch[2],
      count: lidMatch[3],
    });
  }

  const obsMatch = raw.match(/^観測時刻:\s*(.+)$/);
  if (obsMatch) {
    return t("events.lightningDetail", { time: obsMatch[1] });
  }

  return localizeHypocenter(raw);
}
