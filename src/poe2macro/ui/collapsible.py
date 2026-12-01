"""눈 아이콘으로 접고 펼 수 있는 섹션 박스."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from poe2macro.ui import icons

ICON_SIZE = 22


def eye_icon(open_: bool) -> QIcon:
    """펼침 = 뜬 눈, 접힘 = 감은 눈 (assets/eye.ico, eye_closed.ico)."""
    return icons.icon(icons.EYE if open_ else icons.EYE_CLOSED)


class Section(QFrame):
    """제목 + (선택) 눈 버튼 + 내용. collapsible=False 이면 일반 박스."""

    toggled = Signal(bool)  # True = 펼침

    def __init__(self, title: str, collapsible: bool = False, expanded: bool = True, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Section")
        self._collapsible = collapsible

        self.title = QLabel(title)
        self.title.setObjectName("SectionTitle")
        self.summary = QLabel("")
        self.summary.setObjectName("SectionSummary")
        self.summary.setTextInteractionFlags(Qt.NoTextInteraction)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        header.addWidget(self.title)
        header.addWidget(self.summary, 1)

        self.eye: QToolButton | None = None
        if collapsible:
            self.eye = QToolButton()
            self.eye.setObjectName("Eye")
            self.eye.setCheckable(True)
            self.eye.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
            self.eye.setCursor(Qt.PointingHandCursor)
            self.eye.toggled.connect(self._apply)
            header.addWidget(self.eye)

        self.body = QWidget()
        self.body.setObjectName("SectionBody")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 8, 8)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self.body)

        if self.eye is not None:
            self.eye.setChecked(expanded)
            self._apply(expanded, emit=False)

    def is_expanded(self) -> bool:
        return self.body.isVisibleTo(self)

    def set_summary(self, text: str) -> None:
        self.summary.setText(text)

    def _apply(self, expanded: bool, emit: bool = True) -> None:
        self.body.setVisible(expanded)
        self.summary.setVisible(not expanded)
        if self.eye is not None:
            self.eye.setIcon(eye_icon(expanded))
            self.eye.setToolTip("접기" if expanded else "펼치기")
        if emit:
            self.toggled.emit(expanded)
