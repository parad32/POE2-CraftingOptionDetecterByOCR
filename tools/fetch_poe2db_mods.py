"""poe2db.tw에서 장비류의 기본(normal) 접두어·접미어 데이터를 받아 원본 JSON 하나로 저장합니다.

사용법:
    python tools/fetch_poe2db_mods.py                       # data/raw/poe2db_mods_kr_raw.json 생성
    python tools/fetch_poe2db_mods.py --out other.json --delay 2

받은 원본은 tools/build_mod_data.py 로 장비 종류별 파일로 나눕니다.

데이터 출처: https://poe2db.tw (CC BY-NC-SA 3.0). 비상업적 용도로만 사용하고 출처를 표기하세요.
요청 간격(--delay)을 1초 이상으로 두고, 리그가 바뀔 때 정도만 실행하세요.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://poe2db.tw/kr/"
USER_AGENT = "POE2-CraftingOptionDetecter/0.1 (personal, non-commercial; +https://github.com/parad32/POE2-CraftingOptionDetecterByOCR)"

# (그룹, 한글 이름, poe2db 슬러그)
ITEM_CLASSES: list[tuple[str, str, str]] = [
    ("한손 무기", "클로", "Claws"),
    ("한손 무기", "단검", "Daggers"),
    ("한손 무기", "마법봉", "Wands"),
    ("한손 무기", "한손 검", "One_Hand_Swords"),
    ("한손 무기", "한손 도끼", "One_Hand_Axes"),
    ("한손 무기", "한손 철퇴", "One_Hand_Maces"),
    ("한손 무기", "셉터", "Sceptres"),
    ("한손 무기", "창", "Spears"),
    ("한손 무기", "도리깨", "Flails"),
    ("양손 무기", "활", "Bows"),
    ("양손 무기", "지팡이", "Staves"),
    ("양손 무기", "양손 검", "Two_Hand_Swords"),
    ("양손 무기", "양손 도끼", "Two_Hand_Axes"),
    ("양손 무기", "양손 철퇴", "Two_Hand_Maces"),
    ("양손 무기", "육척봉", "Quarterstaves"),
    ("양손 무기", "쇠뇌", "Crossbows"),
    ("양손 무기", "덫", "Traps"),
    ("양손 무기", "부적", "Talismans"),
    ("장신구", "목걸이", "Amulets"),
    ("장신구", "반지", "Rings"),
    ("장신구", "허리띠", "Belts"),
    ("장갑", "장갑(str)", "Gloves_str"),
    ("장갑", "장갑(dex)", "Gloves_dex"),
    ("장갑", "장갑(int)", "Gloves_int"),
    ("장갑", "장갑(str_dex)", "Gloves_str_dex"),
    ("장갑", "장갑(str_int)", "Gloves_str_int"),
    ("장갑", "장갑(dex_int)", "Gloves_dex_int"),
    ("장화", "장화(str)", "Boots_str"),
    ("장화", "장화(dex)", "Boots_dex"),
    ("장화", "장화(int)", "Boots_int"),
    ("장화", "장화(str_dex)", "Boots_str_dex"),
    ("장화", "장화(str_int)", "Boots_str_int"),
    ("장화", "장화(dex_int)", "Boots_dex_int"),
    ("갑옷", "갑옷(str)", "Body_Armours_str"),
    ("갑옷", "갑옷(dex)", "Body_Armours_dex"),
    ("갑옷", "갑옷(int)", "Body_Armours_int"),
    ("갑옷", "갑옷(str_dex)", "Body_Armours_str_dex"),
    ("갑옷", "갑옷(str_int)", "Body_Armours_str_int"),
    ("갑옷", "갑옷(dex_int)", "Body_Armours_dex_int"),
    ("갑옷", "갑옷(str_dex_int)", "Body_Armours_str_dex_int"),
    ("투구", "투구(str)", "Helmets_str"),
    ("투구", "투구(dex)", "Helmets_dex"),
    ("투구", "투구(int)", "Helmets_int"),
    ("투구", "투구(str_dex)", "Helmets_str_dex"),
    ("투구", "투구(str_int)", "Helmets_str_int"),
    ("투구", "투구(dex_int)", "Helmets_dex_int"),
    ("보조 장비", "화살통", "Quivers"),
    ("보조 장비", "거대 방패", "Tower_Shields"),
    ("보조 장비", "타지", "Targes"),
    ("보조 장비", "버클러", "Bucklers"),
    ("보조 장비", "문양 방패", "Crest_Shields"),
    ("보조 장비", "집중구", "Foci"),
    ("주얼", "루비", "Ruby"),
    ("주얼", "에메랄드", "Emerald"),
    ("주얼", "사파이어", "Sapphire"),
    ("주얼", "다이아몬드", "Diamond"),
    ("주얼", "오래된 루비", "Time-Lost_Ruby"),
    ("주얼", "오래된 에메랄드", "Time-Lost_Emerald"),
    ("주얼", "오래된 사파이어", "Time-Lost_Sapphire"),
    ("주얼", "오래된 다이아몬드", "Time-Lost_Diamond"),
]

GEN_TYPES = {"1": "prefix", "2": "suffix"}
_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_DATA_TAG_RE = re.compile(r'data-tag="([^"]+)"')


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def extract_modsview_json(page_html: str) -> dict:
    """페이지 HTML에서 `new ModsView({...})` 인자 JSON을 꺼냅니다."""
    marker = "new ModsView("
    start = page_html.find(marker)
    if start < 0:
        raise ValueError("ModsView 데이터를 찾지 못했습니다 (사이트 구조 변경 가능성)")
    start += len(marker)
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(page_html, start)
    return obj


def html_to_lines(fragment: str) -> list[str]:
    text = _BR_RE.sub("\n", fragment or "")
    text = html.unescape(_TAG_RE.sub("", text))
    return [" ".join(line.split()) for line in text.split("\n") if line.strip()]


def mod_id_from_hover(hover: str) -> str:
    """옵션 고유 ID. 같은 옵션은 장비 종류가 달라도 같은 값이 나온다.

    - 예전 형식: "?s=Data%5CMods%2FIncreasedLife13" -> "IncreasedLife13"
    - 2026-12 형식: "https://cdn.poe2db.tw/cache2/kr/Poe_Data_Mods_hover/<해시>" -> "<해시>"
    """
    value = urllib.parse.unquote(hover or "").removeprefix("?s=")
    return value.split("\\")[-1].split("/")[-1]


def crawl(delay: float) -> dict:
    mods: dict[str, dict] = {}
    classes: list[dict] = []
    for i, (group, name, slug) in enumerate(ITEM_CLASSES, 1):
        url = f"{BASE_URL}{slug}"
        print(f"[{i}/{len(ITEM_CLASSES)}] {name} ({slug})", file=sys.stderr)
        data = extract_modsview_json(fetch(url))
        entries = []
        for m in data.get("normal", []):
            mod_type = GEN_TYPES.get(m.get("ModGenerationTypeID"))
            if mod_type is None:
                continue
            mod_id = mod_id_from_hover(m.get("hover", ""))
            if mod_id not in mods:
                mods[mod_id] = {
                    "id": mod_id,
                    "type": mod_type,
                    "name": m.get("Name", "").removeprefix("- "),
                    "level": int(m.get("Level", 0)),
                    "family": m.get("ModFamilyList") or [],
                    "text": html_to_lines(m.get("str", "")),
                    "tags": [t for h in m.get("mod_no") or [] for t in _DATA_TAG_RE.findall(h)],
                }
            entries.append([mod_id, int(m.get("DropChance", 0))])
        classes.append({
            "group": group,
            "name": name,
            "slug": slug,
            "url": f"{url}#ModifiersCalc",
            "mods": entries,
        })
        if i < len(ITEM_CLASSES):
            time.sleep(delay)
    return {
        "source": "https://poe2db.tw/kr/Modifiers",
        "license": "CC BY-NC-SA 3.0 (poe2db.tw)",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "language": "kr",
        "note": "normal (기본) prefix/suffix only. weight is per item class (poe2db estimate).",
        "mods": mods,
        "classes": classes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="data/raw/poe2db_mods_kr_raw.json")
    parser.add_argument("--delay", type=float, default=1.5, help="요청 간격(초), 1 이상 권장")
    args = parser.parse_args()

    result = crawl(max(args.delay, 1.0))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(f"saved {out} — {len(result['mods'])} unique mods, {len(result['classes'])} item classes", file=sys.stderr)


if __name__ == "__main__":
    main()
