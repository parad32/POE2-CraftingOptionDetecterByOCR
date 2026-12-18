"""연속 제작 상태머신.

아이템마다:
  1) 보관함 칸 클릭(집기) → 2) 화폐 탭 위치 → 3) 제작대 칸 클릭(놓기)
  4) 이미 옵션이 있으면 건너뜀, 없으면 Shift+카오스 우클릭 → 제작대 칸에서 MacroEngine 실행
  5) 제작대 칸 클릭(집기) → 인벤토리 첫 칸 클릭(놓기)
  6) 인벤토리(보관함) 열기
  7) 인벤토리 첫 칸 클릭(집기) → 원래 보관함 칸 클릭(놓기)

입력·감지·제작(MacroEngine 실행)은 주입받으므로 테스트에서 가짜로 바꿀 수 있다.
"""
from __future__ import annotations

import enum
import logging
import math
import threading
from dataclasses import dataclass, field
from typing import Callable, Protocol

from poe2macro.macro_engine import RunResult, StopReason

log = logging.getLogger(__name__)

# 좌표 키 → 화면 표시 이름 (순서 = UI 표시 순서)
POINT_LABELS: dict[str, str] = {
    "bench_open": "화폐 탭 위치",
    "bench_slot": "화폐탭 제작대",
    "chaos": "카오스 오브",
    "bag": "인벤토리 첫 칸",
    "stash_open": "보관함 탭",
}


class BatchStop(enum.Enum):
    DONE = "모든 아이템 완료"
    CHAOS_LIMIT = "카오스 사용 한도 도달 (아이템은 제작대에 있음)"
    USER = "사용자 정지"
    MOUSE_MOVED = "마우스 이동으로 정지"
    ERROR = "오류로 정지"


class BatchInput(Protocol):
    def move_to(self, x: int, y: int) -> None: ...
    def left_click(self) -> None: ...
    def right_click(self) -> None: ...
    def shift_down(self) -> None: ...
    def shift_up(self) -> None: ...


@dataclass
class BatchParams:
    cells: list[tuple[int, int]]  # 처리할 아이템의 보관함 클릭 좌표 (순서대로)
    points: dict[str, tuple[int, int]]  # POINT_LABELS의 키
    chaos_limit: int = 500  # 모든 아이템에 걸친 Shift+클릭(카오스) 총 사용 한도
    step_delay_s: float = 0.3  # 단계 사이 대기
    hover_s: float = 0.05  # 커서 이동 후 클릭 전 대기
    stop_on_mouse_move: bool = True
    mouse_tolerance_px: int = 40


@dataclass
class BatchProgress:
    item: int  # 현재 아이템 번호 (1부터)
    total: int
    chaos_used: int
    step: str


@dataclass
class BatchResult:
    reason: BatchStop
    items_done: int
    chaos_used: int
    error: str | None = None
    skipped: int = 0  # 이미 옵션이 있어 카오스를 쓰지 않은 아이템 수
    last_run: RunResult | None = field(default=None, repr=False)


# craft(max_clicks, stop_event, on_clicks) -> RunResult  (MacroEngine.run 래퍼)
CraftFn = Callable[[int, threading.Event, Callable[[int], None]], RunResult]


class _Stop(Exception):
    def __init__(self, reason: BatchStop):
        self.reason = reason


class BatchEngine:
    def __init__(
        self,
        inputs: BatchInput,
        cursor: Callable[[], tuple[int, int]],
        is_lit_now: Callable[[], bool],
        craft: CraftFn,
    ):
        self._in = inputs
        self._cursor = cursor
        self._is_lit_now = is_lit_now
        self._craft = craft
        self._expected: tuple[int, int] | None = None

    def run(
        self,
        params: BatchParams,
        stop_event: threading.Event,
        on_progress: Callable[[BatchProgress], None] | None = None,
        on_item_success: Callable[[int, int], None] | None = None,
    ) -> BatchResult:
        """on_item_success(item, total): 아이템 하나에서 원하는 옵션이 감지됐을 때 (건너뛴 아이템 제외)."""
        total = len(params.cells)
        done = skipped = chaos = 0
        last: RunResult | None = None
        p = params.points
        self._expected = None

        def report(step: str, item: int) -> None:
            if on_progress:
                on_progress(BatchProgress(item, total, chaos, step))

        try:
            for i, cell in enumerate(params.cells):
                n = i + 1
                if chaos >= params.chaos_limit:
                    raise _Stop(BatchStop.CHAOS_LIMIT)
                report("아이템 꺼내기", n)
                self._click(params, stop_event, cell)  # 1) 집기
                self._click(params, stop_event, p["bench_open"])  # 2)
                self._click(params, stop_event, p["bench_slot"])  # 3) 놓기
                self._wait(params, stop_event)

                if self._is_lit_now():  # 4) 이미 원하는 옵션 → 카오스 쓰지 않음
                    skipped += 1
                    report("이미 옵션 있음 — 건너뜀", n)
                else:
                    report("제작 중", n)
                    self._in.shift_down()
                    try:
                        self._click(params, stop_event, p["chaos"], right=True)
                        self._move(params, stop_event, p["bench_slot"])
                        base = chaos

                        def on_clicks(c: int, base=base, n=n) -> None:
                            if on_progress:
                                on_progress(BatchProgress(n, total, base + c, "제작 중"))

                        last = self._craft(params.chaos_limit - chaos, stop_event, on_clicks)
                    finally:
                        self._in.shift_up()
                    chaos += last.clicks
                    if last.reason is StopReason.MAX_CLICKS:
                        raise _Stop(BatchStop.CHAOS_LIMIT)
                    if last.reason is StopReason.USER:
                        raise _Stop(BatchStop.USER)
                    if last.reason is StopReason.MOUSE_MOVED:
                        raise _Stop(BatchStop.MOUSE_MOVED)
                    if last.reason is StopReason.ERROR:
                        return BatchResult(BatchStop.ERROR, done, chaos, last.error, skipped, last)
                    if on_item_success:
                        on_item_success(n, total)
                    self._expected = p["bench_slot"]
                    self._wait(params, stop_event)

                report("완성품 되돌려놓기", n)
                self._click(params, stop_event, p["bench_slot"])  # 5) 집기
                self._click(params, stop_event, p["bag"])  # 놓기
                self._click(params, stop_event, p["stash_open"])  # 6)
                self._click(params, stop_event, p["bag"])  # 7) 집기
                self._click(params, stop_event, cell)  # 원래 칸에 놓기
                done += 1
            report("완료", total)
            return BatchResult(BatchStop.DONE, done, chaos, None, skipped, last)
        except _Stop as stop:
            return BatchResult(stop.reason, done, chaos, None, skipped, last)
        except Exception as exc:  # noqa: BLE001
            log.exception("연속 제작 중 오류")
            return BatchResult(BatchStop.ERROR, done, chaos, str(exc), skipped, last)
        finally:
            try:
                self._in.shift_up()
            except Exception:
                log.exception("Shift 해제 실패")

    # ---- 단계 ----
    def _check(self, params: BatchParams, stop_event: threading.Event) -> None:
        if stop_event.is_set():
            raise _Stop(BatchStop.USER)
        if params.stop_on_mouse_move and self._expected is not None:
            x, y = self._cursor()
            ex, ey = self._expected
            if math.hypot(x - ex, y - ey) > params.mouse_tolerance_px:
                raise _Stop(BatchStop.MOUSE_MOVED)

    def _wait(self, params: BatchParams, stop_event: threading.Event) -> None:
        if stop_event.wait(params.step_delay_s):
            raise _Stop(BatchStop.USER)

    def _move(self, params: BatchParams, stop_event: threading.Event, pt: tuple[int, int]) -> None:
        self._check(params, stop_event)
        self._in.move_to(*pt)
        self._expected = pt
        if stop_event.wait(params.hover_s):
            raise _Stop(BatchStop.USER)

    def _click(self, params: BatchParams, stop_event: threading.Event, pt: tuple[int, int],
               right: bool = False) -> None:
        self._move(params, stop_event, pt)
        self._check(params, stop_event)
        if right:
            self._in.right_click()
        else:
            self._in.left_click()
        self._wait(params, stop_event)
