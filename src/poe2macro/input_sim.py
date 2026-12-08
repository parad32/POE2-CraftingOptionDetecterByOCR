"""Win32 SendInput 기반 키보드/마우스 입력 시뮬레이션.

게임은 가상키보다 스캔코드 입력을 안정적으로 받으므로 Shift는 스캔코드로 보낸다.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
SCAN_LSHIFT = 0x2A

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT


def _send(*inputs: INPUT) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError(ctypes.get_last_error(), "SendInput 실패")


def _key(scan: int, up: bool) -> INPUT:
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags))


def _mouse(flags: int) -> INPUT:
    return INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dwFlags=flags))


class Win32Input:
    """MacroEngine이 사용하는 입력 백엔드."""

    CLICK_HOLD_S = 0.02  # 버튼 누름 유지 시간

    def shift_down(self) -> None:
        _send(_key(SCAN_LSHIFT, up=False))

    def shift_up(self) -> None:
        _send(_key(SCAN_LSHIFT, up=True))

    def left_click(self) -> None:
        _send(_mouse(MOUSEEVENTF_LEFTDOWN))
        time.sleep(self.CLICK_HOLD_S)
        _send(_mouse(MOUSEEVENTF_LEFTUP))

    def right_click(self) -> None:
        _send(_mouse(MOUSEEVENTF_RIGHTDOWN))
        time.sleep(self.CLICK_HOLD_S)
        _send(_mouse(MOUSEEVENTF_RIGHTUP))

    def move_to(self, x: int, y: int) -> None:
        user32.SetCursorPos(int(x), int(y))


def cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


# ------------------------------------------------------------------ 검색창 붙여넣기
SCAN_LCTRL = 0x1D
SCAN_A = 0x1E
SCAN_V = 0x2F
GA_ROOT = 2

user32.WindowFromPoint.argtypes = (wintypes.POINT,)
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetAncestor.restype = wintypes.HWND


VK_CONTROL = 0x11
VK_A = 0x41
VK_V = 0x56


def _vk(vk: int, scan: int, up: bool) -> INPUT:
    """가상키 + 스캔코드를 함께 보냄 (텍스트 입력칸 단축키는 가상키 기준으로 처리됨)."""
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=KEYEVENTF_KEYUP if up else 0))


def _ctrl_combo(vk: int, scan: int) -> None:
    _send(_vk(VK_CONTROL, SCAN_LCTRL, False))
    time.sleep(0.02)
    _send(_vk(vk, scan, False))
    time.sleep(0.02)
    _send(_vk(vk, scan, True))
    time.sleep(0.02)
    _send(_vk(VK_CONTROL, SCAN_LCTRL, True))


def paste_at(x: int, y: int, restore_cursor: bool = True) -> None:
    """(x, y)의 창을 앞으로 가져와 클릭하고, 기존 내용을 전체 선택(Ctrl+A)한 뒤 붙여넣기(Ctrl+V).
    클립보드에는 붙여넣을 내용이 미리 들어 있어야 한다."""
    old = cursor_pos()
    hwnd = user32.WindowFromPoint(wintypes.POINT(x, y))
    root = user32.GetAncestor(hwnd, GA_ROOT) if hwnd else None
    if root:
        user32.SetForegroundWindow(root)
        time.sleep(0.06)
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    Win32Input().left_click()
    time.sleep(0.08)
    _ctrl_combo(VK_A, SCAN_A)
    time.sleep(0.03)
    _ctrl_combo(VK_V, SCAN_V)
    if restore_cursor:
        time.sleep(0.03)
        user32.SetCursorPos(*old)
