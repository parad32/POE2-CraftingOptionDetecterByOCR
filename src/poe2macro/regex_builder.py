"""옵션 계열 + 최소 티어 → 게임 검색창용 정규식.

게임 검색창에서 옵션의 정규식은 각 티어의 접사 이름(name)이다.
  예) 목걸이 '정신력 +#' T1 = "여백작의"
"T3 이상"을 고르면 T1~T3 이름을 '|'(OR)로 잇는다.

검색은 부분 일치이므로, 고른 이름이 다른 옵션의 이름이나 옵션 문구 안에 들어 있으면
그 옵션도 함께 강조될 수 있다. 같은 장비 종류 안에서 이런 경우를 찾아 conflicts로 알려준다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from poe2macro.mod_data import ClassMods, Family

META = set(r"\.^$*+?()[]{}|")
RANGE_RE = re.compile(r"\((-?\d+(?:\.\d+)?)—(-?\d+(?:\.\d+)?)\)")


@dataclass
class BuildResult:
    pattern: str
    names: list[str]  # T1부터 고른 티어의 이름
    notes: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)  # 함께 강조될 수 있는 다른 옵션


def escape(text: str) -> str:
    return "".join("\\" + ch if ch in META else ch for ch in text)


def _texts(family: Family) -> list[str]:
    """계열의 검색 대상 문자열: 티어 이름 + 옵션 문구(수치는 범위 그대로)."""
    out = []
    for t in family.tiers:
        out.append(t.name)
        out += [RANGE_RE.sub(lambda m: m.group(1), line) for line in t.text]
    return out


def build(family: Family, min_tier_no: int, mods: ClassMods) -> BuildResult:
    selected = [t for t in family.tiers if t.tier <= min_tier_no] or family.tiers[:1]
    names: list[str] = []
    for t in selected:
        if t.name and t.name not in names:
            names.append(t.name)
    pattern = "|".join(escape(n) for n in names)
    result = BuildResult(pattern, names)
    if not names:
        result.notes.append("이 옵션에는 이름이 없어 정규식을 만들 수 없음")
        return result

    rx = re.compile(pattern)
    lower = [t for t in family.tiers if t.tier > min_tier_no and t.name and rx.search(t.name)]
    if lower:
        result.notes.append("아래 티어도 함께 강조될 수 있음: " + ", ".join(f"T{t.tier} {t.name}" for t in lower))
    for other in mods.families:
        if other.key == family.key:
            continue
        hits = [s for s in _texts(other) if rx.search(s)]
        if hits:
            result.conflicts.append(f"{other.template.replace('|', ' / ')}  ← '{hits[0]}'")
    return result


def join_patterns(patterns: list[str]) -> str:
    return "|".join(p for p in patterns if p)


def quote_for_search(text: str) -> str:
    """공백이 있으면 검색창이 단어로 나누지 않도록 전체를 따옴표로 감쌈 (이미 따옴표가 있으면 그대로)."""
    text = text.strip()
    if not text or '"' in text or " " not in text:
        return text
    return f'"{text}"'
