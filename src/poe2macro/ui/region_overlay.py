"""감지 영역(액자)을 빨간 테두리로 표시하는 오버레이 (O-4).

- 클릭이 게임으로 그대로 전달되도록 입력 투과
- 바깥 선은 바깥 사각형 '바깥'에, 안쪽 선은 안쪽 사각형 '안'(측정 제외 부분)에 그려
  측정하는 액자 띠 위에는 아무것도 그리지 않음
- 추가로 화면 캡처에서 제외(WDA_EXCLUDEFROMCAPTURE)하여 이중으로 보호
  (설정 '녹화에도 표시'를 켜면 제외를 풀어 OBS·Game Bar 녹화에도 보이게 함 — 선은 측정 영역 밖이라 감지에는 영향 없음)
"""
from __future__ import annotations

import ctypes
import logging

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from poe2macro.config import Region

log = logging.getLogger(__name__)

BORDER = 3
GAP = 1  # 영역과 테두리 사이 간격
INNER_LINE = 1
WDA_EXCLUDEFROMCAPTURE = 0x11
WDA_NONE = 0x0


class CaptureAffinityMixin:
    """오버레이 창을 화면 캡처(녹화)에 보일지 정한다. 기본은 캡처에서 제외."""

    _capture_visible = False
    _affinity_applied: bool | None = None

    def set_capture_visible(self, on: bool) -> None:
        self._capture_visible = on
        if self.isVisible():
            self._apply_affinity()

    def _apply_affinity(self) -> None:
        want = self._capture_visible
        if self._affinity_applied is want:
            return
        try:
            mode = WDA_NONE if want else WDA_EXCLUDEFROMCAPTURE
            if ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), mode):
                self._affinity_applied = want
        except Exception:
            log.warning("캡처 표시 설정 실패 (선은 측정 영역 밖에 그려지므로 감지에는 영향 없음)")

COLORS = {
    "idle": QColor(230, 40, 40),
    "running": QColor(255, 150, 30),
    "detected": QColor(60, 230, 90),
}


class RegionOverlay(CaptureAffinityMixin, QWidget):
    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._color = COLORS["idle"]
        self._outer: Region | None = None
        self._inner: Region | None = None

    def set_region(self, outer: Region | None, inner: Region | None = None) -> None:
        self._outer, self._inner = outer, inner
        if outer is None:
            self.hide()
            return
        pad = BORDER + GAP
        self.setGeometry(QRect(outer.x - pad, outer.y - pad, outer.w + pad * 2, outer.h + pad * 2))
        self.update()

    def set_state(self, state: str) -> None:
        self._color = COLORS.get(state, COLORS["idle"])
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_affinity()

    def paintEvent(self, _event) -> None:
        if self._outer is None:
            return
        p = QPainter(self)
        pen = QPen(self._color, BORDER)
        pen.setJoinStyle(Qt.MiterJoin)
        p.setPen(pen)
        half = BORDER / 2
        p.drawRect(self.rect().adjusted(int(half), int(half), -int(half + 0.5), -int(half + 0.5)))

        if self._inner is not None:
            pad = BORDER + GAP
            ix = self._inner.x - self._outer.x + pad
            iy = self._inner.y - self._outer.y + pad
            p.setPen(QPen(self._color, INNER_LINE, Qt.DashLine))
            # 안쪽 사각형의 내부(측정 제외 영역)에 선을 그림
            p.drawRect(QRect(ix, iy, self._inner.w - INNER_LINE, self._inner.h - INNER_LINE))


class BatchOverlay(CaptureAffinityMixin, QWidget):
    """연속 제작: 보관함 12x12 격자와 좌표 마커를 표시 (입력 투과·캡처 제외)."""

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._grid: Region | None = None
        self._boxes: list[tuple[int, int, int, int]] = []  # (col, row, w, h)
        self._points: list[tuple[str, int, int]] = []  # (이름, x, y)
        self._show_points = True
        geo = QRect()
        for screen in QGuiApplication.screens():
            geo = geo.united(screen.geometry())
        self._origin = geo.topLeft()
        self.setGeometry(geo)

    def set_content(self, grid: Region | None, boxes, points) -> None:
        self._grid, self._boxes, self._points = grid, list(boxes), list(points)
        self.update()

    def set_points_visible(self, on: bool) -> None:
        self._show_points = on
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_affinity()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.translate(-self._origin)
        if self._grid is not None:
            g = self._grid
            cw, ch = g.w / 12, g.h / 12
            p.setPen(QPen(QColor(230, 40, 40, 110), 1))
            for i in range(1, 12):
                p.drawLine(int(g.x + cw * i), g.y, int(g.x + cw * i), g.y + g.h)
                p.drawLine(g.x, int(g.y + ch * i), g.x + g.w, int(g.y + ch * i))
            p.setPen(QPen(COLORS["idle"], 2))
            p.drawRect(g.x - 1, g.y - 1, g.w + 1, g.h + 1)
            p.setPen(QPen(QColor(255, 170, 40, 200), 2))
            for col, row, w, h in self._boxes:
                p.drawRect(QRect(int(g.x + col * cw) + 2, int(g.y + row * ch) + 2,
                                 int(w * cw) - 4, int(h * ch) - 4))
        if self._show_points:
            font = QFont(self.font())
            font.setBold(True)
            font.setPointSize(10)
            p.setFont(font)
            fm = p.fontMetrics()
            for label, x, y in self._points:
                # 클릭 지점 표시 (작은 원 + 십자)
                p.setPen(QPen(QColor(255, 60, 60), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPoint(x, y), 6, 6)
                p.drawLine(x - 10, y, x + 10, y)
                p.drawLine(x, y - 10, x, y + 10)
                # 이름표 (지점 오른쪽 위)
                tw, th = fm.horizontalAdvance(label) + 12, fm.height() + 4
                box = QRect(x + 10, y - 10 - th, tw, th)
                p.setPen(QPen(QColor(255, 60, 60), 1))
                p.setBrush(QColor(20, 10, 10, 215))
                p.drawRoundedRect(box, 3, 3)
                p.setPen(QColor(255, 230, 170))
                p.drawText(box, Qt.AlignCenter, label)
