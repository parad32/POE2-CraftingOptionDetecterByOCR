"""가중치 확률 계산 (옵션 DB 탭)."""
import pytest

from poe2macro.mod_data import load_class
from poe2macro.weights import any_of, chances, family_weight, format_chance, pool


def _family(mods, template):
    return next(f for f in mods.families if f.template == template)


def test_ring_pool_total():
    mods = load_class("Rings")
    bag = pool(mods)
    assert bag.total == 156605
    assert bag.prefix + bag.suffix == bag.total
    assert bag.excluded == 0


def test_single_tier_chance():
    """반지 지능 T1(거장, 가중치 1000)만 원할 때 = 1000 / 156605."""
    mods = load_class("Rings")
    intel = _family(mods, "지능 +#")
    bag, [c] = chances(mods, {intel.key: 1})
    assert c.weight == 1000
    assert c.probability == pytest.approx(1000 / 156605)
    assert c.one_in == pytest.approx(156.605)


def test_min_tier_includes_all_better_tiers():
    mods = load_class("Rings")
    intel = _family(mods, "지능 +#")
    _bag, [c] = chances(mods, {intel.key: 3})
    assert c.weight == sum(t.weight for t in intel.tiers if t.tier <= 3)


def test_fractured_family_removed_from_pool():
    """모든 원소 저항이 분열되어 있으면 5개 티어 전체(4000)가 주머니에서 빠진다."""
    mods = load_class("Rings")
    res = _family(mods, "모든 원소 저항 +#%")
    intel = _family(mods, "지능 +#")
    bag, picked = chances(mods, {intel.key: 1, res.key: 3}, fractured_key=res.key)
    assert bag.excluded == 4000
    assert bag.total == 156605 - 4000
    by = {c.family.key: c for c in picked}
    assert by[intel.key].probability == pytest.approx(1000 / (156605 - 4000))
    assert by[res.key].fractured and by[res.key].probability == 0


def test_item_level_limits_pool_and_picks():
    mods = load_class("Rings")
    intel = _family(mods, "지능 +#")  # T1 거장 Lv74
    bag, [c] = chances(mods, {intel.key: 1}, item_level=70)
    assert c.weight == 0
    assert bag.total == sum(family_weight(f, 70) for f in mods.families)
    assert bag.total < 156605


def test_any_of_and_format():
    mods = load_class("Rings")
    intel = _family(mods, "지능 +#")
    res = _family(mods, "모든 원소 저항 +#%")
    _bag, picked = chances(mods, {intel.key: 1, res.key: 1})
    assert any_of(picked) == pytest.approx((1000 + 800) / 156605)
    assert format_chance(1000 / 156605) == "0.64% (1/157)"
    assert format_chance(0) == "0%"


def test_expected_chaos_orbs():
    from poe2macro.weights import expected_tries, tries_for
    p = 1000 / 156605
    assert expected_tries(p) == pytest.approx(156.605)
    n = tries_for(p, 0.9)
    assert 1 - (1 - p) ** n >= 0.9 > 1 - (1 - p) ** (n - 1)
    assert expected_tries(0) is None and tries_for(0) is None
    assert tries_for(1.0) == 1
