"""Common JIS X 0402 municipality code and ISO 3166-1 alpha-3 mapping helpers."""

from __future__ import annotations

import re
import unicodedata

# 2-digit JIS prefecture code mapping
PREF_TO_CODE: dict[str, str] = {
    "北海道": "01", "青森県": "02", "岩手県": "03", "宮城県": "04", "秋田県": "05",
    "山形県": "06", "福島県": "07", "茨城県": "08", "栃木県": "09", "群馬県": "10",
    "埼玉県": "11", "千葉県": "12", "東京都": "13", "神奈川県": "14", "新潟県": "15",
    "富山県": "16", "石川県": "17", "福井県": "18", "山梨県": "19", "長野県": "20",
    "岐阜県": "21", "静岡県": "22", "愛知県": "23", "三重県": "24", "滋賀県": "25",
    "京都府": "26", "大阪府": "27", "兵庫県": "28", "奈良県": "29", "和歌山県": "30",
    "鳥取県": "31", "島根県": "32", "岡山県": "33", "広島県": "34", "山口県": "35",
    "徳島県": "36", "香川県": "37", "愛媛県": "38", "高知県": "39", "福岡県": "40",
    "佐賀県": "41", "長崎県": "42", "熊本県": "43", "大分県": "44", "宮崎県": "45",
    "鹿児島県": "46", "沖縄県": "47",
}

CODE_TO_PREF: dict[str, str] = {v: k for k, v in PREF_TO_CODE.items()}

# Designated city (政令指定都市) 5-digit parent JIS codes
DESIGNATED_CITIES: dict[str, str] = {
    "札幌市": "01100", "仙台市": "04100", "さいたま市": "11100", "千葉市": "12100",
    "横浜市": "14100", "川崎市": "14130", "相模原市": "14150", "新潟市": "15100",
    "静岡市": "22100", "浜松市": "22130", "名古屋市": "23100", "京都市": "26100",
    "大阪市": "27100", "堺市": "27140", "神戸市": "28100", "岡山市": "33100",
    "広島市": "34100", "北九州市": "40100", "福岡市": "40130", "熊本市": "43100",
}

# ISO 3166-1 alpha-3 mapping for all countries in municipalities.json.gz
COUNTRY_EN_TO_ISO3: dict[str, str] = {
    "Japan": "JPN",
    "Argentina": "ARG", "Australia": "AUS", "Austria": "AUT", "Bangladesh": "BGD",
    "Belgium": "BEL", "Brazil": "BRA", "Cambodia": "KHM", "Canada": "CAN",
    "Chile": "CHL", "China": "CHN", "Colombia": "COL", "Czechia": "CZE",
    "Denmark": "DNK", "Egypt": "EGY", "Ethiopia": "ETH", "Fiji": "FJI",
    "Finland": "FIN", "France": "FRA", "Germany": "DEU", "Ghana": "GHA",
    "Greece": "GRC", "Hong Kong": "HKG", "Hungary": "HUN", "Iceland": "ISL",
    "India": "IND", "Indonesia": "IDN", "Ireland": "IRL", "Israel": "ISR",
    "Italy": "ITA", "Kazakhstan": "KAZ", "Kenya": "KEN", "Malaysia": "MYS",
    "Mexico": "MEX", "Mongolia": "MNG", "Morocco": "MAR", "Myanmar": "MMR",
    "Nepal": "NPL", "Netherlands": "NLD", "New Zealand": "NZL", "Nigeria": "NGA",
    "Norway": "NOR", "Pakistan": "PAK", "Peru": "PER", "Philippines": "PHL",
    "Poland": "POL", "Portugal": "PRT", "Qatar": "QAT", "Saudi Arabia": "SAU",
    "Singapore": "SGP", "South Africa": "ZAF", "South Korea": "KOR", "Spain": "ESP",
    "Sri Lanka": "LKA", "Sweden": "SWE", "Switzerland": "CHE", "Taiwan": "TWN",
    "Thailand": "THA", "Turkey": "TUR", "UAE": "ARE", "UK": "GBR",
    "USA": "USA", "Uzbekistan": "UZB", "Vietnam": "VNM",
}

_GUN_PREFIX_RE = re.compile(r"^[^都道府県]+?郡\s*")


def normalize_jp_name(name: str) -> str:
    """Normalize Japanese municipality name for matching across statistical datasets."""
    s = unicodedata.normalize("NFKC", name or "").strip()
    s = s.replace(" ", "").replace("\u3000", "")
    # Remove gun (郡) prefix if present, e.g. "石狩郡当別町" -> "当別町"
    s = _GUN_PREFIX_RE.sub("", s)
    # Normalize common kanji variants
    s = s.replace("ヶ", "ケ").replace("ヵ", "カ").replace("龍", "竜").replace("檜", "桧")
    s = s.replace("澤", "沢").replace("邊", "辺").replace("邉", "辺").replace("櫻", "桜")
    s = s.replace("廣", "広").replace("國", "国").replace("濱", "浜").replace("竈", "釜").replace("檮", "梼")
    return s


def strip_jis_check_digit(code: str) -> str:
    """Convert 5- or 6-digit JIS municipality code to canonical 5-digit code."""
    digits = re.sub(r"\D", "", str(code or ""))
    if len(digits) == 6:
        return digits[:5]
    if len(digits) == 5:
        return digits
    if len(digits) == 4:
        return "0" + digits
    return digits


def extract_parent_jis(name: str, pref_code: str, jis_code: str) -> str:
    """Return parent designated-city 5-digit JIS code if the municipality is a ward."""
    if not pref_code or pref_code == "13":  # Tokyo 23 wards are independent municipalities
        return ""
    for city_name, city_code in DESIGNATED_CITIES.items():
        if name.startswith(city_name) and name != city_name and jis_code != city_code:
            return city_code
    return ""
