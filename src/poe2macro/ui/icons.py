"""앱 아이콘 로더 (src/poe2macro/assets/*.ico)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QIcon

ASSETS = Path(__file__).resolve().parent.parent / "assets"

APP = "icon"  # 프로그램 실행 아이콘 (오브)
MACRO = "tab_macro"  # 매크로 탭 (모루)
BATCH = "tab_batch"  # 연속 제작 탭 (무한 모루)
HELP = "help"  # 사용법 (물음표 책)
LENS = "lens"  # 옵션 DB 탭, 검색창 설정 (룬 돋보기)
BOOKMARK = "bookmark"  # 즐겨찾기 탭 (책갈피)
EYE = "eye"  # 감지 영역 설정, 섹션 펼침 상태 (뜬 눈)
EYE_CLOSED = "eye_closed"  # 섹션 접힘 상태 (감은 눈)


@lru_cache(maxsize=None)
def icon(name: str) -> QIcon:
    path = ASSETS / f"{name}.ico"
    return QIcon(str(path)) if path.exists() else QIcon()
