import threading
import time

import numpy as np
import pytest

from poe2macro.detector import Metrics
from poe2macro.macro_engine import EngineParams, MacroEngine, StopReason

LIT = 255


def frame(value: int) -> np.ndarray:
    return np.full((4, 4, 3), value, dtype=np.uint8)


class FakeGame:
    """클릭하면 lag 번의 캡처 이후에 다음 결과 화면이 나타나는 가짜 게임."""

    def __init__(self, results: list[int], lag: int = 0):
        self.results = list(results)  # 클릭마다 나올 결과 (첫 값은 초기 화면)
        self.screen = frame(self.results.pop(0))
        self.lag = lag
        self.pending: tuple[int, np.ndarray] | None = None
        self.events: list[str] = []
        self.cursor = (100, 100)
        self.fail_on_click = False

    # 캡처
    def grab(self) -> np.ndarray:
        if self.pending is not None:
            remaining, nxt = self.pending
            if remaining <= 0:
                self.screen, self.pending = nxt, None
            else:
                self.pending = (remaining - 1, nxt)
        self.events.append(f"grab:{int(self.screen[0, 0, 0])}")
        return self.screen.copy()

    # 입력
    def shift_down(self):
        self.events.append("shift_down")

    def shift_up(self):
        self.events.append("shift_up")

    def left_click(self):
        if self.fail_on_click:
            raise RuntimeError("boom")
        self.events.append("click")
        if self.results:
            self.pending = (self.lag, frame(self.results.pop(0)))

    @property
    def clicks(self) -> int:
        return self.events.count("click")


def detect(f: np.ndarray):
    lit = int(f[0, 0, 0]) == LIT
    return lit, Metrics(glow_ratio=1.0 if lit else 0.0, brightness=0.0)


def changed(a, b) -> bool:
    return not np.array_equal(a, b)


def make_engine(game: FakeGame) -> MacroEngine:
    return MacroEngine(game.grab, detect, changed, game, lambda: game.cursor)


FAST = EngineParams(click_interval_s=0.001, max_wait_s=0.2, poll_s=0.001)


def run(game: FakeGame, params: EngineParams = FAST, stop: threading.Event | None = None, cb=None):
    return make_engine(game).run(params, stop or threading.Event(), cb)


def test_stops_on_detection_without_extra_click():
    game = FakeGame([10, 20, 30, LIT])
    result = run(game)
    assert result.reason is StopReason.DETECTED
    assert result.clicks == 3
    # 감지된 화면 이후에는 클릭이 하나도 없어야 함
    lit_idx = game.events.index(f"grab:{LIT}")
    assert "click" not in game.events[lit_idx:]
    assert game.events[0] == "shift_down" and game.events[-1] == "shift_up"


@pytest.mark.parametrize("lag", [1, 3, 8])
def test_lag_does_not_cause_extra_click(lag):
    """게임 반영이 늦어도(lag) 이전 화면으로 판정해 추가 클릭하지 않아야 함."""
    game = FakeGame([10, 20, LIT], lag=lag)
    result = run(game)
    assert result.reason is StopReason.DETECTED
    assert result.clicks == 2


def test_already_lit_never_clicks():
    game = FakeGame([LIT])
    result = run(game)
    assert result.reason is StopReason.ALREADY_LIT  # 클릭 0회 점등 = 성공이 아니라 확인 필요
    assert result.clicks == 0
    assert game.events == ["shift_down", f"grab:{LIT}", "shift_up"]


def test_max_clicks():
    game = FakeGame(list(range(1, 50)))
    result = run(game, EngineParams(click_interval_s=0.001, max_wait_s=0.05, poll_s=0.001, max_clicks=5))
    assert result.reason is StopReason.MAX_CLICKS
    assert game.clicks == 5


def test_unlimited_clicks():
    game = FakeGame(list(range(1, 30)) + [LIT])
    params = EngineParams(click_interval_s=0.001, max_wait_s=0.05, poll_s=0.001, max_clicks=None)
    result = run(game, params)
    assert result.reason is StopReason.DETECTED
    assert result.clicks == 29


def test_mouse_moved_stops():
    game = FakeGame(list(range(1, 50)))

    def on_progress(clicks, _m):
        if clicks == 2:
            game.cursor = (300, 300)

    result = run(game, cb=on_progress)
    assert result.reason is StopReason.MOUSE_MOVED
    assert game.clicks == 2


def test_mouse_small_jitter_ignored():
    game = FakeGame([1, 2, 3, LIT])

    def on_progress(clicks, _m):
        game.cursor = (100 + clicks * 5, 100)

    assert run(game, cb=on_progress).reason is StopReason.DETECTED


def test_user_stop():
    game = FakeGame(list(range(1, 50)))
    stop = threading.Event()

    def on_progress(clicks, _m):
        if clicks == 3:
            stop.set()

    result = run(game, stop=stop, cb=on_progress)
    assert result.reason is StopReason.USER
    assert game.clicks == 3
    assert game.events[-1] == "shift_up"


def test_waits_up_to_max_wait_when_screen_unchanged():
    game = FakeGame([10, 10, LIT])  # 첫 클릭 결과가 같은 화면 → 변화 없음
    params = EngineParams(click_interval_s=0.01, max_wait_s=0.15, poll_s=0.005)
    t0 = time.perf_counter()
    result = run(game, params)
    elapsed = time.perf_counter() - t0
    assert result.reason is StopReason.DETECTED
    assert result.clicks == 2
    assert elapsed >= 0.15


def test_proceeds_early_when_screen_changes():
    game = FakeGame([10, 20, LIT])
    params = EngineParams(click_interval_s=0.01, max_wait_s=2.0, poll_s=0.005)
    t0 = time.perf_counter()
    run(game, params)
    assert time.perf_counter() - t0 < 1.0


def test_error_releases_shift():
    game = FakeGame([1, 2])
    game.fail_on_click = True
    result = run(game)
    assert result.reason is StopReason.ERROR
    assert game.events[-1] == "shift_up"


# ---- 2026-12 테두리 깜빡임 대응: 점등 유지 확인 ----
class ScriptedScreen:
    """캡처할 때마다 정해진 순서로 화면을 돌려주는 가짜 화면 (클릭과 무관하게 깜빡임을 흉내)."""

    def __init__(self, values: list[int]):
        self.values = list(values)
        self.events: list[str] = []
        self.cursor = (100, 100)

    def grab(self) -> np.ndarray:
        v = self.values.pop(0) if len(self.values) > 1 else self.values[0]
        self.events.append(f"grab:{v}")
        return frame(v)

    def shift_down(self):
        pass

    def shift_up(self):
        pass

    def left_click(self):
        self.events.append("click")


CONFIRM = EngineParams(click_interval_s=0.001, max_wait_s=0.002, poll_s=0.001,
                       confirm_s=0.05, confirm_poll_s=0.001, max_clicks=20)


def run_scripted(values: list[int], params: EngineParams = CONFIRM):
    screen = ScriptedScreen(values)
    engine = MacroEngine(screen.grab, detect, lambda a, b: True, screen, lambda: screen.cursor)
    return engine.run(params, threading.Event()), screen


def test_pulse_is_ignored_and_clicking_continues():
    """잠깐 밝아졌다가 어두워지는 깜빡임은 감지로 보지 않고 계속 클릭한다."""
    result, screen = run_scripted([10, LIT, LIT, 10, 10, 10])
    assert result.reason is StopReason.MAX_CLICKS
    assert screen.events.count("click") == 20


def test_steady_glow_is_detected_without_clicking_during_confirm():
    result, screen = run_scripted([10, LIT])  # 클릭 1회 뒤 계속 빛남
    assert result.reason is StopReason.DETECTED
    assert result.clicks == 1
    first_lit = screen.events.index(f"grab:{LIT}")
    assert "click" not in screen.events[first_lit:]  # 확인하는 동안 클릭 없음


def test_already_lit_with_confirm():
    result, screen = run_scripted([LIT])
    assert result.reason is StopReason.ALREADY_LIT
    assert "click" not in screen.events


def test_confirm_lit_stops_on_dark_frame():
    from poe2macro.macro_engine import confirm_lit
    values = iter([LIT, LIT, 10])
    held, _ = confirm_lit(lambda: frame(next(values)), detect, 1.0, 0.0, threading.Event())
    assert held is False
