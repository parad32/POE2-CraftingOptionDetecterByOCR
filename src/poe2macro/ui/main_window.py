"""메인 창: [매크로] [연속 제작] [옵션 DB] [즐겨찾기] [설정] 탭."""
from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout,
    QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSlider, QSpinBox, QTabWidget, QToolButton,
    QVBoxLayout, QWidget,
)

from poe2macro import APP_NAME, GITHUB_REPO, __version__
from poe2macro.capture import ScreenGrabber
from poe2macro.config import Config, Region, app_dir
from poe2macro.batch_engine import POINT_LABELS, BatchProgress, BatchResult, BatchStop
from poe2macro.controller import BatchController, MacroController
from poe2macro.detector import Metrics, analyze, capture_region, detect_mask, frame_stats, is_lit
from poe2macro.hotkeys import AVAILABLE_KEYS, HotkeyListener, key_label
from poe2macro.input_sim import paste_at
from poe2macro.macro_engine import RunResult, StopReason
from poe2macro.ui import icons
from poe2macro.ui.batch_confirm import BatchConfirm
from poe2macro.ui.batch_tab import BatchTab
from poe2macro.ui.collapsible import Section
from poe2macro.ui.help_dialog import HelpDialog
from poe2macro.ui.mod_picker_tab import ModPickerTab
from poe2macro.ui.nudge import NudgePad
from poe2macro.ui.region_overlay import BatchOverlay, RegionOverlay
from poe2macro.ui.region_selector import RegionSelector
from poe2macro.ui.regex_tab import RegexTab
from poe2macro.ui.update_ui import UpdateController

log = logging.getLogger(__name__)

CALIB_COUNTDOWN_S = 3
CALIB_SAMPLE_S = 3.0  # 기준 측정 시간 — 테두리 깜빡임(약 1.4초 주기)을 2번 이상 포함하도록
CALIB_SAMPLE_MS = 40  # 기준 측정 중 캡처 간격
MIN_LINE_PIXELS = 40  # 테두리 선 박스가 이보다 작으면 측정 불가
DB_DEFAULT_SIZE = QSize(980, 880)  # 옵션 DB 탭 첫 진입 시 창 크기
NUDGE_RIGHT = 66  # 감지 영역 방향키와 박스 오른쪽 끝 사이 간격
UPDATE_CHECK_DELAY_MS = 3000  # 시작 후 업데이트 확인까지 대기 (첫 화면 표시를 방해하지 않도록)


class MainWindow(QMainWindow):
    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.controller = MacroController(config, self)
        self.overlay = RegionOverlay()
        self.batch = BatchController(config, self)
        self.batch_overlay = BatchOverlay()
        self.overlay.set_capture_visible(config.overlay_in_capture)
        self.batch_overlay.set_capture_visible(config.overlay_in_capture)
        self._batch_confirm: BatchConfirm | None = None
        self.hotkeys = HotkeyListener(self)
        self._selector: RegionSelector | None = None
        self._preview_grabber: ScreenGrabber | None = None
        self._preview_mask = None
        self._last_tab: int | None = None
        self._compact_size: QSize | None = None  # 옵션 DB 탭에 들어가기 전 창 크기
        self._calib_target: str | None = None
        self._calib_left = 0

        self._save_timer = QTimer(self, singleShot=True, interval=400)
        self._save_timer.timeout.connect(self._save_now)
        self._preview_timer = QTimer(self, interval=250)
        self._preview_timer.timeout.connect(self._preview_tick)
        self._calib_timer = QTimer(self, interval=1000)
        self._calib_timer.timeout.connect(self._calib_tick)
        self._sample_timer = QTimer(self, interval=CALIB_SAMPLE_MS)
        self._sample_timer.timeout.connect(self._sample_tick)
        self._samples: list[float] = []
        self._sample_frames: list = []
        self._sample_left = 0

        self.setWindowTitle(f"{APP_NAME} v{__version__}")
        self.setMinimumWidth(460)

        title = QLabel("POE2 CRAFT MACRO")
        title.setObjectName("Title")
        self.on_top = QCheckBox("항상 위")
        self.on_top.setChecked(config.always_on_top)
        self.on_top.toggled.connect(self._set_on_top)
        self.help_btn = QToolButton()
        self.help_btn.setObjectName("HelpButton")
        self.help_btn.setIcon(icons.icon(icons.HELP))
        self.help_btn.setIconSize(QSize(26, 26))
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setToolTip("사용법 — 지금 보고 있는 탭의 사용 방법을 보여줍니다")
        self.help_btn.clicked.connect(self.show_help)
        self._help: HelpDialog | None = None
        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.help_btn)
        header.addSpacing(6)
        header.addWidget(self.on_top)

        tabs = QTabWidget()
        tabs.setIconSize(QSize(18, 18))
        tabs.setUsesScrollButtons(False)  # 탭 5개가 항상 다 보이도록 (창 최소 너비에 반영)
        tabs.addTab(self._build_macro_tab(), icons.icon(icons.MACRO), "매크로")
        self.batch_tab = BatchTab(config)
        self.batch_tab.changed.connect(self.schedule_save)
        self.batch_tab.overlayChanged.connect(self._refresh_batch_overlay)
        self.batch_tab.selectGrid.connect(self.open_grid_selector)
        self.batch_tab.selectPoint.connect(self.open_point_selector)
        self.batch_tab.toggleRequested.connect(self.toggle_batch)
        self.batch_tab.stopRequested.connect(self.stop_macro)
        self.batch_tab.collapsedChanged.connect(lambda: QTimer.singleShot(0, self._shrink_to_content))
        tabs.addTab(self.batch_tab, icons.icon(icons.BATCH), "연속 제작")
        self.regex_tab = RegexTab(config)
        self.regex_tab.changed.connect(self.schedule_save)
        self.db_tab = ModPickerTab(config)
        self.db_tab.changed.connect(self.schedule_save)
        self.db_tab.addFavorites.connect(self._on_add_favorites)
        tabs.addTab(self.db_tab, icons.icon(icons.LENS), "옵션 DB")
        tabs.addTab(self.regex_tab, icons.icon(icons.BOOKMARK), "즐겨찾기")
        tabs.addTab(self._build_settings_tab(), "설정")
        self.tabs = tabs
        tabs.currentChanged.connect(self._on_tab_changed)
        self._on_tab_changed(tabs.currentIndex())

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 4, 10, 10)
        layout.addLayout(header)
        layout.addWidget(tabs)
        self.setCentralWidget(central)

        # 시그널 연결
        self.controller.started.connect(self._on_started)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_finished)
        self.batch.started.connect(self._on_batch_started)
        self.batch.progress.connect(self._on_batch_progress)
        self.batch.finished.connect(self._on_batch_finished)
        self.hotkeys.triggered.connect(self._on_hotkey)
        self._apply_hotkeys()
        self.hotkeys.start()

        self._set_on_top(config.always_on_top)
        self._apply_region(config.region, config.inner, save=False)
        self._set_search_point(config.search_point or None)
        self.regex_tab.paste_handler = self._paste_to_search
        self.db_tab.paste_handler = self._paste_to_search
        self._update_calib_label()
        self._set_status("idle", "● 대기")
        self._preview_timer.start()
        if config.update_check_on_start:
            QTimer.singleShot(UPDATE_CHECK_DELAY_MS, lambda: self.updates.check(manual=False))

    # ================================================================ UI 구성
    def _build_macro_tab(self) -> QWidget:
        cfg = self.config
        self.status = QLabel()
        self.status.setObjectName("Status")
        self.status.setAlignment(Qt.AlignCenter)

        # 클릭 속도 (M-2)
        self.interval_slider = QSlider(Qt.Horizontal)
        self.interval_slider.setRange(50, 1000)
        self.interval_slider.setSingleStep(10)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(50, 1000)
        self.interval_spin.setSingleStep(10)
        self.interval_spin.setSuffix(" ms")
        self.interval_slider.setValue(cfg.click_interval_ms)
        self.interval_spin.setValue(cfg.click_interval_ms)
        self.interval_slider.valueChanged.connect(self.interval_spin.setValue)
        self.interval_spin.valueChanged.connect(self.interval_slider.setValue)
        self.interval_spin.valueChanged.connect(lambda v: self._set_cfg("click_interval_ms", v))
        speed = QHBoxLayout()
        speed.addWidget(self.interval_slider, 1)
        speed.addWidget(self.interval_spin)

        self.max_clicks = QSpinBox()
        self.max_clicks.setRange(1, 100000)
        self.max_clicks.setValue(cfg.max_clicks)
        self.max_clicks.setSuffix(" 회")
        self.max_clicks.setMinimumWidth(110)
        self.max_clicks.valueChanged.connect(lambda v: self._set_cfg("max_clicks", v))
        self.max_clicks.valueChanged.connect(lambda _v: self._refresh_clicks_label())
        self.unlimited = QCheckBox("제한 없음")
        self.unlimited.setChecked(cfg.max_clicks_unlimited)
        self.unlimited.setToolTip("체크하면 옵션이 나오거나 직접 정지할 때까지 무제한으로 클릭합니다.")
        self.unlimited.toggled.connect(self._on_unlimited_toggled)
        self._apply_unlimited_view()
        max_row = QHBoxLayout()
        max_row.addWidget(self.max_clicks, 1)
        max_row.addWidget(self.unlimited)

        speed_box = Section("클릭")
        form = QFormLayout(speed_box.body)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("클릭 간격", speed)
        form.addRow("최대 클릭 수", max_row)

        # 영역 (O-1, O-3, O-4)
        self.region_label = QLabel()
        self.region_label.setObjectName("Metric")
        self.region_btn = QPushButton()
        self.region_btn.setIcon(icons.icon(icons.EYE))
        self.region_btn.setIconSize(QSize(20, 20))
        self.region_btn.clicked.connect(self.open_region_selector)
        self.show_overlay = QCheckBox("빨간 테두리 표시")
        self.show_overlay.setChecked(cfg.show_overlay)
        self.show_overlay.toggled.connect(self._on_overlay_toggled)
        self.overlay_capture = QCheckBox("녹화에도 표시")
        self.overlay_capture.setToolTip("감지 영역 테두리와 연속 제작 격자를 OBS·Game Bar 등 녹화·캡처에도 보이게 합니다.\n"
                                        "선은 측정 영역 바깥에 그려져 감지에는 영향이 없습니다. 녹화가 끝나면 꺼두세요.")
        self.overlay_capture.setChecked(cfg.overlay_in_capture)
        self.overlay_capture.toggled.connect(self._on_overlay_capture_toggled)
        self.region_box = Section("감지 영역", collapsible=True, expanded=cfg.region_section_expanded)
        self.region_box.toggled.connect(lambda v: self._on_section_toggled("region_section_expanded", v))
        rg = QGridLayout(self.region_box.body)
        rg.setContentsMargins(0, 0, 0, 0)
        # 방향키는 박스(제목 포함) 세로 가운데, 오른쪽에서 NUDGE_RIGHT 만큼 안쪽에 직접 배치
        self.region_nudge = NudgePad(parent=self.region_box)
        self.region_nudge.setToolTip("감지 영역(안쪽·바깥 액자 전체)을 1px씩 옮깁니다. 기준값은 유지됩니다.")
        self.region_nudge.moved.connect(self._nudge_region)
        self.region_nudge.adjustSize()
        self.region_box.installEventFilter(self)
        self.region_box.toggled.connect(lambda _v: self._place_region_nudge())
        rg.addWidget(self.region_label, 0, 0, 1, 2)
        rg.addWidget(self.region_btn, 1, 0)
        overlay_row = QHBoxLayout()
        overlay_row.setContentsMargins(0, 0, 0, 0)
        overlay_row.addWidget(self.show_overlay)
        overlay_row.addWidget(self.overlay_capture)
        overlay_row.addStretch(1)
        rg.addLayout(overlay_row, 1, 1)
        rg.setColumnStretch(1, 1)
        rg.setColumnMinimumWidth(2, self.region_nudge.width() + NUDGE_RIGHT)  # 방향키 자리

        # 감지 (O-2)
        self.metric_label = QLabel("-")
        self.metric_label.setObjectName("Metric")
        self.calib_label = QLabel()
        self.calib_label.setObjectName("Hint")
        self.calib_unlit_btn = QPushButton("미점등 기준 측정")
        self.calib_unlit_btn.setToolTip("옵션이 없는(테두리가 빛나지 않는) 상태에서 측정합니다.\n"
                                        "누른 뒤 3초 안에 화폐를 든 채 마우스를 아이템 위에 올리세요.")
        self.calib_unlit_btn.clicked.connect(lambda: self._start_calibration("unlit"))
        self.calib_lit_btn = QPushButton("점등 기준 측정")
        self.calib_lit_btn.setToolTip("(선택) 옵션이 감지된(컬러) 상태에서 측정하면 임계값이 더 정확해집니다.")
        self.calib_lit_btn.clicked.connect(lambda: self._start_calibration("lit"))
        calib_reset = QPushButton("초기화")
        calib_reset.clicked.connect(self._reset_calibration)
        self.diag_btn = QPushButton("감지 진단 (3초)")
        self.diag_btn.setToolTip("3초 동안 매 프레임 발광 값을 재서 최소·평균·최대를 보여주고 app.log에 기록합니다.\n"
                                 "테두리 깜빡임이 얼마나 밝게 잡히는지 확인할 때 쓰세요.")
        self.diag_btn.clicked.connect(lambda: self._start_calibration("diag"))
        self.detect_box = Section("감지 상태", collapsible=True, expanded=cfg.detect_section_expanded)
        self.detect_box.toggled.connect(lambda v: self._on_section_toggled("detect_section_expanded", v))
        dg = QGridLayout(self.detect_box.body)
        dg.setContentsMargins(0, 0, 0, 0)
        dg.addWidget(self.metric_label, 0, 0, 1, 3)
        dg.addWidget(self.calib_label, 1, 0, 1, 3)
        dg.addWidget(self.calib_unlit_btn, 2, 0)
        dg.addWidget(self.calib_lit_btn, 2, 1)
        dg.addWidget(calib_reset, 2, 2)
        dg.addWidget(self.diag_btn, 3, 0, 1, 3)

        # 게임 검색창 위치 (복사 → 클릭 후 붙여넣기)
        self.search_label = QLabel()
        self.search_label.setObjectName("Metric")
        search_btn = QPushButton("검색창 위치 지정")
        search_btn.setIcon(icons.icon(icons.LENS))
        search_btn.setIconSize(QSize(20, 20))
        search_btn.setToolTip("게임 보관함 아래 '아이템 강조하기' 입력칸을 한 번 클릭해 지정합니다.\n"
                              "즐겨찾기·옵션 DB의 복사 버튼을 누르면 이 칸을 클릭해 정규식을 붙여넣습니다.")
        search_btn.clicked.connect(self.open_search_selector)
        search_clear = QPushButton("해제")
        search_clear.clicked.connect(lambda: self._set_search_point(None))
        self.search_box = Section("검색창 위치", collapsible=True, expanded=cfg.search_section_expanded)
        self.search_box.toggled.connect(lambda v: self._on_section_toggled("search_section_expanded", v))
        sg = QGridLayout(self.search_box.body)
        sg.setContentsMargins(0, 0, 0, 0)
        sg.addWidget(self.search_label, 0, 0, 1, 2)
        sg.addWidget(search_btn, 1, 0)
        sg.addWidget(search_clear, 1, 1)

        self.clicks_label = QLabel(self._clicks_text(0))
        self.clicks_label.setObjectName("Metric")
        self.clicks_label.setAlignment(Qt.AlignCenter)

        self.start_btn = QPushButton()
        self.start_btn.setObjectName("Primary")
        self.start_btn.clicked.connect(self.toggle_macro)
        self.stop_btn = QPushButton()
        self.stop_btn.setObjectName("Danger")
        self.stop_btn.clicked.connect(self.stop_macro)
        run_row = QHBoxLayout()
        run_row.addWidget(self.start_btn, 1)
        run_row.addWidget(self.stop_btn, 1)

        usage = QLabel("① 게임 검색창에 정규식 입력\n"
                       "② 영역 설정: 안쪽 → 바깥 2회 드래그로 테두리만 감싸기\n"
                       "③ 화폐를 들고 아이템 위에 마우스 → 시작 키\n"
                       "④ 테두리가 빛나면 자동으로 멈춤")
        usage.setObjectName("Hint")

        w = QWidget()
        layout = QVBoxLayout(w)
        layout.addWidget(self.status)
        layout.addWidget(speed_box)
        layout.addWidget(self.region_box)
        layout.addWidget(self.detect_box)
        layout.addWidget(self.search_box)
        layout.addWidget(self.clicks_label)
        layout.addLayout(run_row)
        layout.addWidget(usage)
        layout.addStretch()
        return w

    def _build_settings_tab(self) -> QWidget:
        cfg = self.config

        def key_combo(attr: str) -> QComboBox:
            combo = QComboBox()
            for name, label in AVAILABLE_KEYS.items():
                combo.addItem(label, name)
            combo.setCurrentIndex(max(0, combo.findData(getattr(cfg, attr))))
            combo.currentIndexChanged.connect(lambda _i, c=combo, a=attr: self._on_hotkey_changed(a, c.currentData()))
            return combo

        keys_box = Section("단축키 (게임 중에도 동작)")
        kf = QFormLayout(keys_box.body)
        kf.setContentsMargins(0, 0, 0, 0)
        kf.addRow("시작 / 정지 (토글)", key_combo("hotkey_toggle"))
        kf.addRow("영역 설정", key_combo("hotkey_region"))
        kf.addRow("긴급 정지", key_combo("hotkey_stop"))

        wait = QSpinBox()
        wait.setRange(50, 5000)
        wait.setSingleStep(50)
        wait.setSuffix(" ms")
        wait.setValue(cfg.max_wait_ms)
        wait.setToolTip("클릭 후 화면이 바뀔 때까지 기다리는 최대 시간.\n"
                        "화면이 바뀌면 즉시 다음 판정으로 넘어갑니다.")
        wait.valueChanged.connect(lambda v: self._set_cfg("max_wait_ms", v))

        margin = QDoubleSpinBox()
        margin.setDecimals(3)
        margin.setRange(0.001, 0.200)
        margin.setSingleStep(0.005)
        margin.setValue(cfg.calibration.margin)
        margin.setToolTip("미점등 기준값에 더하는 여유분. 작을수록 민감(오감지 증가), 클수록 둔감.")
        margin.valueChanged.connect(self._on_margin_changed)

        engine_box = Section("감지 / 대기")
        ef = QFormLayout(engine_box.body)
        ef.setContentsMargins(0, 0, 0, 0)
        ef.addRow("화면 갱신 최대 대기", wait)
        ef.addRow("감지 여유분(민감도)", margin)
        confirm = QSpinBox()
        confirm.setRange(0, 2000)
        confirm.setSingleStep(100)
        confirm.setSuffix(" ms")
        confirm.setValue(cfg.confirm_ms)
        confirm.setToolTip("테두리가 빛나도 이 시간 동안 계속 빛나야 '옵션 감지'로 멈춥니다.\n"
                           "화폐를 올려두면 생기는 테두리 깜빡임을 한 번 더 걸러내는 안전장치입니다. 테두리 선 방식에서는 깜빡임이 임계값에 닿지 않아 보통 0.2초면 충분합니다.\n"
                           "확인하는 동안에는 클릭하지 않습니다. 0 = 바로 멈춤.")
        confirm.valueChanged.connect(lambda v: self._set_cfg("confirm_ms", v))
        ef.addRow("점등 유지 확인", confirm)

        mouse_stop = QCheckBox("마우스가 움직이면 정지")
        mouse_stop.setChecked(cfg.stop_on_mouse_move)
        mouse_stop.toggled.connect(lambda v: self._set_cfg("stop_on_mouse_move", v))
        tol = QSpinBox()
        tol.setRange(5, 500)
        tol.setSuffix(" px")
        tol.setValue(cfg.mouse_tolerance_px)
        tol.valueChanged.connect(lambda v: self._set_cfg("mouse_tolerance_px", v))
        sound = QCheckBox("옵션 감지 시 알림음")
        sound.setChecked(cfg.sound_on_detect)
        sound.toggled.connect(lambda v: self._set_cfg("sound_on_detect", v))
        limit = QSpinBox()
        limit.setRange(10, 1000)
        limit.setSuffix(" 자")
        limit.setValue(cfg.search_max_len)
        limit.setToolTip("게임 검색창 글자 수 제한 (초과 시 즐겨찾기·옵션 DB 탭에서 경고)")
        limit.valueChanged.connect(self._on_limit_changed)

        safety_box = Section("안전 / 기타")
        sf = QFormLayout(safety_box.body)
        sf.setContentsMargins(0, 0, 0, 0)
        sf.addRow(mouse_stop)
        sf.addRow("허용 이동 거리", tol)
        sf.addRow(sound)

        quote = QCheckBox("복사할 때 따옴표(\"…\")로 감싸기")
        quote.setChecked(cfg.quote_on_copy)
        quote.setToolTip("게임 검색창은 공백으로 단어를 나눕니다.\n"
                         "공백이 있는 정규식을 하나로 검색하도록 전체를 따옴표로 감쌉니다.")
        quote.toggled.connect(lambda v: self._on_search_setting("quote_on_copy", v))
        auto_copy = QCheckBox("정규식을 클릭하면 바로 복사")
        auto_copy.setChecked(cfg.auto_copy)
        auto_copy.setToolTip("즐겨찾기 항목이나 옵션 DB 티어를 클릭할 때마다 결과 정규식을 클립보드에 복사합니다.")
        auto_copy.toggled.connect(lambda v: self._set_cfg("auto_copy", v))
        confirm = QCheckBox("즐겨찾기 삭제 전 확인 묻기")
        confirm.setChecked(cfg.confirm_delete)
        confirm.setToolTip("끄면 즐겨찾기의 ✕ / 삭제 버튼을 누르는 즉시 삭제합니다.")
        confirm.toggled.connect(lambda v: self._set_cfg("confirm_delete", v))
        search_box = Section("검색 정규식 / 즐겨찾기")
        qf = QFormLayout(search_box.body)
        qf.setContentsMargins(0, 0, 0, 0)
        qf.addRow(auto_copy)
        qf.addRow(confirm)
        qf.addRow(quote)
        qf.addRow("검색창 글자 제한", limit)

        # 업데이트 (GitHub Releases)
        self.updates = UpdateController(cfg, self, lambda: self._any_running(), self._save_now)
        version_label = QLabel(f"현재 버전  v{__version__}")
        version_label.setObjectName("Metric")
        self.update_status = QLabel("")
        self.update_status.setObjectName("Hint")
        self.updates.statusChanged.connect(self.update_status.setText)
        check_on_start = QCheckBox("시작할 때 업데이트 확인")
        check_on_start.setChecked(cfg.update_check_on_start)
        check_on_start.toggled.connect(lambda v: self._set_cfg("update_check_on_start", v))
        check_now = QPushButton("업데이트 확인")
        check_now.clicked.connect(lambda: self.updates.check(manual=True))
        update_box = Section("업데이트")
        ug = QGridLayout(update_box.body)
        ug.setContentsMargins(0, 0, 0, 0)
        ug.addWidget(version_label, 0, 0)
        ug.addWidget(self.update_status, 0, 1)
        ug.addWidget(check_on_start, 1, 0)
        ug.addWidget(check_now, 1, 1)

        # 정보 / 출처
        about = QLabel(
            "비공식 팬 제작 도구입니다. Path of Exile 2는 Grinding Gear Games의 상표이며,<br>"
            "이 프로그램은 Grinding Gear Games와 관련이 없습니다.<br>"
            '옵션 데이터: <a href="https://poe2db.tw/kr/Modifiers" style="color:#c8a050">PoE2DB</a>'
            ' (<a href="https://creativecommons.org/licenses/by-nc-sa/3.0/" style="color:#c8a050">CC BY-NC-SA 3.0</a>)<br>'
            f'<a href="https://github.com/{GITHUB_REPO}" style="color:#c8a050">GitHub 저장소</a>'
        )
        about.setObjectName("Hint")
        about.setOpenExternalLinks(True)
        notices = QPushButton("출처 및 라이선스 전체 보기")
        notices.clicked.connect(self._open_notices)
        about_box = Section("정보")
        ab = QVBoxLayout(about_box.body)
        ab.setContentsMargins(0, 0, 0, 0)
        ab.addWidget(about)
        ab.addWidget(notices, 0, Qt.AlignLeft)

        open_dir = QPushButton("설정 폴더 열기")
        open_dir.clicked.connect(lambda: os.startfile(app_dir()))

        w = QWidget()
        layout = QVBoxLayout(w)
        layout.addWidget(keys_box)
        layout.addWidget(engine_box)
        layout.addWidget(safety_box)
        layout.addWidget(search_box)
        layout.addWidget(update_box)
        layout.addWidget(about_box)
        layout.addWidget(open_dir, 0, Qt.AlignLeft)
        layout.addStretch()
        return w

    # ================================================================ 설정
    def _set_cfg(self, attr: str, value) -> None:
        setattr(self.config, attr, value)
        self.schedule_save()

    def schedule_save(self) -> None:
        self._save_timer.start()

    def _save_now(self) -> None:
        try:
            self.config.save()
        except Exception:
            log.exception("설정 저장 실패")

    def _set_on_top(self, on: bool) -> None:
        self.config.always_on_top = on
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()
        self.schedule_save()

    def _on_unlimited_toggled(self, on: bool) -> None:
        self._set_cfg("max_clicks_unlimited", on)
        self._apply_unlimited_view()
        self._refresh_clicks_label()

    def _apply_unlimited_view(self) -> None:
        """제한 없음이면 숫자 대신 '무제한'만 표시 (저장된 숫자는 그대로 유지)."""
        spin, on = self.max_clicks, self.config.max_clicks_unlimited
        spin.blockSignals(True)
        if on:
            spin.setMinimum(0)
            spin.setSpecialValueText("무제한")  # 최소값(0)일 때 표시되는 글자
            spin.setValue(0)
        else:
            spin.setSpecialValueText("")
            spin.setMinimum(1)
            spin.setValue(self.config.max_clicks)
        spin.blockSignals(False)
        spin.setEnabled(not on)

    def _refresh_clicks_label(self) -> None:
        if not self.controller.running:
            self.clicks_label.setText(self._clicks_text(0))

    def _on_section_toggled(self, attr: str, expanded: bool) -> None:
        self._set_cfg(attr, expanded)
        QTimer.singleShot(0, self._shrink_to_content)

    def _on_tab_changed(self, index: int) -> None:
        """현재 탭만 창 최소 크기 계산에 포함 (작은 탭에서는 창을 더 줄일 수 있음).
        옵션 DB 탭에 들어가면 창을 넓히고, 나오면 들어가기 전 크기로 되돌린다."""
        for i in range(self.tabs.count()):
            policy = QSizePolicy.Preferred if i == index else QSizePolicy.Ignored
            self.tabs.widget(i).setSizePolicy(policy, policy)
        db = self.tabs.indexOf(self.db_tab)
        # 고정 최소 너비는 숨은 탭에서도 적용되므로 옵션 DB 탭일 때만 지정
        self.db_tab.setMinimumWidth(ModPickerTab.MIN_WIDTH if index == db else 0)
        self.tabs.updateGeometry()
        if hasattr(self, "batch_overlay"):
            self._refresh_batch_overlay()
        if getattr(self, "_batch_confirm", None) is not None and self.tabs.widget(index) is not self.batch_tab:
            self._batch_confirm.reject()  # 다른 탭으로 가면 연속 제작 시작 확인 취소
        if getattr(self, "_help", None) is not None and self._help.isVisible():
            self._show_help_topic()

        prev, self._last_tab = self._last_tab, index
        if prev is None or prev == index:
            return
        if index == db:
            self._compact_size = self.size()
            target = QSize(*self.config.db_window_size) if len(self.config.db_window_size) == 2 else DB_DEFAULT_SIZE
            QTimer.singleShot(0, lambda: self._resize_to(target))
        elif prev == db:
            self._set_cfg("db_window_size", [self.width(), self.height()])
            target = self._compact_size or QSize(0, 0)
            QTimer.singleShot(0, lambda: self._resize_to(target))

    def _resize_to(self, size: QSize) -> None:
        """최소 크기·화면 크기 안에서 창 크기를 바꾸고, 화면 밖으로 나가면 안쪽으로 옮김."""
        self._refresh_layouts()
        screen = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        frame_extra = self.frameGeometry().size() - self.size()
        size = size.expandedTo(self.minimumSizeHint()).boundedTo(screen.size() - frame_extra)
        self.resize(size)
        frame = self.frameGeometry()
        dx = min(0, screen.right() - frame.right()) or max(0, screen.left() - frame.left())
        dy = min(0, screen.bottom() - frame.bottom()) or max(0, screen.top() - frame.top())
        if dx or dy:
            self.move(self.pos().x() + dx, self.pos().y() + dy)

    def _shrink_to_content(self, retry: bool = True) -> None:
        """섹션을 접으면 남는 빈 공간만큼 창 높이를 줄임."""
        self._refresh_layouts()
        target = self.minimumSizeHint().height()
        self.resize(self.width(), target)
        if retry and self.height() != target:  # 창 최소 크기가 아직 이전 값이면 한 번 더
            QTimer.singleShot(0, lambda: self._shrink_to_content(retry=False))

    def _refresh_layouts(self) -> None:
        """현재 탭부터 창까지 레이아웃 캐시를 비워 최소 크기를 즉시 다시 계산."""
        widget = self.tabs.currentWidget()
        chain = []
        while widget is not None:
            chain.append(widget)
            widget = widget.parentWidget()
        for widget in chain:
            if widget.layout() is not None:
                widget.layout().invalidate()
        for widget in reversed(chain):
            if widget.layout() is not None:
                widget.layout().activate()

    def _fit_buttons(self) -> None:
        """버튼 글자가 잘리지 않도록 글자 폭에 맞춰 최소 너비 지정 (창 최소 크기에 반영됨)."""
        for btn in self.findChildren(QPushButton):
            if btn.objectName() in ("Chip", "IconButton", "StepButton"):
                continue  # 칩·아이콘 버튼은 자체 크기 사용
            btn.ensurePolished()
            text_w = btn.fontMetrics().horizontalAdvance(btn.text())
            icon_w = btn.iconSize().width() + 6 if not btn.icon().isNull() else 0
            btn.setMinimumWidth(text_w + icon_w + 34)
            btn.setMinimumHeight(btn.fontMetrics().height() + 16)
        bar = self.tabs.tabBar()  # 탭 이름이 모두 보이도록
        bar.ensurePolished()
        self.tabs.setMinimumWidth(sum(bar.tabSizeHint(i).width() for i in range(bar.count())) + 6)
        for box in self.findChildren(QCheckBox):  # 체크 표시 + 간격 포함
            box.ensurePolished()
            box.setMinimumWidth(box.fontMetrics().horizontalAdvance(box.text()) + 30)

    def _on_margin_changed(self, value: float) -> None:
        self.config.calibration.margin = value
        self._update_calib_label()
        self.schedule_save()

    def _on_limit_changed(self, value: int) -> None:
        self._on_search_setting("search_max_len", value)

    def _open_notices(self) -> None:
        """설치본의 THIRD_PARTY_NOTICES.md (개발 중이면 저장소 파일), 없으면 GitHub 페이지."""
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
        path = base / "THIRD_PARTY_NOTICES.md"
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QDesktopServices.openUrl(QUrl(f"https://github.com/{GITHUB_REPO}/blob/main/THIRD_PARTY_NOTICES.md"))

    # ================================================================ 검색창 붙여넣기
    def open_search_selector(self) -> None:
        if self._selector is not None or self._any_running():
            return
        self._selector = RegionSelector(
            "게임 보관함의 검색창(아이템 강조하기 입력칸)을 클릭하세요  (Esc / 우클릭: 취소)",
            None, tuple(self.config.search_point) if self.config.search_point else None, mode="point",
        )
        self._selector.selected.connect(lambda xy: (self._clear_selector(), self._set_search_point(xy)))
        self._selector.cancelled.connect(self._clear_selector)
        self._selector.show_selector()

    def _clear_selector(self) -> None:
        self._selector = None

    def _set_search_point(self, xy) -> None:
        self._set_cfg("search_point", [int(xy[0]), int(xy[1])] if xy else [])
        if xy:
            cx, cy = int(xy[0]), int(xy[1])
            self.search_label.setText(f"클릭 위치  X {cx}, Y {cy}")
            self.search_box.set_summary(f"X {cx}, Y {cy}")
        else:
            self.search_label.setText("미설정 — 복사 버튼은 복사만 합니다")
            self.search_box.set_summary("미설정")

    def _paste_to_search(self) -> str:
        """복사 버튼 후처리: 검색창 위치가 있으면 클릭 → 전체 선택 → 붙여넣기."""
        pt = self.config.search_point
        if not pt:
            return "복사됨 ✔  (매크로 탭에서 검색창 위치를 설정하면 바로 붙여넣습니다)"
        if self._any_running():
            return "복사됨 ✔  (매크로 실행 중에는 붙여넣지 않습니다)"
        cx, cy = pt
        threading.Thread(target=self._paste_worker, args=(cx, cy), daemon=True).start()
        return "복사 후 검색창에 붙여넣음 ✔"

    @staticmethod
    def _paste_worker(x: int, y: int) -> None:
        try:
            paste_at(x, y)
        except Exception:
            log.exception("검색창 붙여넣기 실패")

    def _on_add_favorites(self, favs: list) -> None:
        added, skipped = self.regex_tab.add_favorites(favs)
        text = f"즐겨찾기에 {added}개 추가 ✔"
        if skipped:
            text += f" (이미 있는 {skipped}개 건너뜀)"
        self.db_tab.show_message(text)

    def _on_search_setting(self, attr: str, value) -> None:
        """따옴표·숫자 표기·글자 제한 변경 → 정규식 탭과 옵션 DB 탭 다시 계산."""
        self._set_cfg(attr, value)
        self.regex_tab.refresh_limit()
        self.db_tab.refresh_settings()

    # ================================================================ 단축키
    def _apply_hotkeys(self) -> None:
        c = self.config
        self.hotkeys.set_bindings({c.hotkey_toggle: "toggle", c.hotkey_region: "region", c.hotkey_stop: "stop"})
        self.start_btn.setText(f"▶  시작  ({key_label(c.hotkey_toggle)})")
        self.stop_btn.setText(f"■  정지  ({key_label(c.hotkey_stop)})")
        self.region_btn.setText(f"영역 설정  ({key_label(c.hotkey_region)})")
        self.batch_tab.set_hotkey_labels(key_label(c.hotkey_toggle), key_label(c.hotkey_stop))
        self._fit_buttons()

    def _on_hotkey_changed(self, attr: str, name: str) -> None:
        others = {a: getattr(self.config, a) for a in ("hotkey_toggle", "hotkey_region", "hotkey_stop") if a != attr}
        if name in others.values():
            QMessageBox.warning(self, "단축키 중복", f"{key_label(name)} 키는 이미 다른 기능에 쓰이고 있습니다.")
        self._set_cfg(attr, name)
        self._apply_hotkeys()

    def _on_hotkey(self, action: str) -> None:
        if action == "stop":
            self.stop_macro()
        elif action == "toggle":
            self.toggle_current()
        elif action == "region" and not self._any_running():
            self.open_region_selector()

    # ================================================================ 영역
    def open_region_selector(self) -> None:
        """아이템 칸 아래 테두리 선에 걸치는 얇은 박스 하나를 선택 (line 모드)."""
        if self._selector is not None or self._any_running():
            return
        self.overlay.hide()
        previous = self.config.region if self.config.detect_mode == "line" else None
        self._open_selector(
            "제작대 아이템 칸의 아래쪽 테두리 선에 걸치도록 얇게 드래그하세요\n"
            "선 위·아래로 조금씩만 걸치면 됩니다. 아이템 그림은 넣지 마세요  (Esc: 취소)",
            None, previous, self._on_line_selected,
        )

    def _open_selector(self, hint: str, must_contain: Region | None, previous: Region | None, on_selected) -> None:
        self._selector = RegionSelector(hint, must_contain, previous)
        self._selector.selected.connect(on_selected)
        self._selector.cancelled.connect(self._on_region_cancelled)
        self._selector.show_selector()

    def _on_line_selected(self, box: Region) -> None:
        self._selector = None
        if box.w * box.h < MIN_LINE_PIXELS:
            self._apply_region(self.config.region, self.config.inner, save=False)
            QMessageBox.warning(self, "영역 오류", "박스가 너무 작습니다. 테두리 선을 따라 조금 더 길게 드래그하세요.")
            return
        self.config.detect_mode = "line"
        self._apply_region(box, None, save=True)
        # 영역이 바뀌면 이전 기준값은 의미가 없으므로 초기화
        self._reset_calibration()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.region_box and event.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            self._place_region_nudge()
        return super().eventFilter(obj, event)

    def _place_region_nudge(self) -> None:
        box, pad = self.region_box, self.region_nudge
        pad.setVisible(not box.body.isHidden())  # 박스를 접으면 숨김
        pad.move(box.width() - pad.width() - NUDGE_RIGHT, (box.height() - pad.height()) // 2)
        pad.raise_()

    def _nudge_region(self, dx: int, dy: int) -> None:
        """감지 영역 액자 전체를 1px 이동 (기준값 유지)."""
        outer, inner = self.config.region, self.config.inner
        if outer is None or self._any_running():
            return
        move = lambda r: Region(r.x + dx, r.y + dy, r.w, r.h) if r else None  # noqa: E731
        self._apply_region(move(outer), move(inner), save=True)

    def _on_region_cancelled(self) -> None:
        self._selector = None
        self._apply_region(self.config.region, self.config.inner, save=False)

    def _apply_region(self, outer: Region | None, inner: Region | None, save: bool) -> None:
        self.config.region = outer
        self.config.inner = inner if outer else None
        if self._preview_grabber is not None:
            self._preview_grabber.close()
        self._preview_grabber = ScreenGrabber(capture_region(outer, self.config.detect_mode)) if outer else None
        mode = self.config.detect_mode
        self._preview_mask = detect_mask(outer, self.config.inner, mode) if outer else None
        if outer and mode == "line":
            self.region_label.setText(f"테두리 선  X {outer.x}, Y {outer.y}   {outer.w} × {outer.h}")
            self.region_box.set_summary(f"테두리 선 {outer.w}×{outer.h}")
        elif outer:
            text = f"바깥  X {outer.x}, Y {outer.y}   {outer.w} × {outer.h}"
            if self.config.inner:
                i = self.config.inner
                text += f"\n안쪽  X {i.x}, Y {i.y}   {i.w} × {i.h}"
            else:
                text += "\n안쪽  미설정 (가장자리 자동)"
            self.region_label.setText(text)
            inner_text = f"{self.config.inner.w}×{self.config.inner.h}" if self.config.inner else "자동"
            self.region_box.set_summary(f"바깥 {outer.w}×{outer.h} / 안쪽 {inner_text}  (이전 방식 — 영역을 다시 설정하면 테두리 선 방식)")
        else:
            self.region_label.setText("영역이 설정되지 않았습니다")
            self.region_box.set_summary("미설정")
        self.overlay.set_region(outer, self.config.inner)
        self._on_overlay_toggled(self.show_overlay.isChecked())
        if save:
            self.schedule_save()

    def _on_overlay_capture_toggled(self, on: bool) -> None:
        self.overlay.set_capture_visible(on)
        self.batch_overlay.set_capture_visible(on)
        if self.config.overlay_in_capture != on:
            self._set_cfg("overlay_in_capture", on)
        log.info("감지 영역 표시 녹화 %s", "포함" if on else "제외")

    def _on_overlay_toggled(self, on: bool) -> None:
        if self.config.show_overlay != on:
            self._set_cfg("show_overlay", on)
        if on and self.config.region is not None:
            self.overlay.show()
        else:
            self.overlay.hide()

    # ================================================================ 감지 미리보기 / 캘리브레이션
    def _grab_metrics(self) -> Metrics | None:
        got = self._grab_frame_metrics()
        return got[1] if got else None

    def _grab_frame_metrics(self):
        if self._preview_grabber is None:
            return None
        try:
            frame = self._preview_grabber.grab()
            return frame, analyze(frame, self._preview_mask, self.config.detect_mode)
        except Exception:
            log.exception("미리보기 캡처 실패")
            return None

    def _preview_tick(self) -> None:
        if self._any_running():
            return
        m = self._grab_metrics()
        if m is None:
            self.metric_label.setText("-")
            self.detect_box.set_summary("영역 미설정")
            return
        lit = is_lit(m, self.config.calibration)
        state = "점등 ✔" if lit else "미점등"
        self.metric_label.setText(f"발광 {m.glow_ratio:.4f}  밝기 {m.brightness:.2f}  →  {state}")
        self.detect_box.set_summary(f"{m.glow_ratio:.4f} / 임계 {self.config.calibration.threshold():.4f} → {state}")

    def _start_calibration(self, target: str) -> None:
        """target: unlit(미점등 기준) | lit(점등 기준) | diag(진단만)."""
        if self.config.region is None:
            QMessageBox.information(self, "영역 필요", "먼저 감지 영역을 설정하세요.")
            return
        if self._calib_timer.isActive() or self._sample_timer.isActive():
            return
        self._calib_target = target
        self._calib_left = CALIB_COUNTDOWN_S
        self._set_calib_buttons(False)
        self._calib_tick()
        self._calib_timer.start()

    def _set_calib_buttons(self, enabled: bool) -> None:
        for btn in (self.calib_unlit_btn, self.calib_lit_btn, self.diag_btn):
            btn.setEnabled(enabled)

    def _calib_name(self) -> str:
        return {"unlit": "미점등 기준", "lit": "점등 기준", "diag": "감지 진단"}[self._calib_target]

    def _calib_tick(self) -> None:
        if self._calib_left > 0:
            self.calib_label.setText(f"{self._calib_left}초 후 {self._calib_name()} 측정을 시작합니다.\n"
                                     "화폐를 든 채 아이템 위에 마우스를 올려두세요…")
            self._calib_left -= 1
            return
        self._calib_timer.stop()
        # 한 프레임이 아니라 CALIB_SAMPLE_S 동안 여러 프레임 측정 (테두리 깜빡임 대응)
        self._samples = []
        self._sample_frames = []
        self._sample_left = int(CALIB_SAMPLE_S * 1000 / CALIB_SAMPLE_MS)
        self.calib_label.setText(f"{self._calib_name()} 측정 중… ({CALIB_SAMPLE_S:.0f}초)\n게임 화면을 그대로 두세요")
        self._sample_timer.start()

    def _sample_tick(self) -> None:
        got = self._grab_frame_metrics()
        if got is not None:
            frame, m = got
            self._samples.append(m.glow_ratio)
            self._sample_frames.append(frame[..., :3].copy())
        self._sample_left -= 1
        if self._sample_left > 0:
            return
        self._sample_timer.stop()
        self._set_calib_buttons(True)
        samples = self._samples
        if not samples:
            self._update_calib_label()
            return
        lo, hi, avg = min(samples), max(samples), sum(samples) / len(samples)
        log.info("%s: %d프레임 최소 %.4f 평균 %.4f 최대 %.4f 값=%s", self._calib_name(), len(samples), lo, avg, hi,
                 " ".join(f"{v:.4f}" for v in samples))
        stats = f"{len(samples)}프레임  최소 {lo:.4f} / 평균 {avg:.4f} / 최대 {hi:.4f}"
        self._save_diag(self._calib_target, self._sample_frames)
        if self._calib_target == "diag":
            c = self.config.calibration
            over = sum(v > c.threshold() for v in samples)
            self._update_calib_label()
            self.calib_label.setText(self.calib_label.text() + f"\n진단  {stats}\n임계값을 넘은 프레임 {over}개")
            return
        if self._calib_target == "unlit":
            self.config.calibration.unlit_ratio = hi  # 깜빡임의 가장 밝은 순간까지 미점등으로
        else:
            self.config.calibration.lit_ratio = lo  # 점등 중 가장 어두운 순간도 점등으로
        self.schedule_save()
        self._update_calib_label()
        self.calib_label.setText(self.calib_label.text() + f"\n측정  {stats}")

    def _save_diag(self, target: str, frames: list) -> None:
        """측정한 프레임을 diag 폴더에 저장 (원본 이미지 띠 + 프레임별 상세 수치 CSV) — 기준 튜닝용."""
        if not frames or self._preview_mask is None:
            return
        try:
            import numpy as np
            from datetime import datetime
            from PySide6.QtGui import QImage

            folder = app_dir() / "diag"
            folder.mkdir(exist_ok=True)
            stamp = f"{datetime.now():%Y%m%d-%H%M%S}-{target}"
            strip = np.ascontiguousarray(np.concatenate(frames, axis=0))
            h, w = strip.shape[:2]
            QImage(strip.data, w, h, w * 3, QImage.Format_BGR888).save(str(folder / f"{stamp}.png"))
            rows = [frame_stats(f, self._preview_mask) for f in frames]
            keys = list(rows[0].keys()) if rows and rows[0] else []
            lines = ["frame," + ",".join(keys)]
            lines += [f"{i}," + ",".join(f"{r.get(k, 0):.3f}" for k in keys) for i, r in enumerate(rows)]
            (folder / f"{stamp}.csv").write_text("\n".join(lines), encoding="utf-8")
            log.info("진단 저장: %s (.png/.csv, 모드 %s, 박스 %s)", folder / stamp, self.config.detect_mode,
                     self.config.region)
        except Exception:
            log.exception("진단 저장 실패")

    def _reset_calibration(self) -> None:
        self.config.calibration.unlit_ratio = None
        self.config.calibration.lit_ratio = None
        self._update_calib_label()
        self.schedule_save()

    def _update_calib_label(self) -> None:
        c = self.config.calibration
        unlit = "미측정(0 사용)" if c.unlit_ratio is None else f"{c.unlit_ratio:.4f}"
        lit = "미측정" if c.lit_ratio is None else f"{c.lit_ratio:.4f}"
        second = f"임계값 {c.threshold():.4f}"
        if c.lit_ratio is not None and c.unlit_ratio is not None and c.lit_ratio <= c.unlit_ratio:
            second += "   ⚠ 점등값이 미점등값보다 작음 — 다시 측정"
        self.calib_label.setText(f"기준  미점등 {unlit} / 점등 {lit}\n{second}")

    # ================================================================ 매크로
    def toggle_macro(self) -> None:
        if self.controller.running:
            self.stop_macro()
        else:
            self.start_macro()

    def start_macro(self) -> None:
        if (self._selector is not None or self._calib_timer.isActive() or self._sample_timer.isActive()
                or self._any_running()):
            return
        err = self.controller.start()
        if err:
            self._set_status("stopped", "⚠ " + err)

    def stop_macro(self) -> None:
        """정지 버튼·긴급 정지 키: 매크로와 연속 제작 모두 정지."""
        self.controller.stop()
        self.batch.stop()
        if self._batch_confirm is not None:
            self._batch_confirm.reject()

    def _on_started(self) -> None:
        self._set_status("running", "▶ 실행 중…")
        self.overlay.set_state("running")
        self.clicks_label.setText(self._clicks_text(0))

    def _on_progress(self, clicks: int, m: Metrics) -> None:
        self.clicks_label.setText(self._clicks_text(clicks))
        self.metric_label.setText(f"발광 {m.glow_ratio:.4f}  밝기 {m.brightness:.2f}")
        self.detect_box.set_summary(f"{m.glow_ratio:.4f} / 임계 {self.config.calibration.threshold():.4f}")

    def _clicks_text(self, clicks: int) -> str:
        limit = "무제한" if self.config.max_clicks_unlimited else f"{self.config.max_clicks}"
        return f"클릭 {clicks} / {limit}"

    def _on_finished(self, result: RunResult) -> None:
        self.clicks_label.setText(self._clicks_text(result.clicks))
        if result.reason is StopReason.DETECTED:
            self._set_status("detected", "✔ 옵션 감지! 클릭을 멈췄습니다")
            self.overlay.set_state("detected")
            QApplication.alert(self, 0)
        elif result.reason is StopReason.ALREADY_LIT:
            self._set_status("stopped", "⚠ 시작할 때 이미 빛나고 있어 클릭하지 않았습니다 — 이미 원하는 옵션인지, "
                                        "감지 영역·미점등 기준값이 맞는지 확인하세요")
            self.overlay.set_state("idle")
        else:
            text = result.reason.value
            if result.error:
                text += f": {result.error}"
            self._set_status("idle" if result.reason is StopReason.USER else "stopped", "■ " + text)
            self.overlay.set_state("idle")

    def _set_status(self, state: str, text: str) -> None:
        self.status.setText(text)
        self.status.setProperty("state", state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # ================================================================ 사용법
    def _help_topic(self) -> str:
        w = self.tabs.currentWidget()
        if w is self.batch_tab:
            return "batch"
        if w is self.db_tab:
            return "db"
        if w is self.regex_tab:
            return "favorites"
        if self.tabs.currentIndex() == self.tabs.count() - 1:
            return "settings"
        return "macro"

    def show_help(self) -> None:
        if self._help is None:
            self._help = HelpDialog(self)
        self._show_help_topic()
        self._help.show()
        self._help.raise_()
        self._help.activateWindow()

    def _show_help_topic(self) -> None:
        c = self.config
        self._help.show_topic(self._help_topic(), start=key_label(c.hotkey_toggle),
                              region=key_label(c.hotkey_region), stop=key_label(c.hotkey_stop))

    # ================================================================ 연속 제작
    def _any_running(self) -> bool:
        return self.controller.running or self.batch.running

    def toggle_current(self) -> None:
        """시작/정지 키: 실행 중이면 정지, 아니면 지금 보고 있는 탭의 기능을 시작."""
        if self._batch_confirm is not None:  # 확인 창이 떠 있으면 두 번째 F1 = 연속 제작 시작
            self.start_batch()
        elif self._any_running():
            self.stop_macro()
        elif self.tabs.currentWidget() is self.batch_tab:
            self.start_batch()
        else:
            self.start_macro()

    def toggle_batch(self) -> None:
        if self._any_running():
            self.stop_macro()
        else:
            self.start_batch()

    def start_batch(self) -> None:
        """첫 F1/시작: 확인 창 표시 → 한 번 더 누르면 실제 시작."""
        if (self._selector is not None or self._calib_timer.isActive() or self._sample_timer.isActive()
                or self._any_running()):
            return
        if self._batch_confirm is not None:
            self._batch_confirm.accept()
            return
        err = self.batch.validate()
        if err:
            self.batch_tab.set_status("stopped", "⚠ " + err)
            return
        c = self.config
        dlg = BatchConfirm(key_label(c.hotkey_toggle), key_label(c.hotkey_stop))
        dlg.accepted.connect(self._on_batch_confirmed)
        dlg.rejected.connect(self._on_batch_confirm_closed)
        self._batch_confirm = dlg
        self.batch_tab.set_status("idle", f"● 확인 대기 — {key_label(c.hotkey_toggle)} 키를 한 번 더 누르면 시작")
        dlg.show_centered(self)

    def _on_batch_confirm_closed(self) -> None:
        self._batch_confirm = None
        if not self._any_running():
            self.batch_tab.set_status("idle", "● 대기")

    def _on_batch_confirmed(self) -> None:
        self._batch_confirm = None
        err = self.batch.start()
        if err:
            self.batch_tab.set_status("stopped", "⚠ " + err)

    def _on_batch_started(self) -> None:
        self.batch_tab.set_running(True)
        self.batch_tab.set_status("running", "▶ 연속 제작 중…")
        self.overlay.set_state("running")
        self.batch_overlay.set_points_visible(False)  # 실행 중에는 좌표 마커 숨김

    def _on_batch_progress(self, pr: BatchProgress) -> None:
        self.batch_tab.set_progress(pr)

    def _on_batch_finished(self, result: BatchResult) -> None:
        self.batch_tab.set_running(False)
        self.batch_overlay.set_points_visible(True)
        text = f"{result.reason.value}  —  완료 {result.items_done}개 · 카오스 {result.chaos_used}개"
        if result.skipped:
            text += f" (처음부터 옵션 있음 {result.skipped}개)"
        if result.error:
            text += f"\n{result.error}"
        if result.reason is BatchStop.DONE:
            self.batch_tab.set_status("detected", "✔ " + text)
            self.overlay.set_state("detected")
            QApplication.alert(self, 0)
        else:
            self.batch_tab.set_status("idle" if result.reason is BatchStop.USER else "stopped", "■ " + text)
            self.overlay.set_state("idle")

    def open_grid_selector(self) -> None:
        if self._selector is not None or self._any_running():
            return
        self.batch_overlay.hide()
        self._selector = RegionSelector(
            "보관함 12×12 칸 전체를 드래그하세요 (정사각형으로 맞춰집니다)\n"
            "격자선이 칸 경계와 맞도록 바깥 테두리 안쪽에 맞추세요  (Esc: 취소)",
            None, self.config.batch_grid, mode="square",
        )
        self._selector.selected.connect(lambda r: (self._clear_selector(), self.batch_tab.set_grid(r)))
        self._selector.cancelled.connect(lambda: (self._clear_selector(), self._refresh_batch_overlay()))
        self._selector.show_selector()

    def open_point_selector(self, key: str) -> None:
        if self._selector is not None or self._any_running():
            return
        self.batch_overlay.hide()
        prev = self.config.batch_points.get(key)
        self._selector = RegionSelector(
            f"[{POINT_LABELS[key]}] 위치를 클릭하세요  (Esc / 우클릭: 취소)",
            None, tuple(prev) if prev else None, mode="point",
        )
        self._selector.selected.connect(lambda xy: (self._clear_selector(), self.batch_tab.set_point(key, xy)))
        self._selector.cancelled.connect(lambda: (self._clear_selector(), self._refresh_batch_overlay()))
        self._selector.show_selector()

    def _refresh_batch_overlay(self) -> None:
        """격자·좌표 표시: 연속 제작 탭을 보고 있고 '표시'가 켜져 있을 때만."""
        tab = self.batch_tab
        self.batch_overlay.set_content(self.config.batch_grid, tab.overlay_boxes(), tab.overlay_points())
        has = self.config.batch_grid is not None or bool(self.config.batch_points)
        visible = (has and self.config.batch_show_overlay and self._selector is None
                   and (self.batch.running or self.tabs.currentWidget() is tab))
        self.batch_overlay.setVisible(visible)

    # ================================================================ 종료
    def closeEvent(self, event: QCloseEvent) -> None:
        self.controller.shutdown()
        self.batch.shutdown()
        if self._batch_confirm is not None:
            self._batch_confirm.reject()
        self.batch_overlay.close()
        self.hotkeys.stop()
        self._save_timer.stop()
        self._save_now()
        if self._preview_grabber is not None:
            self._preview_grabber.close()
        self.overlay.close()
        super().closeEvent(event)
