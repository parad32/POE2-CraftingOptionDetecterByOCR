"""원본 JSON(poe2db_mods_kr_raw.json)을 IDE에서 다루기 쉬운 장비 종류별 파일로 나눕니다.

사용법:
    python tools/build_mod_data.py data/raw/poe2db_mods_kr_raw.json

출력 (data/mods/):
    index.json              장비 종류 목록 (그룹, 이름, 슬러그, 접두/접미 개수, 파일명)
    mods.json               전체 고유 옵션 사전 (id -> 정보)
    by_class/<slug>.json    장비 종류별 접두어·접미어. 계열(family)별로 묶고 티어 순(T1=최고) 정렬

옵션 한 개의 형식:
    {
      "id": "IncreasedLife13", "tier": 1, "name": "최종형", "level": 80, "weight": 1000,
      "family": ["IncreasedLife"], "tags": ["life"],
      "text": ["생명력 최대치 +(200—214)"],
      "ranges": [[[200, 214]]]      # 줄마다 (최소, 최대) 수치 목록
    }
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

# "(200—214)", "+(1.5—3)", "35%" 같은 수치를 뽑습니다. 범위 구분자는 em dash(—) 또는 하이픈.
_RANGE_RE = re.compile(r"\((-?\d+(?:\.\d+)?)\s*[—–-]\s*(-?\d+(?:\.\d+)?)\)|(-?\d+(?:\.\d+)?)")


def _num(s: str) -> float | int:
    f = float(s)
    return int(f) if f.is_integer() else f


def parse_ranges(line: str) -> list[list[float | int]]:
    ranges = []
    for lo, hi, single in _RANGE_RE.findall(line):
        if lo:
            ranges.append([_num(lo), _num(hi)])
        else:
            ranges.append([_num(single), _num(single)])
    return ranges


def family_key(mod: dict) -> str:
    # 같은 계열이라도 문구 형태가 다르면(예: 감전/냉각/동결 지속시간) 다른 그룹으로 나눕니다.
    template = "|".join(_RANGE_RE.sub("#", t) for t in mod["text"])
    return "+".join(mod["family"]) + "::" + template


def build(raw_path: Path, out_dir: Path) -> None:
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    mods: dict[str, dict] = raw["mods"]

    for m in mods.values():
        m["ranges"] = [parse_ranges(t) for t in m["text"]]

    by_class_dir = out_dir / "by_class"
    by_class_dir.mkdir(parents=True, exist_ok=True)

    index = []
    for cls in raw["classes"]:
        groups: dict[str, dict[str, list]] = {"prefix": defaultdict(list), "suffix": defaultdict(list)}
        for mod_id, weight in cls["mods"]:
            m = mods[mod_id]
            entry = {k: m[k] for k in ("id", "name", "level", "family", "tags", "text", "ranges")}
            entry["weight"] = weight
            groups[m["type"]][family_key(m)].append(entry)

        out_cls = {
            "group": cls["group"],
            "name": cls["name"],
            "slug": cls["slug"],
            "url": cls["url"],
            "source": raw["source"],
            "license": raw["license"],
            "fetched_at": raw["fetched_at"],
        }
        for mod_type in ("prefix", "suffix"):
            families = []
            for key, tiers in groups[mod_type].items():
                tiers.sort(key=lambda e: e["level"], reverse=True)
                for i, t in enumerate(tiers, 1):
                    t["tier"] = i
                families.append({
                    "family": tiers[0]["family"],
                    "template": key.split("::", 1)[1],
                    "tiers": [{"tier": t.pop("tier"), **t} for t in tiers],
                })
            families.sort(key=lambda f: f["template"])
            out_cls[mod_type] = families

        filename = f"{cls['slug']}.json"
        (by_class_dir / filename).write_text(json.dumps(out_cls, ensure_ascii=False, indent=1), encoding="utf-8")
        index.append({
            "group": cls["group"],
            "name": cls["name"],
            "slug": cls["slug"],
            "prefix_families": len(out_cls["prefix"]),
            "suffix_families": len(out_cls["suffix"]),
            "mod_count": len(cls["mods"]),
            "file": f"by_class/{filename}",
        })

    meta = {k: raw[k] for k in ("source", "license", "fetched_at", "language", "note")}
    (out_dir / "index.json").write_text(json.dumps({**meta, "classes": index}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "mods.json").write_text(json.dumps({**meta, "mods": mods}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(index)} item classes, {len(mods)} unique mods -> {out_dir}", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python tools/build_mod_data.py <raw.json> [out_dir]")
    build(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/mods"))
