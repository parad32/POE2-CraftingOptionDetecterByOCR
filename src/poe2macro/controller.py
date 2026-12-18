"""매크로 엔진을 백그라운드 스레드에서 실행하고 결과를 Qt 시그널로 전달."""
from __future__ import annotations

import logging
import threading
import winsound
from pathlib import Path
from typing import Callable

import numpy as np

from PySide6.QtCore import QObject, Signal

from poe2macro.batch_engine import POINT_LABELS, BatchEngine, BatchParams, BatchStop
from poe2macro.batch_layout import click_points
from poe2macro.capture import ScreenGrabber
from poe2macro.config import Config, check_detection_ready
from poe2macro.detector import Metrics, analyze, capture_region, detect_mask, frame_changed, is_lit
from poe2macro.input_sim import Win32Input, cursor_pos
from poe2macro.macro_engine import EngineParams, MacroEngine, RunResult, StopReason, confirm_lit

log = logging.getLogger(__name__)


ASSETS = Path(__file__).resolve().parent / "assets"
DETECT_SOUND = ASSETS / "detect.wav"  # 옵션 감지 / 연속 제작 전체 완료
ITEM_SOUND = ASSETS / "item_done.wav"  # 연속 제작 아이템 1개 성공


def _play(path: Path) -> bool:
    try:
        if path.exists():
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return True
    except RuntimeError:
        log.warning("효과음 재생 실패: %s", path)
    return False


def play_detect_sound() -> None:
    """옵션 감지 효과음 (비동기 재생). 파일이 없거나 재생 실패 시 시스템 알림음."""
    if not _play(DETECT_SOUND):
        winsound.MessageBeep(winsound.MB_ICONASTERISK)


def play_item_sound() -> None:
    """연속 제작 중 아이템 1개 성공 효과음."""
    _play(ITEM_SOUND)


def make_detector(cfg: Config) -> tuple[ScreenGrabber, Callable[[np.ndarray], tuple[bool, Metrics]]]:
    """감지 영역 캡처기 + 프레임 판정 함수 (매크로·연속 제작 공용)."""
    calibration = cfg.calibration
    grabber = ScreenGrabber(capture_region(cfg.region, cfg.detect_mode))
    mask = detect_mask(cfg.region, cfg.inner, cfg.detect_mode)

    def detect(frame) -> tuple[bool, Metrics]:
        m = analyze(frame, mask, cfg.detect_mode)
        return is_lit(m, calibration), m

    return grabber, detect


def engine_params(cfg: Config, max_clicks: int | None) -> EngineParams:
    return EngineParams(
        click_interval_s=cfg.click_interval_ms / 1000,
        max_wait_s=max(cfg.max_wait_ms, cfg.click_interval_ms) / 1000,
        max_clicks=max_clicks,
        stop_on_mouse_move=cfg.stop_on_mouse_move,
        mouse_tolerance_px=cfg.mouse_tolerance_px,
        confirm_s=max(0, cfg.confirm_ms) / 1000,
    )


class MacroController(QObject):
    started = Signal()
    progress = Signal(int, object)  # clicks, Metrics
    finished = Signal(object)  # RunResult

    def __init__(self, config: Config, parent: QObject | None = None):
        super().__init__(parent)
        self.config = config
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> str | None:
        """시작. 실패 시 오류 메시지 반환."""
        if self.running:
            return None
        cfg = self.config
        err = check_detection_ready(cfg)
        if err:
            return err

        grabber, detect = make_detector(cfg)
        engine = MacroEngine(grabber.grab, detect, frame_changed, Win32Input(), cursor_pos)
        params = engine_params(cfg, None if cfg.max_clicks_unlimited else cfg.max_clicks)
        self._stop = threading.Event()
        stop = self._stop

        def worker():
            log.info("매크로 시작: %s", params)
            try:
                result = engine.run(params, stop, lambda c, m: self.progress.emit(c, m))
            finally:
                grabber.close()
            log.info("매크로 종료: %s (클릭 %d회)", result.reason.name, result.clicks)
            if result.reason is StopReason.DETECTED and self.config.sound_on_detect:
                play_detect_sound()
            self.finished.emit(result)

        self._thread = threading.Thread(target=worker, name="macro-engine", daemon=True)
        self._thread.start()
        self.started.emit()
        return None

    def stop(self) -> None:
        self._stop.set()

    def shutdown(self) -> None:
        self.stop()
        if self._thread is not None:
            self._thread.join(timeout=2)


class BatchController(QObject):
    """연속 제작 실행기 (MacroController와 같은 스레드·시그널 구조)."""

    started = Signal()
    progress = Signal(object)  # BatchProgress
    finished = Signal(object)  # BatchResult

    def __init__(self, config: Config, parent: QObject | None = None):
        super().__init__(parent)
        self.config = config
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def validate(self) -> str | None:
        cfg = self.config
        err = check_detection_ready(cfg)
        if err:
            return "매크로 탭에서 먼저 준비하세요 — " + err
        if cfg.batch_grid is None:
            return "보관함 격자 영역을 지정하세요."
        missing = [label for key, label in POINT_LABELS.items() if key not in cfg.batch_points]
        if missing:
            return "좌표를 지정하세요: " + ", ".join(missing)
        return None

    def start(self) -> str | None:
        if self.running:
            return None
        err = self.validate()
        if err:
            return err
        cfg = self.config
        grabber, detect = make_detector(cfg)
        inputs = Win32Input()
        macro = MacroEngine(grabber.grab, detect, frame_changed, inputs, cursor_pos)
        cells = click_points(cfg.batch_grid, cfg.batch_item_w, cfg.batch_item_h, cfg.batch_count)

        def craft(max_clicks: int, stop: threading.Event, on_clicks) -> RunResult:
            return macro.run(engine_params(cfg, max_clicks), stop, lambda c, _m: on_clicks(c))

        confirm_s = max(0, cfg.confirm_ms) / 1000

        def lit_now() -> bool:
            # 테두리 깜빡임을 '이미 옵션 있음'으로 착각해 건너뛰지 않도록 점등 유지까지 확인
            if not detect(grabber.grab())[0]:
                return False
            return confirm_lit(grabber.grab, detect, confirm_s, 0.03, self._stop)[0]

        engine = BatchEngine(inputs, cursor_pos, lit_now, craft)
        params = BatchParams(
            cells=cells,
            points={k: (int(v[0]), int(v[1])) for k, v in cfg.batch_points.items()},
            chaos_limit=cfg.batch_chaos_limit,
            step_delay_s=cfg.batch_step_delay_ms / 1000,
            stop_on_mouse_move=cfg.stop_on_mouse_move,
            mouse_tolerance_px=cfg.mouse_tolerance_px,
        )
        self._stop = threading.Event()
        stop = self._stop

        def on_item_success(item: int, total: int) -> None:
            # 마지막 아이템은 전체 완료 효과음(기존 성공음)으로 대신함
            if item < total and self.config.sound_on_detect:
                play_item_sound()

        def worker():
            log.info("연속 제작 시작: 아이템 %d개, 카오스 한도 %d", len(cells), params.chaos_limit)
            try:
                result = engine.run(params, stop, self.progress.emit, on_item_success)
            finally:
                grabber.close()
            log.info("연속 제작 종료: %s (완료 %d, 카오스 %d)", result.reason.name, result.items_done, result.chaos_used)
            if result.reason is BatchStop.DONE and self.config.sound_on_detect:
                play_detect_sound()
            self.finished.emit(result)

        self._thread = threading.Thread(target=worker, name="batch-engine", daemon=True)
        self._thread.start()
        self.started.emit()
        return None

    def stop(self) -> None:
        self._stop.set()

    def shutdown(self) -> None:
        self.stop()
        if self._thread is not None:
            self._thread.join(timeout=3)


__all__ = ["BatchController", "MacroController", "RunResult", "StopReason", "check_detection_ready", "play_detect_sound"]
