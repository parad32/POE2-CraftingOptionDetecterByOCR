"""README용 스크린샷 생성 → docs/images/*.png

프로그램 창만 그려서 저장합니다 (바탕화면·게임 화면은 캡처하지 않음).
임시 설정 폴더를 쓰므로 실제 사용자 설정에 영향이 없습니다.

    .venv\\Scripts\\python.exe tools\\make_screenshots.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="poe2shots_")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "docs" / "images"

from PySide6.QtCore import QPointF, QRect, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from poe2macro.config import Calibration, Config, Region, RegexFavorite  # noqa: E402
from poe2macro.main import PKG_DIR  # noqa: E402


def save(widget, name: str) -> None:
    QTest.qWait(150)
    widget.grab().save(str(OUT / name))
    print("saved", name)


def frame_diagram() -> None:
    """'액자' 감지 영역 개념도 (게임 에셋이 아닌 직접 그린 그림)."""
    w, h = 860, 360
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor("#0e0c0b"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    font = QFont("Malgun Gothic", 11)
    p.setFont(font)

    def slot(x: int, lit: bool, title: str, note: str) -> None:
        sw, sh = 150, 250
        y = 60
        p.fillRect(x, y, sw, sh, QColor("#0a0a1e"))
        p.setPen(QPen(QColor("#4a3a28"), 4))
        p.drawRect(QRectF(x + 2, y + 2, sw - 4, sh - 4))
        if lit:
            p.setPen(QPen(QColor("#f09628"), 4))
            p.drawRect(QRectF(x + 7, y + 7, sw - 14, sh - 14))
        p.fillRect(x + 50, y + 90, 50, 70, QColor("#a83c96") if lit else QColor("#5f5f5f"))
        # 안쪽(노란 점선) / 바깥(빨간 실선)
        p.setPen(QPen(QColor("#ffc850"), 2, Qt.DashLine))
        p.drawRect(QRect(x + 14, y + 14, sw - 28, sh - 28))
        p.setPen(QPen(QColor("#e62828"), 3))
        p.drawRect(QRect(x - 4, y - 4, sw + 8, sh + 8))
        p.setPen(QColor("#e0cc86"))
        p.drawText(QRect(x - 30, 20, sw + 60, 24), Qt.AlignCenter, title)
        p.setPen(QColor("#8b8257"))
        p.drawText(QRect(x - 40, y + sh + 12, sw + 80, 24), Qt.AlignCenter, note)

    slot(60, False, "미점등 (옵션 없음)", "띠 안 발광 픽셀 0%")
    slot(290, True, "점등 (옵션 일치)", "띠 안 발광 픽셀 6~12%")

    lx = 500
    p.setPen(QPen(QColor("#ffc850"), 2, Qt.DashLine))
    p.drawLine(QPointF(lx, 90), QPointF(lx + 40, 90))
    p.setPen(QPen(QColor("#e62828"), 3))
    p.drawLine(QPointF(lx, 140), QPointF(lx + 40, 140))
    p.setPen(QColor("#cbbf9f"))
    p.drawText(lx + 50, 96, "① 안쪽 사각형 (측정 제외)")
    p.drawText(lx + 50, 146, "② 바깥 사각형")
    p.setPen(QColor("#8b8257"))
    for i, line in enumerate(["두 사각형 사이의 '액자' 띠만 측정합니다.",
                              "아이템 그림·클릭 이펙트·마우스 커서는",
                              "판정에 영향을 주지 않습니다."]):
        p.drawText(lx, 200 + i * 24, line)
    p.end()
    img.save(str(OUT / "frame_region.png"))
    print("saved frame_region.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyleSheet((PKG_DIR / "ui" / "theme.qss").read_text(encoding="utf-8"))
    from poe2macro.ui import main_window as mw
    from poe2macro.ui.disclaimer import DisclaimerDialog
    from poe2macro.ui.main_window import MainWindow
    mw.UPDATE_CHECK_DELAY_MS = 10 ** 9  # 스크린샷 중 실제 업데이트 확인(네트워크) 방지
    from poe2macro.ui.update_ui import UpdateDialog
    from poe2macro.updater import Release

    cfg = Config(
        region=Region(1200, 520, 120, 227), inner=Region(1212, 532, 96, 203),
        search_box=Region(560, 1180, 300, 30),
        calibration=Calibration(unlit_ratio=0.0, lit_ratio=0.083),
        favorites=[
            RegexFavorite("목걸이 · 정신력 +# · T2 이상", "여백작의|여후작의"),
            RegexFavorite("갑옷 · 생명력 최대치 +# · T1 이상", "생명력 T1 예시"),
            RegexFavorite("반지 · 화염 저항 +#% · T1 이상", "화염 저항 T1 예시"),
        ],
        composed_regex="여백작의|여후작의",
        db_slug="Amulets", disclaimer_accepted=True,
    )
    w = MainWindow(cfg)
    w._preview_timer.stop()  # 화면을 읽지 않도록 미리보기 중지
    w.metric_label.setText("발광 0.0000  밝기 0.15  →  미점등")
    w.detect_box.set_summary("0.0000 / 임계 0.0415 → 미점등")
    w.show()
    w.resize(500, w.minimumSizeHint().height())
    save(w, "tab_macro.png")

    # 옵션 DB: 정신력 T2 이상 + 마나 T3 이상 선택, 정신력 펼침
    w.tabs.setCurrentIndex(1)
    QTest.qWait(300)
    db = w.db_tab
    for template, tier in (("정신력 +#", 2), ("마나 최대치 +#", 3)):
        fam = next(f for f in db._mods.prefix if f.template == template)
        db._on_tier_clicked(fam.key, tier)
    for i in range(db.prefix_tree.topLevelItemCount()):
        item = db.prefix_tree.topLevelItem(i)
        item.setExpanded(item.text(0) == "정신력 +#")
    db.status.setText("")
    w.resize(1000, 860)
    save(w, "tab_db.png")

    # 즐겨찾기 (실제 데이터에서 만든 정규식으로 교체)
    favs = []
    for slug, template, tier in (("Body_Armours_str", "생명력 최대치 +#", 1), ("Rings", "화염 저항 +#%", 1)):
        from poe2macro.mod_data import load_class
        from poe2macro.regex_builder import build
        mods = load_class(slug)
        fam = next(f for f in mods.families if f.template == template)
        from poe2macro.ui.mod_picker_tab import display_name
        favs.append(RegexFavorite(f"{display_name(mods.item_class)} · {template} · T{tier} 이상",
                                  build(fam, tier, mods).pattern))
    cfg.favorites[1:] = favs
    w.regex_tab._reload()
    w.tabs.setCurrentIndex(2)
    QTest.qWait(300)
    w.resize(560, 560)
    save(w, "tab_favorites.png")

    w.tabs.setCurrentIndex(3)
    QTest.qWait(300)
    w.update_status.setText("최신 버전입니다")
    w.resize(560, w.minimumSizeHint().height())
    save(w, "tab_settings.png")

    dlg = UpdateDialog(Release("1.2.0", "v1.2.0", "**새 기능**\n- 예시 변경 내역 1\n- 예시 변경 내역 2\n\n**수정**\n- 예시 버그 수정",
                               "https://github.com", "POE2CraftMacro-Setup-1.2.0.exe", "", 0, None))
    dlg.resize(480, 380)
    dlg.show()
    save(dlg, "update_dialog.png")
    dlg.close()

    disc = DisclaimerDialog()
    disc.show()
    save(disc, "disclaimer.png")
    disc.close()

    frame_diagram()
    w.close()
    app.quit()


if __name__ == "__main__":
    main()
