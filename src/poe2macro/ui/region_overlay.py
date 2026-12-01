"""감지 영역(액자)을 빨간 테두리로 표시하는 오버레이 (O-4).

- 클릭이 게임으로 그대로 전달되도록 입력 투과
- 바깥 선은 바깥 사각형 '바깥'에, 안쪽 선은 안쪽 사각형 '안'(측정 제외 부분)에 그려
  측정하는 액자 띠 위에는 아무것도 그리지 않음
- 추가로 화면 캡처에서 제외(WDA_EXCLUDEFROMCAPTURE)하여 이중으로 보호
"""
from __future__ import annotations

import ctypes
import logging

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from poe2macro.config import Region

log = logging.getLogger(__name__)

BORDER = 3
GAP = 1  # 영역과 테두리 사이 간격
INNER_LINE = 1
WDA_EXCLUDEFROMCAPTURE = 0x11

COLORS = {
    "idle": QColor(230, 40, 40),
    "running": QColor(255, 150, 30),
    "detected": QColor(60, 230, 90),
}


class RegionOverlay(QWidget):
    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._color = COLORS["idle"]
        self._affinity_set = False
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
        if not self._affinity_set:
            try:
                ok = ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), WDA_EXCLUDEFROMCAPTURE)
                self._affinity_set = bool(ok)
            except Exception:
                log.warning("캡처 제외 설정 실패 (선은 측정 영역 밖에 그려지므로 감지에는 영향 없음)")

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
