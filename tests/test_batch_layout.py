from poe2macro.batch_layout import ITEM_SIZES, click_points, max_items, slots
from poe2macro.config import Region

GRID = Region(100, 200, 600, 600)  # 칸 하나 = 50px


def test_sizes():
    assert len(ITEM_SIZES) == 8
    assert (1, 1) in ITEM_SIZES and (2, 4) in ITEM_SIZES


def test_max_items():
    assert max_items(1, 1) == 144
    assert max_items(2, 4) == 18
    assert max_items(1, 3) == 48
    assert max_items(2, 1) == 72


def test_column_major_1x1():
    s = slots(1, 1, 14)
    assert (s[0].col, s[0].row) == (0, 0)
    assert (s[1].col, s[1].row) == (0, 1)  # 세로 우선
    assert (s[11].col, s[11].row) == (0, 11)
    assert (s[12].col, s[12].row) == (1, 0)


def test_2x4_positions_and_centers():
    s = slots(2, 4, 4)
    assert [(x.col, x.row) for x in s] == [(0, 0), (0, 4), (0, 8), (2, 0)]
    pts = click_points(GRID, 2, 4, 4)
    assert pts[0] == (100 + 50, 200 + 100)  # 2칸 × 4칸의 중심
    assert pts[3] == (100 + 150, 200 + 100)


def test_count_clamped():
    assert len(slots(2, 4, 100)) == 18
    assert len(slots(1, 1, 0)) == 0


def test_1x3_leaves_no_gap():
    # 세로 12칸에 1x3은 4개 → 다음 열
    s = slots(1, 3, 5)
    assert [(x.col, x.row) for x in s] == [(0, 0), (0, 3), (0, 6), (0, 9), (1, 0)]
