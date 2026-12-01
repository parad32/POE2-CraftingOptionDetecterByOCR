"""매크로 엔진을 백그라운드 스레드에서 실행하고 결과를 Qt 시그널로 전달."""
from __future__ import annotations

import logging
import threading
import winsound
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from poe2macro.capture import ScreenGrabber
from poe2macro.config import Config
from poe2macro.detector import Metrics, analyze, frame_changed, is_lit, ring_mask
from poe2macro.input_sim import Win32Input, cursor_pos
from poe2macro.macro_engine import EngineParams, MacroEngine, RunResult, StopReason

log = logging.getLogger(__name__)


DETECT_SOUND = Path(__file__).resolve().parent / "assets" / "detect.wav"


def play_detect_sound() -> None:
    """옵션 감지 효과음 (비동기 재생). 파일이 없거나 재생 실패 시 시스템 알림음."""
    try:
        if DETECT_SOUND.exists():
            winsound.PlaySound(str(DETECT_SOUND), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return
    except RuntimeError:
        log.warning("효과음 재생 실패: %s", DETECT_SOUND)
    winsound.MessageBeep(winsound.MB_ICONASTERISK)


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
        if cfg.region is None or not cfg.region.is_valid():
            return "감지 영역이 설정되지 않았습니다. 먼저 영역을 설정하세요."

        calibration = cfg.calibration
        grabber = ScreenGrabber(cfg.region)
        mask = ring_mask(cfg.region, cfg.inner)

        def detect(frame) -> tuple[bool, Metrics]:
            m = analyze(frame, mask)
            return is_lit(m, calibration), m

        engine = MacroEngine(grabber.grab, detect, frame_changed, Win32Input(), cursor_pos)
        params = EngineParams(
            click_interval_s=cfg.click_interval_ms / 1000,
            max_wait_s=max(cfg.max_wait_ms, cfg.click_interval_ms) / 1000,
            max_clicks=None if cfg.max_clicks_unlimited else cfg.max_clicks,
            stop_on_mouse_move=cfg.stop_on_mouse_move,
            mouse_tolerance_px=cfg.mouse_tolerance_px,
        )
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


__all__ = ["MacroController", "RunResult", "StopReason", "play_detect_sound"]
