"""전역 단축키 (게임 창이 활성화된 상태에서도 동작). pynput 스레드 → Qt 시그널."""
from __future__ import annotations

import logging

from pynput import keyboard
from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)

# 설정에서 선택 가능한 키 (pynput Key 이름) → 표시 이름
AVAILABLE_KEYS: dict[str, str] = {
    **{f"f{i}": f"F{i}" for i in range(1, 13)},
    "esc": "Esc",
    "pause": "Pause",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "page_up": "Page Up",
    "page_down": "Page Down",
    "scroll_lock": "Scroll Lock",
}


def key_label(name: str) -> str:
    return AVAILABLE_KEYS.get(name, name.upper())


def _key_name(key) -> str | None:
    if isinstance(key, keyboard.Key):
        return key.name
    if isinstance(key, keyboard.KeyCode) and key.char:
        return key.char.lower()
    return None


class HotkeyListener(QObject):
    """bindings: {키 이름: 동작 이름}. 키가 눌리면 triggered(동작 이름) 발생."""

    triggered = Signal(str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._bindings: dict[str, str] = {}
        self._pressed: set[str] = set()
        self._listener: keyboard.Listener | None = None

    def set_bindings(self, bindings: dict[str, str]) -> None:
        self._bindings = dict(bindings)

    def start(self) -> None:
        if self._listener is None:
            self._listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
            self._listener.daemon = True
            self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _on_press(self, key) -> None:
        name = _key_name(key)
        if name is None or name in self._pressed:  # 키 반복 입력 무시
            return
        self._pressed.add(name)
        action = self._bindings.get(name)
        if action:
            log.debug("hotkey %s -> %s", name, action)
            self.triggered.emit(action)

    def _on_release(self, key) -> None:
        name = _key_name(key)
        if name is not None:
            self._pressed.discard(name)
