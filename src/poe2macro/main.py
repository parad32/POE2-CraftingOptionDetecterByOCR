"""진입점."""
from __future__ import annotations

import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

# 화면 캡처(mss)·SendInput과 좌표계를 맞추기 위해 Qt의 DPI 배율을 끄고 물리 픽셀 좌표를 사용
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from poe2macro import APP_NAME, __version__  # noqa: E402
from poe2macro.config import Config, app_dir  # noqa: E402

PKG_DIR = Path(__file__).resolve().parent
MUTEX_NAME = "Global\\POE2CraftMacro_SingleInstance"


def setup_logging() -> None:
    handler = RotatingFileHandler(app_dir() / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[handler],
    )


def acquire_single_instance():
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def main() -> int:
    setup_logging()
    log = logging.getLogger("poe2macro")
    log.info("%s v%s 시작", APP_NAME, __version__)
    sys.excepthook = lambda *exc: log.critical("처리되지 않은 예외", exc_info=exc)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon_path = PKG_DIR / "assets" / "icon.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    from poe2macro.ui.poe_style import apply_style
    apply_style(app)
    qss = PKG_DIR / "ui" / "theme.qss"
    if qss.exists():
        app.setStyleSheet(qss.read_text(encoding="utf-8"))

    mutex = acquire_single_instance()
    if mutex is None:
        QMessageBox.information(None, APP_NAME, "프로그램이 이미 실행 중입니다.")
        return 0

    config = Config.load()
    if not config.disclaimer_accepted:
        from poe2macro.ui.disclaimer import DisclaimerDialog

        if DisclaimerDialog().exec() != QDialog.Accepted:
            return 0
        config.disclaimer_accepted = True
        config.save()

    from poe2macro.ui.main_window import MainWindow

    window = MainWindow(config)
    window.show()
    code = app.exec()
    log.info("종료 (code=%s)", code)
    return code


if __name__ == "__main__":
    sys.exit(main())
