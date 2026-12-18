"""자동 클릭 상태머신.

순서 보장(M-3): 캡처 → 판정 → (미감지일 때만) 클릭 → 화면 갱신 대기 → 캡처 ...
판정과 클릭이 하나의 스레드에서 직렬로 실행되므로, 감지된 프레임 이후에 클릭이 나갈 수 없다.
"""
from __future__ import annotations

import enum
import logging
import math
import threading
import time
from dataclasses import dataclass
from typing import Callable, Protocol

import numpy as np

from poe2macro.detector import Metrics

log = logging.getLogger(__name__)


class StopReason(enum.Enum):
    DETECTED = "옵션 감지!"
    ALREADY_LIT = "시작할 때 이미 빛나고 있음"
    USER = "사용자 정지"
    MAX_CLICKS = "최대 클릭 수 도달"
    MOUSE_MOVED = "마우스 이동으로 정지"
    ERROR = "오류로 정지"


class InputBackend(Protocol):
    def shift_down(self) -> None: ...
    def shift_up(self) -> None: ...
    def left_click(self) -> None: ...


@dataclass
class EngineParams:
    click_interval_s: float = 0.15  # 클릭 간 최소 간격
    max_wait_s: float = 1.0  # 클릭 후 화면 갱신을 기다리는 최대 시간
    max_clicks: int | None = 500  # None = 제한 없음
    stop_on_mouse_move: bool = True
    mouse_tolerance_px: int = 40
    poll_s: float = 0.015  # 화면 갱신 확인 주기
    confirm_s: float = 0.0  # 점등이 이 시간 동안 유지돼야 감지로 인정 (0 = 바로 인정)
    confirm_poll_s: float = 0.03  # 점등 확인 중 캡처 주기


@dataclass
class RunResult:
    reason: StopReason
    clicks: int
    metrics: Metrics | None
    error: str | None = None


def confirm_lit(
    grab: Callable[[], np.ndarray],
    detect: Callable[[np.ndarray], tuple[bool, Metrics]],
    confirm_s: float,
    poll_s: float,
    stop_event: threading.Event,
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[bool, Metrics | None]:
    """점등이 confirm_s 동안 계속 유지되는지 확인 (클릭하지 않고 지켜보기만 함).

    테두리 깜빡임(약 1.4초 주기, 밝은 구간 0.3~0.5초)은 중간에 어두워지므로 False.
    실제 옵션 일치 발광은 계속 밝으므로 True. 정지 요청이 오면 그 시점까지의 결과로 True.
    """
    metrics: Metrics | None = None
    t0 = clock()
    while clock() - t0 < confirm_s:
        if stop_event.wait(poll_s):
            return True, metrics
        lit, metrics = detect(grab())
        if not lit:
            return False, metrics
    return True, metrics


class MacroEngine:
    def __init__(
        self,
        grab: Callable[[], np.ndarray],
        detect: Callable[[np.ndarray], tuple[bool, Metrics]],
        changed: Callable[[np.ndarray, np.ndarray], bool],
        inputs: InputBackend,
        cursor: Callable[[], tuple[int, int]],
        clock: Callable[[], float] = time.perf_counter,
    ):
        self._grab = grab
        self._detect = detect
        self._changed = changed
        self._inputs = inputs
        self._cursor = cursor
        self._clock = clock

    def run(
        self,
        params: EngineParams,
        stop_event: threading.Event,
        on_progress: Callable[[int, Metrics], None] | None = None,
    ) -> RunResult:
        clicks = 0
        metrics: Metrics | None = None
        start_pos = self._cursor()
        self._inputs.shift_down()
        try:
            while True:
                if stop_event.is_set():
                    return RunResult(StopReason.USER, clicks, metrics)

                # 1) 인식
                frame = self._grab()
                lit, metrics = self._detect(frame)
                if on_progress:
                    on_progress(clicks, metrics)

                # 2) 감지 → 점등 유지 확인 후 클릭하지 않고 종료 (확인 중에도 클릭하지 않음)
                if lit:
                    held, m2 = confirm_lit(self._grab, self._detect, params.confirm_s, params.confirm_poll_s,
                                           stop_event, self._clock)
                    metrics = m2 or metrics
                    if held:
                        if stop_event.is_set():
                            return RunResult(StopReason.USER, clicks, metrics)
                        reason = StopReason.DETECTED if clicks else StopReason.ALREADY_LIT
                        return RunResult(reason, clicks, metrics)
                    if on_progress:
                        on_progress(clicks, metrics)
                    continue  # 깜빡임이었음 → 다시 인식부터

                # 3) 정지 조건 확인
                if stop_event.is_set():
                    return RunResult(StopReason.USER, clicks, metrics)
                if params.max_clicks is not None and clicks >= params.max_clicks:
                    return RunResult(StopReason.MAX_CLICKS, clicks, metrics)
                if params.stop_on_mouse_move and self._mouse_moved(start_pos, params.mouse_tolerance_px):
                    return RunResult(StopReason.MOUSE_MOVED, clicks, metrics)

                # 4) 미감지 확인된 프레임 직후에만 클릭
                self._inputs.left_click()
                clicks += 1

                # 5) 최소 간격 대기 후, 화면이 갱신될 때까지(최대 max_wait) 대기
                t0 = self._clock()
                if stop_event.wait(params.click_interval_s):
                    continue  # 루프 처음에서 USER 정지 처리
                while self._clock() - t0 < params.max_wait_s:
                    if self._changed(frame, self._grab()):
                        break
                    if stop_event.wait(params.poll_s):
                        break
        except Exception as exc:  # noqa: BLE001 - 어떤 오류든 정지 후 보고
            log.exception("매크로 실행 중 오류")
            return RunResult(StopReason.ERROR, clicks, metrics, error=str(exc))
        finally:
            try:
                self._inputs.shift_up()
            except Exception:
                log.exception("Shift 해제 실패")

    def _mouse_moved(self, start: tuple[int, int], tolerance: int) -> bool:
        x, y = self._cursor()
        return math.hypot(x - start[0], y - start[1]) > tolerance
