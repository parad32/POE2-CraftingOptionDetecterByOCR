"""연속 제작 시작 전 확인 창.

게임 창의 포커스를 빼앗지 않도록 활성화 없이 항상 위에 띄운다.
시작 키(F1)를 한 번 더 누르거나 [시작]을 누르면 시작, Esc 또는 [취소]로 닫는다.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

MESSAGE = "반드시 화폐 보관함이 아닌\n제작할 아이템이 위치한 보관함에서\n제작을 시작해주세요"


class BatchConfirm(QWidget):
    accepted = Signal()
    rejected = Signal()

    def __init__(self, start_key: str, stop_key: str):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_DeleteOnClose)

        panel = QFrame()
        panel.setObjectName("ConfirmPanel")
        title = QLabel("연속 제작 시작 전 확인")
        title.setObjectName("ConfirmTitle")
        title.setAlignment(Qt.AlignCenter)
        message = QLabel(MESSAGE)
        message.setObjectName("ConfirmMessage")
        message.setAlignment(Qt.AlignCenter)
        hint = QLabel(f"{start_key} 키를 한 번 더 누르면 시작합니다   ·   {stop_key}: 취소")
        hint.setObjectName("Hint")
        hint.setAlignment(Qt.AlignCenter)

        start = QPushButton(f"▶  시작  ({start_key})")
        start.setObjectName("Primary")
        start.setFocusPolicy(Qt.NoFocus)
        start.clicked.connect(self.accept)
        cancel = QPushButton(f"취소  ({stop_key})")
        cancel.setFocusPolicy(Qt.NoFocus)
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(start, 1)
        buttons.addWidget(cancel, 1)

        inner = QVBoxLayout(panel)
        inner.setContentsMargins(28, 20, 28, 20)
        inner.setSpacing(12)
        inner.addWidget(title)
        inner.addWidget(message)
        inner.addWidget(hint)
        inner.addLayout(buttons)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)
        self._done = False

    def show_centered(self, anchor: QWidget | None = None) -> None:
        """기준 창이 있는 화면의 가운데에 표시."""
        self.adjustSize()
        screen = (anchor.screen() if anchor is not None else None) or QGuiApplication.primaryScreen()
        geo = screen.geometry()
        self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)
        self.show()
        self.raise_()

    def accept(self) -> None:
        if not self._done:
            self._done = True
            self.close()
            self.accepted.emit()

    def reject(self) -> None:
        if not self._done:
            self._done = True
            self.close()
            self.rejected.emit()
