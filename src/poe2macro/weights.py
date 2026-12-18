"""옵션 가중치 확률 계산 (옵션 DB 탭).

모델: 장비 한 종류의 모든 접두어·접미어 티어가 각자 가중치만큼의 공이 들어 있는 주머니에서 공 1개를 뽑는다.
  - 원하는 옵션(계열의 T1 ~ 선택한 최소 티어)이 나올 확률 = 그 티어들 가중치 합 / 주머니 전체
  - 아이템 레벨보다 높은 레벨의 티어는 붙을 수 없으므로 주머니에서 뺀다
  - 분열된 계열은 이미 아이템에 붙어 있고 같은 계열은 한 아이템에 하나뿐이므로,
    그 계열의 모든 티어를 주머니에서 뺀다

가중치는 PoE2DB의 추정값이라 실제 게임 확률과 다를 수 있다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from poe2macro.mod_data import ClassMods, Family


@dataclass(frozen=True)
class Pool:
    prefix: int  # 접두어 가중치 합
    suffix: int  # 접미어 가중치 합
    excluded: int  # 분열로 뺀 가중치
    item_level: int

    @property
    def total(self) -> int:
        return self.prefix + self.suffix


@dataclass(frozen=True)
class PickChance:
    family: Family
    min_tier: int
    weight: int  # 원하는 티어들 가중치 합
    probability: float  # 0~1
    fractured: bool  # 분열된 계열 (이미 아이템에 있음)

    @property
    def one_in(self) -> float | None:
        """평균 몇 번에 한 번 (확률의 역수)."""
        return 1 / self.probability if self.probability > 0 else None


def family_weight(family: Family, item_level: int = 100, min_tier: int | None = None) -> int:
    """계열의 가중치 합. min_tier를 주면 T1 ~ min_tier만."""
    return sum(t.weight for t in family.tiers
               if t.level <= item_level and (min_tier is None or t.tier <= min_tier))


def pool(mods: ClassMods, item_level: int = 100, fractured_key: str | None = None) -> Pool:
    pre = suf = excluded = 0
    for f in mods.families:
        w = family_weight(f, item_level)
        if f.key == fractured_key:
            excluded += w
            continue
        if f.side == "prefix":
            pre += w
        else:
            suf += w
    return Pool(pre, suf, excluded, item_level)


def chances(mods: ClassMods, picks: dict[str, int], item_level: int = 100,
            fractured_key: str | None = None) -> tuple[Pool, list[PickChance]]:
    """picks: {계열 key: 최소 티어}. 계열이 없어진 선택은 건너뜀."""
    bag = pool(mods, item_level, fractured_key)
    out = []
    for key, min_tier in picks.items():
        family = mods.family(key)
        if family is None:
            continue
        fractured = key == fractured_key
        w = 0 if fractured else family_weight(family, item_level, min_tier)
        p = w / bag.total if bag.total else 0.0
        out.append(PickChance(family, min_tier, w, p, fractured))
    return bag, out


def any_of(items: list[PickChance]) -> float:
    """선택한 옵션 중 하나가 나올 확률 (공 1개 기준: 서로 겹치지 않으므로 합)."""
    return sum(c.probability for c in items)


def format_chance(p: float) -> str:
    if p <= 0:
        return "0%"
    pct = p * 100
    text = f"{pct:.2f}%" if pct >= 0.1 else f"{pct:.3f}%"
    return f"{text} (1/{1 / p:,.0f})"


def expected_tries(p: float) -> float | None:
    """원하는 결과가 나올 때까지 평균 시도 횟수 (기하분포 평균 = 1/p)."""
    return 1 / p if p > 0 else None


def tries_for(p: float, confidence: float = 0.9) -> int | None:
    """confidence 확률로 그 안에 나오는 시도 횟수: 1 - (1-p)^n >= confidence 인 가장 작은 n."""
    if p <= 0:
        return None
    if p >= 1:
        return 1
    return max(1, math.ceil(math.log(1 - confidence) / math.log(1 - p)))
