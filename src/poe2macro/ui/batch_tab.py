"""연속 제작 탭: 보관함 격자·아이템 크기·좌표 지정, 실행/진행 표시."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from poe2macro.batch_engine import POINT_LABELS, BatchProgress
from poe2macro.batch_layout import GRID, max_items, slots
from poe2macro.config import Config, Region
from poe2macro.ui.collapsible import Section
from poe2macro.ui.nudge import NudgePad, step_button

CELL_PX = 22  # 미리보기 한 칸 크기
MIN_GRID_PX = 24  # 격자 영역 최소 크기
CHAOS_STEP = 100


class GridPreview(QWidget):
    """12x12 격자에 처리할 아이템 위치와 순서 번호를 표시."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        side = CELL_PX * GRID + 1
        self.setFixedSize(side, side)
        self._w = self._h = 1
        self._count = 0

    def set_layout(self, w: int, h: int, count: int) -> None:
        self._w, self._h, self._count = w, h, count
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(14, 12, 10))
        p.setPen(QPen(QColor(48, 42, 34), 1))
        for i in range(GRID + 1):
            p.drawLine(i * CELL_PX, 0, i * CELL_PX, GRID * CELL_PX)
            p.drawLine(0, i * CELL_PX, GRID * CELL_PX, i * CELL_PX)
        font = QFont(self.font())
        font.setPointSize(8)
        p.setFont(font)
        for s in slots(self._w, self._h, self._count):
            r = QRect(s.col * CELL_PX + 1, s.row * CELL_PX + 1, s.w * CELL_PX - 1, s.h * CELL_PX - 1)
            p.fillRect(r, QColor(92, 61, 8, 200))
            p.setPen(QPen(QColor(200, 160, 80), 1))
            p.drawRect(r.adjusted(0, 0, -1, -1))
            p.setPen(QColor(242, 226, 190))
            p.drawText(r, Qt.AlignCenter, str(s.index + 1))


class SizePicker(QWidget):
    """가로 2 × 세로 4 칸. 칸을 클릭하면 왼쪽 위부터 그 칸까지가 아이템 크기가 된다."""

    sizeChanged = Signal(int, int)  # w, h
    CELL = 34
    GAP = 4
    PAD = 7  # 바깥 패널 여백

    def __init__(self, w: int, h: int, parent: QWidget | None = None):
        super().__init__(parent)
        self._w, self._h = w, h
        self._hover: tuple[int, int] | None = None
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(2 * self.CELL + self.GAP + 2 * self.PAD, 4 * self.CELL + 3 * self.GAP + 2 * self.PAD)
        self.setToolTip("아이템이 차지하는 칸까지 클릭하세요 (가로 1~2 × 세로 1~4)")

    def set_size(self, w: int, h: int) -> None:
        self._w, self._h = w, h
        self.update()

    def _cell_rect(self, c: int, r: int) -> QRectF:
        step = self.CELL + self.GAP
        return QRectF(self.PAD + c * step, self.PAD + r * step, self.CELL, self.CELL)

    def _span_rect(self, w: int, h: int) -> QRectF:
        return self._cell_rect(0, 0).united(self._cell_rect(w - 1, h - 1))

    def _cell_at(self, pos: QPoint) -> tuple[int, int] | None:
        for c in range(2):
            for r in range(4):
                if self._cell_rect(c, r).adjusted(-2, -2, 2, 2).contains(pos):
                    return c, r
        return None

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        hover = self._cell_at(e.position().toPoint())
        if hover != self._hover:
            self._hover = hover
            self.update()

    def leaveEvent(self, _e) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        cell = self._cell_at(e.position().toPoint())
        if e.button() == Qt.LeftButton and cell is not None:
            self.set_size(cell[0] + 1, cell[1] + 1)
            self.sizeChanged.emit(self._w, self._h)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # 바깥 패널 (보관함 테두리 느낌: 어두운 바탕 + 청동 테두리 + 안쪽 그림자선)
        panel = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QLinearGradient(panel.topLeft(), panel.bottomLeft())
        bg.setColorAt(0, QColor("#1d1913"))
        bg.setColorAt(1, QColor("#0d0b09"))
        p.setPen(QPen(QColor("#5a4526"), 1))
        p.setBrush(bg)
        p.drawRoundedRect(panel, 4, 4)
        p.setPen(QPen(QColor(0, 0, 0, 160), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(panel.adjusted(2, 2, -2, -2), 3, 3)

        # 빈 칸 (안으로 들어간 슬롯)
        for c in range(2):
            for r in range(4):
                rect = self._cell_rect(c, r)
                g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                g.setColorAt(0, QColor("#0b0a08"))
                g.setColorAt(1, QColor("#17140f"))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(rect, 2, 2)
                p.setPen(QPen(QColor("#2f2820"), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)
                p.setPen(QPen(QColor(0, 0, 0, 200), 1))  # 위·왼쪽 안쪽 그림자
                p.drawLine(rect.topLeft() + QPointF(1.5, 1.5), rect.topRight() + QPointF(-1.5, 1.5))
                p.drawLine(rect.topLeft() + QPointF(1.5, 1.5), rect.bottomLeft() + QPointF(1.5, -1.5))

        # 선택된 크기: 하나의 아이템 모양으로 (금빛 발광 + 그라데이션 + 안쪽 하이라이트)
        sel = self._span_rect(self._w, self._h)
        for i, alpha in enumerate((28, 18, 10)):
            p.setPen(QPen(QColor(232, 180, 80, alpha), 2))
            p.drawRoundedRect(sel.adjusted(-2 - i * 2, -2 - i * 2, 2 + i * 2, 2 + i * 2), 4 + i, 4 + i)
        fill = QLinearGradient(sel.topLeft(), sel.bottomLeft())
        fill.setColorAt(0, QColor("#7a5418"))
        fill.setColorAt(0.5, QColor("#5c3d0c"))
        fill.setColorAt(1, QColor("#3a2607"))
        p.setPen(QPen(QColor("#d8b060"), 1.5))
        p.setBrush(fill)
        p.drawRoundedRect(sel.adjusted(0.75, 0.75, -0.75, -0.75), 3, 3)
        p.setPen(QPen(QColor(255, 236, 180, 70), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(sel.adjusted(3, 3, -3, -3), 2, 2)
        p.setPen(QPen(QColor(20, 12, 2, 110), 1))  # 차지하는 칸 구분선 (희미하게)
        for c in range(1, self._w):
            x = self._cell_rect(c, 0).left() - self.GAP / 2
            p.drawLine(QPointF(x, sel.top() + 4), QPointF(x, sel.bottom() - 4))
        for r in range(1, self._h):
            y = self._cell_rect(0, r).top() - self.GAP / 2
            p.drawLine(QPointF(sel.left() + 4, y), QPointF(sel.right() - 4, y))
        font = QFont(self.font())
        font.setBold(True)
        font.setPointSize(10)
        p.setFont(font)
        p.setPen(QColor(0, 0, 0, 180))
        p.drawText(sel.translated(1, 1), Qt.AlignCenter, f"{self._w}×{self._h}")
        p.setPen(QColor("#fff0c4"))
        p.drawText(sel, Qt.AlignCenter, f"{self._w}×{self._h}")

        # 마우스를 올린 칸까지 미리보기
        if self._hover is not None and (self._hover[0] + 1, self._hover[1] + 1) != (self._w, self._h):
            hv = self._span_rect(self._hover[0] + 1, self._hover[1] + 1)
            p.setPen(QPen(QColor("#f2d58a"), 1.5, Qt.DashLine))
            p.setBrush(QColor(242, 213, 138, 34))
            p.drawRoundedRect(hv.adjusted(0.75, 0.75, -0.75, -0.75), 3, 3)


def stepper(spin: QSpinBox, down, up) -> QHBoxLayout:
    """[숫자칸][▼][▲] — 화살표를 누르면 down/up 호출 (누르고 있으면 반복)."""
    row = QHBoxLayout()
    row.setSpacing(3)
    row.addWidget(spin, 1)
    for text, fn, tip in (("▼", down, "줄이기"), ("▲", up, "늘리기")):
        btn = step_button(text, tip)
        btn.setFixedSize(28, 28)
        btn.clicked.connect(fn)
        row.addWidget(btn)
    return row


class BatchTab(QWidget):
    changed = Signal()  # 설정 변경 → 저장
    overlayChanged = Signal()  # 격자·좌표 표시 갱신
    selectGrid = Signal()
    selectPoint = Signal(str)
    toggleRequested = Signal()
    stopRequested = Signal()
    collapsedChanged = Signal()  # 박스 접기/펼치기 → 창 높이 줄이기

    def __init__(self, config: Config, parent: QWidget | None = None):
        super().__init__(parent)
        self.config = config
        self._running = False
        cfg = config

        self.status = QLabel("● 대기")
        self.status.setObjectName("Status")
        self.status.setAlignment(Qt.AlignCenter)

        # ---- 보관함 격자 + 아이템 크기 ----
        self.grid_label = QLabel()
        self.grid_label.setObjectName("Metric")
        grid_btn = QPushButton("격자 영역 지정")
        grid_btn.setToolTip("보관함 12×12 칸 전체를 드래그하세요. 정사각형으로 맞춰집니다.")
        grid_btn.clicked.connect(self.selectGrid.emit)
        self.grid_nudge = NudgePad(with_size=True)
        self.grid_nudge.moved.connect(self._nudge_grid)
        self.grid_nudge.resized.connect(self._resize_grid)
        self.show_overlay = QCheckBox("격자·좌표 표시")
        self.show_overlay.setChecked(cfg.batch_show_overlay)
        self.show_overlay.toggled.connect(self._on_overlay_toggled)

        size_title = QLabel("아이템 크기")
        size_title.setObjectName("SectionTitle")
        size_title.setAlignment(Qt.AlignHCenter)
        self.size_picker = SizePicker(cfg.batch_item_w, cfg.batch_item_h)
        self.size_picker.sizeChanged.connect(self._on_size)
        self.size_label = QLabel()
        self.size_label.setObjectName("Hint")
        self.size_label.setAlignment(Qt.AlignHCenter)
        size_col = QVBoxLayout()
        size_col.setSpacing(6)
        size_col.addWidget(size_title)
        size_col.addWidget(self.size_picker, 0, Qt.AlignHCenter)
        size_col.addWidget(self.size_label)
        size_col.addStretch()

        nudge_title = QLabel("세부조정")
        nudge_title.setObjectName("SectionTitle")
        # 왼쪽 열: 영역 정보 → 세부조정 → (아래) 격자 영역 지정 / 표시
        left_col = QVBoxLayout()
        left_col.setSpacing(6)
        left_col.addWidget(self.grid_label)
        left_col.addSpacing(4)
        left_col.addWidget(nudge_title)
        left_col.addWidget(self.grid_nudge, 0, Qt.AlignLeft)
        left_col.addStretch()
        left_col.addWidget(grid_btn, 0, Qt.AlignLeft)
        left_col.addWidget(self.show_overlay)

        self.preview = GridPreview()
        gl = QHBoxLayout()
        gl.setSpacing(0)
        gl.addLayout(left_col)
        gl.addSpacing(30)
        gl.addLayout(size_col)
        gl.addSpacing(16)  # 아이템 크기와 미리보기 사이 여백
        gl.addStretch()
        gl.addWidget(self.preview, 0, Qt.AlignTop)

        grid_box = Section("보관함 격자 (12×12)")
        grid_box.body.setLayout(gl)
        gl.setContentsMargins(0, 0, 0, 0)
        self.grid_box = grid_box

        # ---- 좌표 ----
        point_box = Section("좌표", collapsible=True, expanded=cfg.batch_points_expanded)
        point_box.toggled.connect(self._on_points_toggled)
        pg = QGridLayout(point_box.body)
        pg.setContentsMargins(0, 0, 0, 0)
        self.point_labels: dict[str, QLabel] = {}
        for row, (key, label) in enumerate(POINT_LABELS.items()):
            name = QLabel(f"{row + 1}. {label}")
            value = QLabel()
            value.setObjectName("Metric")
            pick = QPushButton("지정")
            pick.clicked.connect(lambda _c=False, k=key: self.selectPoint.emit(k))
            clear = QPushButton("✕")
            clear.setObjectName("IconButton")
            clear.setToolTip("좌표 지우기")
            clear.clicked.connect(lambda _c=False, k=key: self.set_point(k, None))
            pg.addWidget(name, row, 0)
            pg.addWidget(value, row, 1)
            pg.addWidget(pick, row, 2)
            pg.addWidget(clear, row, 3)
            self.point_labels[key] = value
        pg.setColumnStretch(1, 1)
        self.point_box = point_box

        # ---- 실행 ----
        self.count = QSpinBox()
        self.count.setSuffix(" 개")
        self.count.setMinimumWidth(90)
        self.count.valueChanged.connect(self._on_count)
        self.chaos = QSpinBox()
        self.chaos.setRange(1, 100000)
        self.chaos.setSuffix(" 개")
        self.chaos.setMinimumWidth(90)
        self.chaos.setValue(cfg.batch_chaos_limit)
        self.chaos.setToolTip("모든 아이템에 걸쳐 사용할 카오스 오브 총량 (Shift+클릭 1회 = 1개).\n"
                              "▲▼는 100개 단위. 도달하면 진행 중이던 아이템을 제작대에 둔 채 정지합니다.")
        self.chaos.valueChanged.connect(lambda v: self._set("batch_chaos_limit", v))
        self.chaos.valueChanged.connect(lambda _v: self._running or self.set_idle_progress())
        self.delay = QSpinBox()
        self.delay.setRange(50, 3000)
        self.delay.setSingleStep(50)
        self.delay.setSuffix(" ms")
        self.delay.setValue(cfg.batch_step_delay_ms)
        self.delay.setToolTip("아이템 이동·화면 전환 클릭 사이의 대기 시간. 게임 반응이 느리면 늘리세요.")
        self.delay.valueChanged.connect(lambda v: self._set("batch_step_delay_ms", v))
        run_box = Section("실행")
        rf = QFormLayout(run_box.body)
        rf.setContentsMargins(0, 0, 0, 0)
        rf.addRow("아이템 개수", stepper(self.count, lambda: self.count.stepBy(-1), lambda: self.count.stepBy(1)))
        rf.addRow("카오스 사용 한도", stepper(self.chaos, lambda: self._step_chaos(-1), lambda: self._step_chaos(1)))
        rf.addRow("단계 대기", stepper(self.delay, lambda: self.delay.stepBy(-1), lambda: self.delay.stepBy(1)))
        self.run_box = run_box

        self.progress = QLabel()
        self.progress.setObjectName("Metric")
        self.progress.setAlignment(Qt.AlignCenter)
        self.start_btn = QPushButton("▶  시작")
        self.start_btn.setObjectName("Primary")
        self.start_btn.clicked.connect(self.toggleRequested.emit)
        self.stop_btn = QPushButton("■  정지")
        self.stop_btn.setObjectName("Danger")
        self.stop_btn.clicked.connect(self.stopRequested.emit)
        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn, 1)
        buttons.addWidget(self.stop_btn, 1)

        usage = QLabel("① 매크로 탭에서 제작대 아이템의 감지 영역·기준을 맞추고 검색창에 정규식 입력\n"
                       "② 보관함 격자 지정, 아이템 크기 선택 (왼쪽 위부터 세로로 빈틈없이 채워둘 것)\n"
                       "③ 좌표 5개 지정 → 인벤토리 첫 칸은 비워 두기\n"
                       "④ 보관함 탭을 연 상태에서 시작 키")
        usage.setObjectName("Hint")

        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(grid_box)
        layout.addWidget(point_box)
        layout.addWidget(run_box)
        layout.addWidget(self.progress)
        layout.addLayout(buttons)
        layout.addWidget(usage)
        layout.addStretch()

        self._apply_count_range()
        self.set_grid(cfg.batch_grid, save=False)
        for key in POINT_LABELS:
            self._show_point(key)
        self.set_idle_progress()

    # ---- 설정 ----
    def _set(self, attr: str, value) -> None:
        setattr(self.config, attr, value)
        self.changed.emit()

    def _on_size(self, w: int, h: int) -> None:
        self.config.batch_item_w, self.config.batch_item_h = w, h
        self._apply_count_range()
        self.changed.emit()

    def _apply_count_range(self) -> None:
        cap = max_items(self.config.batch_item_w, self.config.batch_item_h)
        self.count.blockSignals(True)
        self.count.setRange(1, cap)
        self.count.setValue(min(max(1, self.config.batch_count), cap))
        self.count.blockSignals(False)
        self.count.setToolTip(f"이 크기는 최대 {cap}개까지 들어갑니다.")
        self.config.batch_count = self.count.value()
        self._refresh_layout()

    def _on_count(self, value: int) -> None:
        self._set("batch_count", value)
        self._refresh_layout()

    def _step_chaos(self, direction: int) -> None:
        """100개 단위로 맞춰 증감 (예: 250 → ▲ 300, ▼ 200)."""
        v = self.chaos.value()
        if direction > 0:
            v = (v // CHAOS_STEP + 1) * CHAOS_STEP
        else:
            v = max(CHAOS_STEP, ((v - 1) // CHAOS_STEP) * CHAOS_STEP) if v > CHAOS_STEP else v
        self.chaos.setValue(v)

    def _refresh_layout(self) -> None:
        c = self.config
        self.preview.set_layout(c.batch_item_w, c.batch_item_h, c.batch_count)
        self.size_picker.set_size(c.batch_item_w, c.batch_item_h)
        self.size_label.setText(f"최대 {max_items(c.batch_item_w, c.batch_item_h)}개")
        if not self._running:
            self.set_idle_progress()
        self.overlayChanged.emit()

    def _on_overlay_toggled(self, on: bool) -> None:
        self._set("batch_show_overlay", on)
        self.overlayChanged.emit()

    def _on_points_toggled(self, expanded: bool) -> None:
        self._set("batch_points_expanded", expanded)
        for w in (self.point_box, self):  # 접힌 크기를 바로 반영한 뒤 창 높이 조정
            w.layout().invalidate()
            w.layout().activate()
        self.collapsedChanged.emit()

    def _nudge_grid(self, dx: int, dy: int) -> None:
        g = self.config.batch_grid
        if g is not None:
            self.set_grid(Region(g.x + dx, g.y + dy, g.w, g.h))

    def _resize_grid(self, d: int) -> None:
        g = self.config.batch_grid
        if g is not None and g.w + d >= MIN_GRID_PX:
            self.set_grid(Region(g.x, g.y, g.w + d, g.h + d))

    def set_grid(self, region: Region | None, save: bool = True) -> None:
        self.config.batch_grid = region
        if region:
            self.grid_label.setText(f"X {region.x}, Y {region.y}\n{region.w} × {region.h}  (칸 {region.w / GRID:.1f}px)")
            self.grid_box.set_summary(f"{region.w}×{region.h}")
        else:
            self.grid_label.setText("격자 영역이\n설정되지 않았습니다")
            self.grid_box.set_summary("미설정")
        self.grid_nudge.setEnabled(region is not None)
        if save:
            self.changed.emit()
        self.overlayChanged.emit()

    def set_point(self, key: str, xy: tuple[int, int] | None) -> None:
        if xy is None:
            self.config.batch_points.pop(key, None)
        else:
            self.config.batch_points[key] = [int(xy[0]), int(xy[1])]
        self._show_point(key)
        self.changed.emit()
        self.overlayChanged.emit()

    def _show_point(self, key: str) -> None:
        v = self.config.batch_points.get(key)
        self.point_labels[key].setText(f"X {v[0]}, Y {v[1]}" if v else "미설정")
        n = sum(1 for k in POINT_LABELS if k in self.config.batch_points)
        self.point_box.set_summary(f"{n} / {len(POINT_LABELS)}")

    # ---- 오버레이 데이터 ----
    def overlay_boxes(self) -> list[tuple[int, int, int, int]]:
        c = self.config
        return [(s.col, s.row, s.w, s.h) for s in slots(c.batch_item_w, c.batch_item_h, c.batch_count)]

    def overlay_points(self) -> list[tuple[str, int, int]]:
        return [(label, *self.config.batch_points[k])
                for k, label in POINT_LABELS.items() if k in self.config.batch_points]

    # ---- 실행 상태 ----
    def set_hotkey_labels(self, toggle: str, stop: str) -> None:
        self.start_btn.setText(f"▶  시작  ({toggle})")
        self.stop_btn.setText(f"■  정지  ({stop})")

    def set_running(self, running: bool) -> None:
        self._running = running
        for w in (self.grid_box, self.point_box, self.run_box):
            w.setEnabled(not running)

    def set_idle_progress(self) -> None:
        self.progress.setText(f"아이템 0/{self.config.batch_count} · 카오스 0/{self.config.batch_chaos_limit}")

    def set_progress(self, pr: BatchProgress) -> None:
        self.progress.setText(f"아이템 {pr.item}/{pr.total} · 카오스 {pr.chaos_used}/{self.config.batch_chaos_limit}"
                              f"\n{pr.step}")

    def set_status(self, state: str, text: str) -> None:
        self.status.setText(text)
        self.status.setProperty("state", state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
