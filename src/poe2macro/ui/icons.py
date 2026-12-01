"""앱 아이콘 로더 (src/poe2macro/assets/*.ico)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QIcon

ASSETS = Path(__file__).resolve().parent.parent / "assets"

APP = "icon"  # 프로그램 실행 아이콘 (오브)
MACRO = "tab_macro"  # 매크로 탭 (모루)
LENS = "lens"  # 옵션 DB 탭, 검색창 설정 (룬 돋보기)
EYE = "eye"  # 감지 영역 설정 (감시의 눈)


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    path = ASSETS / f"{name}.ico"
    return QIcon(str(path)) if path.exists() else QIcon()
