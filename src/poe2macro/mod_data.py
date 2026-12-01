"""장비 옵션 데이터 로더 (data/mods, 출처 PoE2DB · CC BY-NC-SA 3.0).

- 개발 중: 레포의 data/mods
- 설치본: PyInstaller 번들(sys._MEIPASS)의 data/mods
"""
from __future__ import annotations

import json
import logging
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)

STALE_DAYS = 90

# 데이터 태그(영어) → 화면 표시용 한국어
TAG_LABELS: dict[str, str] = {
    "life": "생명력",
    "mana": "마나",
    "energy_shield": "에너지 보호막",
    "armour": "방어도",
    "evasion": "회피",
    "resistance": "저항",
    "elemental": "원소",
    "fire": "화염",
    "cold": "냉기",
    "lightning": "번개",
    "chaos": "카오스",
    "physical": "물리",
    "damage": "피해",
    "attack": "공격",
    "caster": "주문",
    "speed": "속도",
    "critical": "치명타",
    "attribute": "능력치",
    "ailment": "상태 이상",
    "gem": "젬",
    "minion": "소환수",
    "charm": "부적",
    "curse": "저주",
    "aura": "오라",
}

# 태그 칩 표시 순서 (자주 쓰는 것 먼저)
TAG_ORDER = [
    "life", "mana", "energy_shield", "armour", "evasion", "resistance", "attribute",
    "fire", "cold", "lightning", "chaos", "physical", "elemental",
    "damage", "attack", "caster", "speed", "critical", "ailment", "minion", "gem", "charm", "curse", "aura",
]


def tag_label(tag: str) -> str:
    return TAG_LABELS.get(tag, tag)


def data_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "data" / "mods"
    return Path(__file__).resolve().parents[2] / "data" / "mods"


class ModDataError(Exception):
    """데이터 파일이 없거나 깨짐."""


@dataclass(frozen=True)
class ItemClass:
    group: str
    name: str
    slug: str
    file: str


@dataclass(frozen=True)
class Tier:
    tier: int
    level: int
    name: str
    text: tuple[str, ...]  # 줄별 문구 (수치는 '(lo—hi)' 형태)
    ranges: tuple[tuple[tuple[float, float], ...], ...]  # 줄별 → 숫자별 (lo, hi)
    tags: tuple[str, ...]
    weight: int


@dataclass(frozen=True)
class Family:
    key: str  # 장비 종류 안에서 고유: "prefix:IncreasedLife:생명력 최대치 +#"
    side: str  # "prefix" | "suffix"
    template: str  # 줄 구분 '|', 수치 '#'
    family_ids: tuple[str, ...]
    tiers: tuple[Tier, ...]  # T1(최고)부터

    @property
    def lines(self) -> list[str]:
        return self.template.split("|")

    @property
    def tags(self) -> frozenset[str]:
        return frozenset(t for tier in self.tiers for t in tier.tags)

    @property
    def top_level(self) -> int:
        return self.tiers[0].level if self.tiers else 0

    @property
    def weight(self) -> int:
        return self.tiers[0].weight if self.tiers else 0

    def tier(self, number: int) -> Tier | None:
        return next((t for t in self.tiers if t.tier == number), None)


@dataclass
class ClassMods:
    item_class: ItemClass
    fetched_at: str
    prefix: list[Family] = field(default_factory=list)
    suffix: list[Family] = field(default_factory=list)

    @property
    def families(self) -> list[Family]:
        return self.prefix + self.suffix

    def family(self, key: str) -> Family | None:
        return next((f for f in self.families if f.key == key), None)

    def tags(self) -> list[str]:
        present = {t for f in self.families for t in f.tags}
        ordered = [t for t in TAG_ORDER if t in present]
        return ordered + sorted(present - set(ordered))


@dataclass(frozen=True)
class DataInfo:
    source: str
    license: str
    fetched_at: str

    @property
    def fetched_date(self) -> str:
        return self.fetched_at[:10]

    def is_stale(self, now: datetime | None = None) -> bool:
        try:
            fetched = datetime.fromisoformat(self.fetched_at.replace("Z", "+00:00"))
        except ValueError:
            return False
        now = now or datetime.now(timezone.utc)
        return (now - fetched).days > STALE_DAYS


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ModDataError(f"파일이 없습니다: {path}") from exc
    except (OSError, ValueError) as exc:
        raise ModDataError(f"파일을 읽을 수 없습니다: {path} ({exc})") from exc


@lru_cache(maxsize=1)
def load_index(root: Path | None = None) -> tuple[DataInfo, tuple[ItemClass, ...]]:
    data = _read_json((root or data_dir()) / "index.json")
    try:
        info = DataInfo(data.get("source", ""), data.get("license", ""), data.get("fetched_at", ""))
        classes = tuple(ItemClass(c["group"], c["name"], c["slug"], c["file"]) for c in data["classes"])
    except (KeyError, TypeError) as exc:
        raise ModDataError(f"index.json 형식 오류: {exc}") from exc
    return info, classes


def _tier(raw: dict) -> Tier:
    return Tier(
        tier=int(raw["tier"]),
        level=int(raw.get("level", 0)),
        name=raw.get("name", ""),
        text=tuple(raw.get("text", [])),
        ranges=tuple(tuple((float(lo), float(hi)) for lo, hi in line) for line in raw.get("ranges", [])),
        tags=tuple(raw.get("tags", [])),
        weight=int(raw.get("weight", 0)),
    )


def _family(side: str, raw: dict) -> Family:
    ids = tuple(raw.get("family", []))
    tiers = tuple(sorted((_tier(t) for t in raw.get("tiers", [])), key=lambda t: t.tier))
    return Family(
        key=f"{side}:{'+'.join(ids)}:{raw['template']}",
        side=side,
        template=raw["template"],
        family_ids=ids,
        tiers=tiers,
    )


def _families(side: str, raw_list: list, slug: str) -> list[Family]:
    out = []
    for raw in raw_list:
        fam = _family(side, raw)
        # 문구가 비었거나 티어 문구 줄 수가 템플릿과 다른 항목은 건너뜀 (원본 데이터 오류)
        if not fam.template.strip() or not fam.tiers or any(len(t.text) != len(fam.lines) for t in fam.tiers):
            log.warning("옵션 데이터 건너뜀: %s %s %r", slug, side, fam.template)
            continue
        out.append(fam)
    return out


@lru_cache(maxsize=None)
def load_class(slug: str, root: Path | None = None) -> ClassMods:
    root = root or data_dir()
    _info, classes = load_index(root)
    item_class = next((c for c in classes if c.slug == slug), None)
    if item_class is None:
        raise ModDataError(f"알 수 없는 장비 종류: {slug}")
    data = _read_json(root / item_class.file)
    try:
        return ClassMods(
            item_class=item_class,
            fetched_at=data.get("fetched_at", ""),
            prefix=_families("prefix", data.get("prefix", []), slug),
            suffix=_families("suffix", data.get("suffix", []), slug),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ModDataError(f"{item_class.file} 형식 오류: {exc}") from exc
