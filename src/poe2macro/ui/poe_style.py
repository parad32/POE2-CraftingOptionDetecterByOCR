"""POE2 톤 공용 그리기: 체크박스 표시 (스타일시트로는 표현하기 어려운 부분)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

INDICATOR = 16


def gold_fill(rect: QRectF) -> QLinearGradient:
    """선택 상태 공통 금빛 그라데이션 (아이템 크기 박스와 같은 톤)."""
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, QColor("#8a6020"))
    g.setColorAt(0.5, QColor("#5c3d0c"))
    g.setColorAt(1, QColor("#3a2607"))
    return g


def slot_fill(rect: QRectF) -> QLinearGradient:
    """빈 슬롯(안으로 들어간 칸) 그라데이션."""
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, QColor("#0b0a08"))
    g.setColorAt(1, QColor("#1a1612"))
    return g


def paint_checkbox(p: QPainter, rect: QRectF, checked: bool, hover: bool, enabled: bool = True) -> None:
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    r = rect.adjusted(0.5, 0.5, -0.5, -0.5)
    if checked:
        for i, alpha in enumerate((40, 18)):  # 은은한 발광
            p.setPen(QPen(QColor(232, 180, 80, alpha if enabled else 0), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-1 - i, -1 - i, 1 + i, 1 + i), 4, 4)
        p.setPen(QPen(QColor("#e0bc6a" if enabled else "#5a4a30"), 1))
        p.setBrush(gold_fill(r))
        p.drawRoundedRect(r, 3, 3)
        p.setPen(QPen(QColor(255, 236, 180, 70), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 2, 2)
        # 체크 표시 (그림자 + 크림색)
        path = QPainterPath()
        path.moveTo(r.left() + r.width() * 0.24, r.top() + r.height() * 0.52)
        path.lineTo(r.left() + r.width() * 0.43, r.top() + r.height() * 0.70)
        path.lineTo(r.left() + r.width() * 0.77, r.top() + r.height() * 0.31)
        p.setPen(QPen(QColor(0, 0, 0, 150), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path.translated(QPointF(0.6, 0.8)))
        p.setPen(QPen(QColor("#fff0c4" if enabled else "#8b8257"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    else:
        p.setPen(QPen(QColor("#c8a050" if hover and enabled else "#5a4526"), 1))
        p.setBrush(slot_fill(r))
        p.drawRoundedRect(r, 3, 3)
        p.setPen(QPen(QColor(0, 0, 0, 190), 1))  # 위·왼쪽 안쪽 그림자
        p.drawLine(QPointF(r.left() + 2, r.top() + 1.5), QPointF(r.right() - 2, r.top() + 1.5))
        p.drawLine(QPointF(r.left() + 1.5, r.top() + 2), QPointF(r.left() + 1.5, r.bottom() - 2))
    p.restore()


class PoeStyle(QProxyStyle):
    def pixelMetric(self, metric, option=None, widget=None) -> int:
        if metric in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight):
            return INDICATOR
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None) -> None:
        if element == QStyle.PE_IndicatorCheckBox:
            state = option.state
            paint_checkbox(painter, QRectF(option.rect), bool(state & QStyle.State_On),
                           bool(state & QStyle.State_MouseOver), bool(state & QStyle.State_Enabled))
            return
        super().drawPrimitive(element, option, painter, widget)


def apply_style(app: QApplication) -> None:
    app.setStyle(PoeStyle(app.style().name()))
