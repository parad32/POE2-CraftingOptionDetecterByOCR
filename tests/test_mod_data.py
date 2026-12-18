import time
from datetime import datetime, timezone

import pytest

from poe2macro.mod_data import DataInfo, ModDataError, data_dir, load_class, load_index, tag_label

pytestmark = pytest.mark.skipif(not (data_dir() / "index.json").exists(), reason="data/mods 없음")


def test_index_has_all_classes():
    info, classes = load_index()
    assert len(classes) == 60
    assert info.license.startswith("CC BY-NC-SA")
    assert len({c.slug for c in classes}) == 60


def test_every_class_loads_fast():
    _, classes = load_index()
    load_class.cache_clear()
    for c in classes:
        t0 = time.perf_counter()
        mods = load_class(c.slug)
        assert time.perf_counter() - t0 < 0.1, c.slug
        assert mods.prefix or mods.suffix
        keys = [f.key for f in mods.families]
        assert len(keys) == len(set(keys)), f"{c.slug} 계열 키 중복"
        for f in mods.families:
            assert [t.tier for t in f.tiers] == sorted(t.tier for t in f.tiers)
            assert f.tiers[0].tier == 1


def test_body_armour_life_family():
    mods = load_class("Body_Armours_str")
    life = next(f for f in mods.prefix if f.template == "생명력 최대치 +#")
    assert life.tiers[0].ranges == (((225.0, 250.0),),)  # 2026-12 시즌: 200~214 → 225~250
    assert life.top_level == 80
    assert "life" in life.tags
    assert "life" in mods.tags()


def test_unknown_class_raises():
    with pytest.raises(ModDataError):
        load_class("NoSuchClass")


def test_missing_dir_raises(tmp_path):
    load_index.cache_clear()
    try:
        with pytest.raises(ModDataError):
            load_index(tmp_path)
    finally:
        load_index.cache_clear()


def test_tag_labels_cover_data():
    _, classes = load_index()
    tags = {t for c in classes for f in load_class(c.slug).families for t in f.tags}
    assert all(tag_label(t) != t for t in tags), [t for t in tags if tag_label(t) == t]


def test_stale():
    info = DataInfo("", "", "2026-01-01T00:00:00Z")
    assert info.is_stale(datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert not info.is_stale(datetime(2026, 1, 15, tzinfo=timezone.utc))
