"""Enrich internal/store/data/municipalities.json.gz with JIS X 0402, ISO3 codes, and Hepburn English names."""

from __future__ import annotations

import gzip
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(ROOT))

from parsers.common_jis import (
    COUNTRY_EN_TO_ISO3,
    PREF_TO_CODE,
    extract_parent_jis,
    normalize_jp_name,
    strip_jis_check_digit,
)
from parsers.xlsx_reader import read_xlsx_sheets

MUNI_PATH = REPO_ROOT / "internal/store/data/municipalities.json.gz"
JIS_XLSX = ROOT / "cache/soumu_jis_codes.xlsx"

HAS_JP_RE = re.compile(r"[\u3000-\u9fff\uff00-\uffef]")

# Official Soumu Excel entries where legacy half-width katakana omitted small yoon kana,
# plus explicit hyphenation/morpheme boundaries.
JIS_KANA_OVERRIDES: dict[str, str] = {
    "06428": "ショウナイマチ",      # 庄内町
    "10421": "ナカノジョウマチ",    # 中之条町
    "12403": "クジュウクリマチ",    # 九十九里町
    "12443": "オンジュクマチ",      # 御宿町
    "12463": "キョナンマチ",        # 鋸南町
    "25384": "リュウオウチョウ",    # 竜王町
    "29426": "コウリョウチョウ",    # 広陵町
    "33586": "シンジョウソン",      # 新庄村
    "47326": "チャタンチョウ",      # 北谷町
}

JIS_ROMAJI_OVERRIDES: dict[str, str] = {
    "01560": "Takinoue-cho",      # 滝上町 (ノ + ウエ, not long o)
    "35305": "Suo-Oshima-cho",    # 周防大島町
}

KANA_DIGRAPHS: dict[str, str] = {
    "キャ": "kya", "キュ": "kyu", "キョ": "kyo",
    "シャ": "sha", "シュ": "shu", "ショ": "sho", "シェ": "she",
    "チャ": "cha", "チュ": "chu", "チョ": "cho", "チェ": "che",
    "ニャ": "nya", "ニュ": "nyu", "ニョ": "nyo",
    "ヒャ": "hya", "ヒュ": "hyu", "ヒョ": "hyo",
    "ミャ": "mya", "ミュ": "myu", "ミョ": "myo",
    "リャ": "rya", "リュ": "ryu", "リョ": "ryo",
    "ギャ": "gya", "ギュ": "gyu", "ギョ": "gyo",
    "ジャ": "ja",  "ジュ": "ju",  "ジョ": "jo",  "ジェ": "je",
    "ヂャ": "ja",  "ヂュ": "ju",  "ヂョ": "jo",
    "ビャ": "bya", "ビュ": "byu", "ビョ": "byo",
    "ピャ": "pya", "ピュ": "pyu", "ピョ": "pyo",
    "ティ": "ti",  "ディ": "di",  "デュ": "du",
    "トゥ": "tu",  "ドゥ": "du",
    "ファ": "fa",  "フィ": "fi",  "フェ": "fe",  "フォ": "fo",
    "ウィ": "wi",  "ウェ": "we",  "ウォ": "wo",
    "ヴァ": "va",  "ヴィ": "vi",  "ヴ": "vu",    "ヴェ": "ve", "ヴォ": "vo",
}

KANA_MONO: dict[str, str] = {
    "ア": "a", "イ": "i", "ウ": "u", "エ": "e", "オ": "o",
    "カ": "ka", "キ": "ki", "ク": "ku", "ケ": "ke", "コ": "ko",
    "サ": "sa", "シ": "shi", "ス": "su", "セ": "se", "ソ": "so",
    "タ": "ta", "チ": "chi", "ツ": "tsu", "テ": "te", "ト": "to",
    "ナ": "na", "ニ": "ni", "ヌ": "nu", "ネ": "ne", "ノ": "no",
    "ハ": "ha", "ヒ": "hi", "フ": "fu", "ヘ": "he", "ホ": "ho",
    "マ": "ma", "ミ": "mi", "ム": "mu", "メ": "me", "モ": "mo",
    "ヤ": "ya", "ユ": "yu", "ヨ": "yo",
    "ラ": "ra", "リ": "ri", "ル": "ru", "レ": "re", "ロ": "ro",
    "ワ": "wa", "ヰ": "i", "ヱ": "e", "ヲ": "o",
    "ガ": "ga", "ギ": "gi", "グ": "gu", "ゲ": "ge", "ゴ": "go",
    "ザ": "za", "ジ": "ji", "ズ": "zu", "ゼ": "ze", "ゾ": "zo",
    "ダ": "da", "ヂ": "ji", "ヅ": "zu", "デ": "de", "ド": "do",
    "バ": "ba", "ビ": "bi", "ブ": "bu", "ベ": "be", "ボ": "bo",
    "パ": "pa", "ピ": "pi", "プ": "pu", "ペ": "pe", "ポ": "po",
    "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o",
    "ヶ": "ka", "ヵ": "ka",
}


def katakana_to_hepburn(kana: str) -> str:
    """Convert full/half-width katakana place name stem to Modified Hepburn English."""
    kana = unicodedata.normalize("NFKC", kana)
    tokens: list[str] = []
    i = 0
    n = len(kana)
    while i < n:
        ch = kana[i]
        if ch in ("・", " ", "　"):
            tokens.append("-")
            i += 1
            continue
        if ch == "ッ":
            tokens.append("SOKUON")
            i += 1
            continue
        if ch == "ン":
            tokens.append("HATSUON")
            i += 1
            continue
        if ch == "ー":
            tokens.append("CHOON")
            i += 1
            continue
        if i + 1 < n and kana[i : i + 2] in KANA_DIGRAPHS:
            tokens.append(KANA_DIGRAPHS[kana[i : i + 2]])
            i += 2
            continue
        if ch in KANA_MONO:
            tokens.append(KANA_MONO[ch])
            i += 1
            continue
        i += 1

    out: list[str] = []
    skip_next = False
    for idx, tok in enumerate(tokens):
        if skip_next:
            skip_next = False
            continue
        nxt = tokens[idx + 1] if idx + 1 < len(tokens) else ""
        if tok == "SOKUON":
            if nxt and nxt not in ("SOKUON", "HATSUON", "CHOON", "-"):
                out.append("t" if nxt.startswith("ch") else nxt[0])
        elif tok == "HATSUON":
            out.append("m" if nxt and nxt[0] in ("b", "m", "p") else "n")
        elif tok == "CHOON":
            pass
        else:
            # Collapse Modified Hepburn long vowels at mora boundaries (o+u -> o, u+u -> u, o+o -> o)
            if tok.endswith("o") and nxt == "u":
                out.append(tok)
                skip_next = True
            elif tok.endswith("u") and nxt == "u":
                out.append(tok)
                skip_next = True
            elif tok == "o" and nxt.startswith("o") and len(nxt) == 1 and idx == 0:
                out.append("o")
                skip_next = True
            else:
                out.append(tok)

    parts = "".join(out).split("-")
    return "-".join(p[:1].upper() + p[1:] for p in parts if p)


def load_jis_lookup() -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Return ((pref_name, normalized_muni_name) -> 5-digit JIS code, jis5 -> normalized katakana)."""
    sheets = read_xlsx_sheets(JIS_XLSX)
    lookup: dict[tuple[str, str], str] = {}
    jis_to_kana: dict[str, str] = {}
    for _sheet_name, rows in sheets.items():
        for row in rows[1:]:
            if len(row) < 3:
                continue
            code5 = strip_jis_check_digit(row[0])
            pref = row[1].strip()
            muni = row[2].strip()
            if not code5 or not pref or not muni:
                continue
            lookup[(pref, normalize_jp_name(muni))] = code5
            if len(row) >= 5 and row[4].strip():
                jis_to_kana[code5] = unicodedata.normalize("NFKC", row[4].strip())
    for code5, override_kana in JIS_KANA_OVERRIDES.items():
        jis_to_kana[code5] = override_kana
    return lookup, jis_to_kana


def romanize_municipality(
    m: dict,
    jis_to_kana: dict[str, str],
    by_jis: dict[str, dict],
) -> str:
    jis = m.get("jisCode", "")
    if jis in JIS_ROMAJI_OVERRIDES:
        return JIS_ROMAJI_OVERRIDES[jis]
    kana = jis_to_kana.get(jis, "")
    if not kana:
        return m.get("nameEn", "")
    name = m.get("name", "")
    parent_jis = m.get("parentJisCode", "")
    if parent_jis and name.endswith("区"):
        parent = by_jis.get(parent_jis)
        parent_kana = jis_to_kana.get(parent_jis, "")
        parent_en = parent.get("nameEn", "") if parent else ""
        ward_kana = kana[len(parent_kana) :] if parent_kana and kana.startswith(parent_kana) else kana
        if ward_kana.endswith("ク"):
            ward_kana = ward_kana[:-1]
        ward_en = katakana_to_hepburn(ward_kana)
        return f"{parent_en} {ward_en}-ku".strip()
    if name.endswith("町"):
        if kana.endswith("チョウ"):
            return f"{katakana_to_hepburn(kana[:-3])}-cho"
        if kana.endswith("マチ"):
            return f"{katakana_to_hepburn(kana[:-2])}-machi"
    if name.endswith("村"):
        if kana.endswith("ムラ"):
            return f"{katakana_to_hepburn(kana[:-2])}-mura"
        if kana.endswith("ソン"):
            return f"{katakana_to_hepburn(kana[:-2])}-son"
    if name.endswith("区") and kana.endswith("ク"):
        return f"{katakana_to_hepburn(kana[:-1])}-ku"
    if name.endswith("市") and kana.endswith("シ"):
        return katakana_to_hepburn(kana[:-1])
    return katakana_to_hepburn(kana)


def main() -> None:
    jis_lookup, jis_to_kana = load_jis_lookup()
    print(f"Loaded {len(jis_lookup)} JIS entries from {JIS_XLSX.name}")

    with gzip.open(MUNI_PATH, "rt", encoding="utf-8") as f:
        munis = json.load(f)

    jp_matched = 0
    jp_unmatched = []
    gl_matched = 0
    gl_unmatched = []

    for m in munis:
        if m.get("group") == "japan":
            pref = m.get("prefecture", "")
            name = m.get("name", "")
            pref_code = PREF_TO_CODE.get(pref, "")
            norm_name = normalize_jp_name(name)
            jis_code = jis_lookup.get((pref, norm_name), "")
            if not jis_code:
                alt = norm_name.replace("大島町", "大島町").replace("市", "市")
                jis_code = jis_lookup.get((pref, alt), "")
            m["countryCode"] = "JPN"
            if pref_code:
                m["prefCode"] = pref_code
            if jis_code:
                m["jisCode"] = jis_code
                parent = extract_parent_jis(name, pref_code, jis_code)
                if parent:
                    m["parentJisCode"] = parent
                jp_matched += 1
            else:
                jp_unmatched.append((m["id"], pref, name))
        else:
            c_en = m.get("countryEn", "")
            iso3 = COUNTRY_EN_TO_ISO3.get(c_en, "")
            if iso3:
                m["countryCode"] = iso3
                gl_matched += 1
            else:
                gl_unmatched.append((m["id"], c_en))

    by_jis = {m["jisCode"]: m for m in munis if m.get("jisCode")}
    romanized_count = 0
    for m in munis:
        if m.get("group") == "japan":
            cur_en = m.get("nameEn", "")
            if not cur_en or HAS_JP_RE.search(cur_en):
                m["nameEn"] = romanize_municipality(m, jis_to_kana, by_jis)
                romanized_count += 1

    remaining_jp = [
        (m["id"], m["name"], m.get("nameEn", ""))
        for m in munis
        if HAS_JP_RE.search(m.get("nameEn", ""))
        or HAS_JP_RE.search(m.get("prefectureEn", ""))
        or HAS_JP_RE.search(m.get("countryEn", ""))
    ]

    print(f"Japan matched: {jp_matched}/{jp_matched + len(jp_unmatched)} (romanized {romanized_count} nameEn)")
    if jp_unmatched:
        print("Japan unmatched samples:", jp_unmatched[:20])
    print(f"Global matched: {gl_matched}/{gl_matched + len(gl_unmatched)}")
    if gl_unmatched:
        print("Global unmatched:", gl_unmatched)
    if remaining_jp:
        print("Remaining Japanese in *En fields:", remaining_jp[:20])

    if jp_unmatched or gl_unmatched or remaining_jp:
        sys.exit(1)

    with gzip.open(MUNI_PATH, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(munis, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Successfully updated {MUNI_PATH}")


if __name__ == "__main__":
    main()
