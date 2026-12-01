import re

import pytest

from poe2macro.mod_data import data_dir, load_class, load_index
from poe2macro.regex_builder import build, escape, join_patterns, quote_for_search

needs_data = pytest.mark.skipif(not (data_dir() / "index.json").exists(), reason="data/mods 없음")


def _family(mods, template, side=None):
    return next(f for f in mods.families if f.template == template and (side is None or f.side == side))


@needs_data
def test_amulet_spirit_t1_is_name():
    mods = load_class("Amulets")
    spirit = _family(mods, "정신력 +#", "prefix")
    assert build(spirit, 1, mods).pattern == "여백작의"


@needs_data
def test_min_tier_joins_upper_tier_names():
    mods = load_class("Amulets")
    spirit = _family(mods, "정신력 +#", "prefix")
    r = build(spirit, 3, mods)
    assert r.pattern == "여백작의|여후작의|여자작의"
    assert r.names == ["여백작의", "여후작의", "여자작의"]


@needs_data
def test_pattern_matches_selected_names_only():
    mods = load_class("Body_Armours_str")
    life = _family(mods, "생명력 최대치 +#")
    r = build(life, 2, mods)
    rx = re.compile(r.pattern)
    assert rx.search(life.tier(1).name) and rx.search(life.tier(2).name)
    for t in life.tiers[2:]:
        if not any(n in t.name for n in r.names):
            assert not rx.search(t.name)


@needs_data
def test_substring_names_reported_as_conflict():
    """짧은 이름이 다른 옵션 이름에 포함되면 경고해야 함 (검색은 부분 일치)."""
    _, classes = load_index()
    found = False
    for c in classes:
        mods = load_class(c.slug)
        for f in mods.families:
            for t in f.tiers:
                others = [o for o in mods.families if o.key != f.key
                          for ot in o.tiers if t.name and t.name in ot.name]
                if others:
                    r = build(f, t.tier, mods)
                    assert r.conflicts, (c.slug, t.name)
                    found = True
                    break
            if found:
                break
        if found:
            break
    assert found


@needs_data
def test_every_family_builds():
    _, classes = load_index()
    for c in classes:
        mods = load_class(c.slug)
        for f in mods.families:
            r = build(f, f.tiers[-1].tier, mods)
            assert r.pattern, (c.slug, f.template)
            re.compile(r.pattern)


def test_escape():
    assert escape("a+b(c)") == r"a\+b\(c\)"
    assert escape("여백작의") == "여백작의"


def test_quote_for_search():
    assert quote_for_search("빛을 뿜는|여백작의") == '"빛을 뿜는|여백작의"'
    assert quote_for_search("abc|def") == "abc|def"
    assert quote_for_search('"이미 따옴표"') == '"이미 따옴표"'
    assert quote_for_search("  ") == ""


def test_join_patterns():
    assert join_patterns(["a", "", "b"]) == "a|b"
