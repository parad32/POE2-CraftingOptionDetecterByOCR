"""전체 화면 위에서 마우스 드래그로 감지 영역을 선택 (O-1).

'액자' 영역을 두 단계로 지정한다.
  1단계: 안쪽 사각형 — 아이템 그림 부분 (측정에서 제외)
  2단계: 바깥 사각형 — 테두리의 바깥쪽 (안쪽 사각형을 감싸야 함)
두 사각형 사이의 띠(테두리)만 측정한다.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget

from poe2macro.config import Region

MIN_SIZE = 8


def virtual_geometry() -> QRect:
    rect = QRect()
    for screen in QGuiApplication.screens():
        rect = rect.united(screen.geometry())
    return rect


def contains(outer: Region, inner: Region) -> bool:
    return (outer.x <= inner.x and outer.y <= inner.y
            and outer.x + outer.w >= inner.x + inner.w
            and outer.y + outer.h >= inner.y + inner.h)


class RegionSelector(QWidget):
    selected = Signal(object)  # Region (point 모드는 (x, y))
    cancelled = Signal()

    def __init__(self, hint: str, must_contain: Region | None = None, previous=None, mode: str = "rect"):
        """must_contain: 선택한 사각형이 반드시 감싸야 하는 영역 (2단계의 안쪽 사각형).
        previous: 이전 값 (점선 표시). mode: rect | square(정사각형 강제) | point(한 점 클릭)."""
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        geo = virtual_geometry()
        self._origin = geo.topLeft()
        self.setGeometry(geo)
        self._hint = hint
        self._error = ""
        self._inner = must_contain
        self._previous = previous
        self._start: QPoint | None = None
        self._end: QPoint | None = None
        self._mode = mode
        self._hover: QPoint | None = None

    def show_selector(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.grabKeyboard()

    # ---- 좌표 ----
    def _local(self, r: Region) -> QRect:
        return QRect(r.x - self._origin.x(), r.y - self._origin.y(), r.w, r.h)

    def _selection(self) -> QRect | None:
        if self._start is None or self._end is None:
            return None
        if self._mode == "square":  # 긴 변 기준 정사각형, 드래그 방향 유지
            dx, dy = self._end.x() - self._start.x(), self._end.y() - self._start.y()
            side = max(abs(dx), abs(dy))
            x1 = self._start.x() if dx >= 0 else self._start.x() - side
            y1 = self._start.y() if dy >= 0 else self._start.y() - side
            return QRect(x1, y1, side, side)
        x1, x2 = sorted((self._start.x(), self._end.x()))
        y1, y2 = sorted((self._start.y(), self._end.y()))
        return QRect(x1, y1, x2 - x1, y2 - y1)

    def _to_region(self, sel: QRect) -> Region:
        return Region(sel.x() + self._origin.x(), sel.y() + self._origin.y(), sel.width(), sel.height())

    # ---- 그리기 ----
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))

        if self._mode == "point":
            self._paint_point(p)
            self._paint_hint(p)
            return

        sel = self._selection()
        if self._previous is not None and sel is None:
            p.setPen(QPen(QColor(255, 200, 80, 200), 1, Qt.DashLine))
            p.drawRect(self._local(self._previous))

        if sel is not None:  # 선택 영역은 원래 화면이 보이도록 투명하게
            p.setCompositionMode(QPainter.CompositionMode_Clear)
            p.fillRect(sel, Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        if self._inner is not None:  # 2단계: 1단계에서 지정한 안쪽(측정 제외) 영역
            r = self._local(self._inner)
            p.fillRect(r, QColor(0, 0, 0, 150))
            p.setPen(QPen(QColor(255, 200, 80), 2, Qt.DashLine))
            p.drawRect(r)

        if sel is not None:
            ok = self._inner is None or contains(self._to_region(sel), self._inner)
            p.setPen(QPen(QColor(255, 40, 40) if ok else QColor(255, 140, 0), 2))
            p.drawRect(sel.adjusted(-1, -1, 0, 0))
            p.setPen(QColor(255, 230, 170))
            p.drawText(sel.bottomLeft() + QPoint(0, 18), f"{sel.width()} × {sel.height()}")
            if self._mode == "square" and sel.width() >= 12:  # 12x12 격자 미리보기
                p.setPen(QPen(QColor(255, 80, 80, 150), 1))
                for i in range(1, 12):
                    x = sel.x() + sel.width() * i / 12
                    y = sel.y() + sel.height() * i / 12
                    p.drawLine(int(x), sel.top(), int(x), sel.bottom())
                    p.drawLine(sel.left(), int(y), sel.right(), int(y))

        self._paint_hint(p)

    def _paint_point(self, p: QPainter) -> None:
        if self._previous is not None:
            px, py = self._previous[0] - self._origin.x(), self._previous[1] - self._origin.y()
            p.setPen(QPen(QColor(255, 200, 80, 220), 2))
            p.drawEllipse(QPoint(px, py), 8, 8)
        if self._hover is not None:
            p.setPen(QPen(QColor(255, 60, 60), 1))
            p.drawLine(0, self._hover.y(), self.width(), self._hover.y())
            p.drawLine(self._hover.x(), 0, self._hover.x(), self.height())
            p.setPen(QColor(255, 230, 170))
            gx, gy = self._hover.x() + self._origin.x(), self._hover.y() + self._origin.y()
            p.drawText(self._hover + QPoint(10, -10), f"X {gx}, Y {gy}")

    def _paint_hint(self, p: QPainter) -> None:
        font = QFont(self.font())
        font.setPointSize(14)
        font.setBold(True)
        p.setFont(font)
        for screen in QGuiApplication.screens():
            g = screen.geometry().translated(-self._origin)
            p.setPen(QColor(240, 220, 160))
            p.drawText(QRect(g.x(), g.y() + 40, g.width(), 80), Qt.AlignHCenter, self._hint)
            if self._error:
                p.setPen(QColor(255, 110, 80))
                p.drawText(QRect(g.x(), g.y() + 120, g.width(), 40), Qt.AlignHCenter, self._error)

    # ---- 입력 ----
    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton and self._mode == "point":
            pt = e.position().toPoint()
            self.releaseKeyboard()
            self.close()
            self.selected.emit((pt.x() + self._origin.x(), pt.y() + self._origin.y()))
            return
        if e.button() == Qt.LeftButton:
            self._start = self._end = e.position().toPoint()
            self.update()
        elif e.button() == Qt.RightButton:
            self._cancel()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._mode == "point":
            self._hover = e.position().toPoint()
            self.update()
            return
        if self._start is not None:
            self._end = e.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if e.button() != Qt.LeftButton or self._start is None:
            return
        self._end = e.position().toPoint()
        sel = self._selection()
        if sel is None or sel.width() < MIN_SIZE or sel.height() < MIN_SIZE:
            self._reset()
            return
        region = self._to_region(sel)
        if self._inner is not None and not contains(region, self._inner):
            self._error = "바깥 테두리는 노란 점선(안쪽 영역)을 완전히 감싸야 합니다. 다시 드래그하세요."
            self._reset()
            return
        self.releaseKeyboard()
        self.close()
        self.selected.emit(region)

    def _reset(self) -> None:
        self._start = self._end = None
        self.update()

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if e.key() == Qt.Key_Escape:
            self._cancel()

    def _cancel(self) -> None:
        self.releaseKeyboard()
        self.close()
        self.cancelled.emit()
