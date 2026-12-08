"""연속 제작: 12x12 보관함 격자에서 아이템별 클릭 좌표 계산.

아이템은 왼쪽 위 칸부터 빈틈없이 '세로 우선'(한 열을 위→아래로 채운 뒤 오른쪽 열)으로
놓여 있다고 가정한다.
"""
from __future__ import annotations

from dataclasses import dataclass

from poe2macro.config import Region

GRID = 12
ITEM_SIZES: list[tuple[int, int]] = [(w, h) for w in (1, 2) for h in (1, 2, 3, 4)]  # (가로, 세로)


@dataclass(frozen=True)
class Slot:
    index: int  # 처리 순서 (0부터)
    col: int  # 왼쪽 위 칸의 열 (0~11)
    row: int  # 왼쪽 위 칸의 행 (0~11)
    w: int
    h: int


def max_items(w: int, h: int) -> int:
    return (GRID // w) * (GRID // h)


def slots(w: int, h: int, count: int) -> list[Slot]:
    """격자 칸 단위 위치. count가 최대 개수를 넘으면 최대 개수까지만."""
    per_col = GRID // h
    n = max(0, min(count, max_items(w, h)))
    return [Slot(k, (k // per_col) * w, (k % per_col) * h, w, h) for k in range(n)]


def slot_center(grid: Region, slot: Slot) -> tuple[int, int]:
    """아이템이 차지하는 영역의 중심 (화면 좌표)."""
    cw, ch = grid.w / GRID, grid.h / GRID
    x = grid.x + (slot.col + slot.w / 2) * cw
    y = grid.y + (slot.row + slot.h / 2) * ch
    return round(x), round(y)


def click_points(grid: Region, w: int, h: int, count: int) -> list[tuple[int, int]]:
    return [slot_center(grid, s) for s in slots(w, h, count)]
