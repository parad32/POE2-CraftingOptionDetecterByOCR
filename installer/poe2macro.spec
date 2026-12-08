# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정 (onedir). installer\build.ps1 에서 호출.
from pathlib import Path

import importlib.metadata

ROOT = Path(SPECPATH).parent
PKG = ROOT / "src" / "poe2macro"

# 설치본에 포함되는 라이브러리의 라이선스 원문 → _internal/licenses/<패키지>/
LICENSE_DISTS = ["PySide6", "PySide6_Essentials", "shiboken6", "pynput", "six", "mss", "numpy", "pyinstaller"]


def license_datas():
    out = []
    for name in LICENSE_DISTS:
        dist = importlib.metadata.distribution(name)
        for f in dist.files or []:
            if any(k in f.name.upper() for k in ("LICENSE", "COPYING", "NOTICE")):
                out.append((str(f.locate()), f"licenses/{name}"))
    return out


a = Analysis(
    [str(ROOT / "installer" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(PKG / "ui" / "theme.qss"), "poe2macro/ui"),
        *[(str(p), "poe2macro/assets") for p in (PKG / "assets").glob("*.ico")],
        *[(str(p), "poe2macro/assets") for p in (PKG / "assets").glob("*.wav")],
        # 옵션 DB (PoE2DB, CC BY-NC-SA 3.0) — 출처·라이선스 문서 함께 포함
        (str(ROOT / "data" / "mods" / "index.json"), "data/mods"),
        (str(ROOT / "data" / "mods" / "by_class"), "data/mods/by_class"),
        (str(ROOT / "data" / "README.md"), "data"),
        (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
        # 사용법 창에 쓰는 그림 (프로그램 화면·개념도, 게임 에셋 없음)
        *[(str(p), "docs/images") for p in (ROOT / "docs" / "images").glob("*.png")],
        *license_datas(),
    ],
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
    excludes=[
        "tkinter", "matplotlib", "PIL", "pytest", "cv2",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
        "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts",
        "PySide6.QtDataVisualization", "PySide6.QtSql", "PySide6.QtNetwork", "PySide6.QtOpenGL",
    ],
    noarchive=False,
)
# 위젯 앱에 필요 없는 대용량 Qt 바이너리 제거
DROP = (
    "opengl32sw.dll", "Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6Network", "Qt6OpenGL", "Qt6VirtualKeyboard",
    "Qt6Svg", "qtvirtualkeyboard", "qpdf", "qsvg",
)
a.binaries = [b for b in a.binaries if not any(d.lower() in b[0].lower() for d in DROP)]
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/").lower()]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="POE2CraftMacro",
    icon=str(PKG / "assets" / "icon.ico"),
    console=False,
    upx=False,
    version=None,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="POE2CraftMacro")
