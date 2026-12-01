# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 빌드 설정 (onedir). installer\build.ps1 에서 호출.
from pathlib import Path

ROOT = Path(SPECPATH).parent
PKG = ROOT / "src" / "poe2macro"

a = Analysis(
    [str(ROOT / "installer" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(PKG / "ui" / "theme.qss"), "poe2macro/ui"),
        (str(PKG / "assets" / "icon.ico"), "poe2macro/assets"),
        (str(PKG / "assets" / "detect.wav"), "poe2macro/assets"),
        # 옵션 DB (PoE2DB, CC BY-NC-SA 3.0) — 출처·라이선스 문서 함께 포함
        (str(ROOT / "data" / "mods" / "index.json"), "data/mods"),
        (str(ROOT / "data" / "mods" / "by_class"), "data/mods/by_class"),
        (str(ROOT / "data" / "README.md"), "data"),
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
