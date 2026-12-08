"""영역 세부조정 버튼 (↑↓←→ 1px 이동, 선택: 크기 −/+ 1px). 누르고 있으면 반복."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

REPEAT_DELAY_MS = 350
REPEAT_INTERVAL_MS = 60


def step_button(text: str, tip: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setObjectName("StepButton")
    btn.setToolTip(tip)
    btn.setAutoRepeat(True)
    btn.setAutoRepeatDelay(REPEAT_DELAY_MS)
    btn.setAutoRepeatInterval(REPEAT_INTERVAL_MS)
    btn.setFocusPolicy(Qt.NoFocus)
    btn.setFixedSize(26, 24)
    return btn


class NudgePad(QWidget):
    moved = Signal(int, int)  # dx, dy
    resized = Signal(int)  # 변 길이 증감

    def __init__(self, with_size: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(2)
        for text, dx, dy, r, c, tip in (
            ("▲", 0, -1, 0, 1, "위로 1px"), ("◀", -1, 0, 1, 0, "왼쪽으로 1px"),
            ("▶", 1, 0, 1, 2, "오른쪽으로 1px"), ("▼", 0, 1, 2, 1, "아래로 1px"),
        ):
            btn = step_button(text, tip)
            btn.clicked.connect(lambda _c=False, x=dx, y=dy: self.moved.emit(x, y))
            g.addWidget(btn, r, c)
        center = QLabel("1px")
        center.setObjectName("Hint")
        center.setAlignment(Qt.AlignCenter)
        g.addWidget(center, 1, 1)
        if with_size:
            minus = step_button("−", "크기 1px 줄이기")
            plus = step_button("+", "크기 1px 늘리기")
            minus.clicked.connect(lambda: self.resized.emit(-1))
            plus.clicked.connect(lambda: self.resized.emit(1))
            size = QLabel("크기")
            size.setObjectName("Hint")
            size.setAlignment(Qt.AlignCenter)
            g.addWidget(size, 0, 4)
            g.addWidget(plus, 1, 4)
            g.addWidget(minus, 2, 4)
            g.setColumnMinimumWidth(3, 8)
