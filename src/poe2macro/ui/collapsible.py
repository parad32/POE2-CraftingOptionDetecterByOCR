"""눈 아이콘으로 접고 펼 수 있는 섹션 박스."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

ICON_SIZE = 20
EYE_ON = QColor("#e0cc86")
EYE_OFF = QColor("#6a6250")


def eye_icon(open_: bool, size: int = ICON_SIZE) -> QIcon:
    """열린 눈 / 빗금 친 감은 눈 아이콘을 직접 그림."""
    pm = QPixmap(size * 2, size * 2)  # 고해상도로 그린 뒤 축소
    pm.fill(Qt.transparent)
    s = size * 2
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    color = EYE_ON if open_ else EYE_OFF
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

    # 눈 윤곽 (위/아래 곡선)
    left, right, cy = s * 0.08, s * 0.92, s * 0.5
    path = QPainterPath(QPointF(left, cy))
    path.quadTo(QPointF(s * 0.5, s * 0.05), QPointF(right, cy))
    path.quadTo(QPointF(s * 0.5, s * 0.95), QPointF(left, cy))
    p.drawPath(path)

    if open_:
        p.setBrush(color)
        r = s * 0.14
        p.drawEllipse(QRectF(s * 0.5 - r, cy - r, r * 2, r * 2))
    else:
        p.drawLine(QPointF(s * 0.15, s * 0.85), QPointF(s * 0.85, s * 0.15))
    p.end()
    return QIcon(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))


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
