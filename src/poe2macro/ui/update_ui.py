"""업데이트 확인·알림·다운로드 화면 흐름."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton, QTextBrowser,
    QVBoxLayout, QWidget,
)

from poe2macro import __version__, updater
from poe2macro.config import Config
from poe2macro.updater import Release, UpdateError

log = logging.getLogger(__name__)


class UpdateDialog(QDialog):
    """새 버전 알림: [지금 업데이트] [나중에] [이 버전 건너뛰기]"""

    UPDATE, LATER, SKIP = 1, 2, 3

    def __init__(self, release: Release, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("업데이트 알림")
        self.setMinimumSize(460, 360)
        self.choice = self.LATER

        title = QLabel(f"새 버전 v{release.version} 이 있습니다")
        title.setObjectName("Title")
        current = QLabel(f"현재 버전 v{__version__}  →  v{release.version}")
        current.setObjectName("Hint")
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(release.notes or "변경 내역이 없습니다.")
        link = QLabel(f'<a href="{release.page_url}" style="color:#c8a050">GitHub 릴리즈 페이지 열기</a>')
        link.setOpenExternalLinks(True)
        link.setObjectName("Hint")

        update = QPushButton("지금 업데이트")
        update.setObjectName("Primary")
        later = QPushButton("나중에")
        skip = QPushButton("이 버전 건너뛰기")
        skip.setToolTip("이 버전은 다시 알리지 않습니다. 더 새 버전이 나오면 다시 알립니다.")
        update.clicked.connect(lambda: self._done(self.UPDATE))
        later.clicked.connect(lambda: self._done(self.LATER))
        skip.clicked.connect(lambda: self._done(self.SKIP))

        buttons = QHBoxLayout()
        buttons.addWidget(skip)
        buttons.addStretch()
        buttons.addWidget(later)
        buttons.addWidget(update)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(current)
        layout.addWidget(notes, 1)
        layout.addWidget(link)
        layout.addLayout(buttons)

    def _done(self, choice: int) -> None:
        self.choice = choice
        self.accept()


class UpdateController(QObject):
    """check(manual) → 백그라운드 조회 → 알림 → 다운로드(진행률) → 설치파일 실행 후 종료."""

    _checked = Signal(object, object, bool)  # Release | None, 오류 메시지 | None, manual
    _progress = Signal(int, int)
    _downloaded = Signal(object, object)  # 경로 | None, 오류 메시지 | None
    statusChanged = Signal(str)

    def __init__(self, config: Config, parent_widget: QWidget, is_busy, save):
        super().__init__(parent_widget)
        self.config = config
        self.parent_widget = parent_widget
        self.is_busy = is_busy  # 매크로 실행 중이면 True
        self.save = save
        self._checking = False
        self._progress_dlg: QProgressDialog | None = None
        self._cancel = threading.Event()
        self._checked.connect(self._on_checked)
        self._progress.connect(self._on_progress)
        self._downloaded.connect(self._on_downloaded)

    # ---- 확인 ----
    def check(self, manual: bool) -> None:
        if self._checking:
            return
        self._checking = True
        self.statusChanged.emit("업데이트 확인 중…")

        def work():
            try:
                self._checked.emit(updater.fetch_latest(), None, manual)
            except UpdateError as exc:
                self._checked.emit(None, str(exc), manual)

        threading.Thread(target=work, name="update-check", daemon=True).start()

    def _on_checked(self, release: Release | None, error: str | None, manual: bool) -> None:
        self._checking = False
        if error:
            log.warning("업데이트 확인 실패: %s", error)
            self.statusChanged.emit("확인 실패 (인터넷 연결 확인)")
            if manual:
                QMessageBox.warning(self.parent_widget, "업데이트 확인", error)
            return
        if release is None or not updater.is_newer(release.version):
            self.statusChanged.emit(f"최신 버전입니다 (v{__version__})")
            if manual:
                QMessageBox.information(self.parent_widget, "업데이트 확인", f"최신 버전입니다. (v{__version__})")
            return
        self.statusChanged.emit(f"새 버전 v{release.version} 있음")
        if not manual and self.config.skip_version == release.version:
            log.info("건너뛰기로 한 버전: %s", release.version)
            return
        if self.is_busy():
            if manual:
                QMessageBox.information(self.parent_widget, "업데이트",
                                        "매크로 실행 중에는 업데이트할 수 없습니다. 정지한 뒤 다시 시도하세요.")
            return
        log.info("업데이트 알림 표시: v%s → v%s", __version__, release.version)
        dlg = UpdateDialog(release, self.parent_widget)
        dlg.exec()
        log.info("업데이트 알림 선택: %s", {1: "지금 업데이트", 2: "나중에", 3: "건너뛰기"}.get(dlg.choice))
        if dlg.choice == UpdateDialog.SKIP:
            self.config.skip_version = release.version
            self.save()
        elif dlg.choice == UpdateDialog.UPDATE:
            self._start_download(release)

    # ---- 다운로드 ----
    def _start_download(self, release: Release) -> None:
        self._cancel.clear()
        dlg = QProgressDialog(f"v{release.version} 내려받는 중…", "취소", 0, 100, self.parent_widget)
        dlg.setWindowTitle("업데이트")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.canceled.connect(self._cancel.set)
        dlg.show()
        self._progress_dlg = dlg

        def work():
            try:
                path = updater.download(release, lambda d, t: self._progress.emit(d, t), self._cancel)
                self._downloaded.emit(path, None)
            except UpdateError as exc:
                self._downloaded.emit(None, str(exc))

        threading.Thread(target=work, name="update-download", daemon=True).start()

    def _on_progress(self, done: int, total: int) -> None:
        if self._progress_dlg is not None and total > 0:
            self._progress_dlg.setValue(int(done * 100 / total))
            self._progress_dlg.setLabelText(f"내려받는 중… {done / 1e6:.1f} / {total / 1e6:.1f} MB")

    def _on_downloaded(self, path, error: str | None) -> None:
        if self._progress_dlg is not None:
            self._progress_dlg.close()
            self._progress_dlg = None
        if error:
            if not self._cancel.is_set():
                QMessageBox.warning(self.parent_widget, "업데이트 실패", error)
            self.statusChanged.emit("업데이트 취소/실패")
            return
        QMessageBox.information(self.parent_widget, "업데이트",
                                "설치를 시작합니다. 프로그램이 잠시 닫혔다가 새 버전으로 다시 실행됩니다.")
        try:
            updater.launch_installer(path)
        except OSError as exc:
            QMessageBox.warning(self.parent_widget, "업데이트 실패", f"설치파일을 실행하지 못했습니다: {exc}")
            return
        QApplication.quit()
