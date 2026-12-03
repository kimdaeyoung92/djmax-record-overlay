"""Windows 전용 기능 모음 (게임 창 찾기, 화면 캡처, 클릭 통과 창, 전역 단축키).
Windows가 아니면 아무것도 안 하는 대체 함수로 동작 (개발/테스트용)."""
from __future__ import annotations

import os
import sys
import threading

from PIL import Image

import config

IS_WIN = sys.platform == "win32"

# ---------------------------------------------------------------- 단축키 이름 <-> 키 코드
_SPECIAL_VK = {"Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23,
               "PageUp": 0x21, "PageDown": 0x22, "Pause": 0x13, "ScrollLock": 0x91}
_KEYSYM_NAME = {"Insert": "Insert", "Delete": "Delete", "Home": "Home", "End": "End",
                "Prior": "PageUp", "Next": "PageDown", "Pause": "Pause",
                "Scroll_Lock": "ScrollLock"}
_MODIFIER_KEYSYMS = {"Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R",
                     "Meta_L", "Meta_R", "Super_L", "Super_R", "Win_L", "Win_R"}
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000


def parse_hotkey(name: str):
    """'Ctrl+F8' -> (modifiers, vk). 잘못된 이름이면 None"""
    parts = [p.strip() for p in name.split("+") if p.strip()]
    if not parts:
        return None
    mod = 0
    for p in parts[:-1]:
        p = p.lower()
        if p == "ctrl":
            mod |= MOD_CONTROL
        elif p == "alt":
            mod |= MOD_ALT
        elif p == "shift":
            mod |= MOD_SHIFT
        else:
            return None
    key = parts[-1]
    if key.upper().startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return mod, 0x6F + int(key[1:])
    if key in _SPECIAL_VK:
        return mod, _SPECIAL_VK[key]
    if key.startswith("Num") and key[3:].isdigit() and len(key) == 4:
        return mod, 0x60 + int(key[3])
    if len(key) == 1 and key.isalnum():
        return mod, ord(key.upper())
    return None


def event_to_hotkey(event):
    """tkinter 키 이벤트 -> ('Ctrl+F8', None) 또는 (None, 오류 메시지) 또는 (None, None: 수식키만 누름)"""
    ks = event.keysym
    if ks in _MODIFIER_KEYSYMS:
        return None, None
    if ks.startswith("F") and ks[1:].isdigit():
        key = ks
    elif ks in _KEYSYM_NAME:
        key = _KEYSYM_NAME[ks]
    elif ks.startswith("KP_") and ks[3:].isdigit():
        key = "Num" + ks[3:]
    elif len(ks) == 1 and ks.isalnum():
        key = ks.upper()
    else:
        return None, f"'{ks}' 키는 사용할 수 없어요. F1~F12 같은 키를 써주세요."
    mods = []
    if event.state & 0x4:
        mods.append("Ctrl")
    if event.state & 0x20000 or (not IS_WIN and event.state & 0x8):
        mods.append("Alt")
    if event.state & 0x1:
        mods.append("Shift")
    if len(key) == 1 and not mods:
        return None, "글자/숫자 키는 게임 조작과 겹칠 수 있어서 Ctrl·Alt와 같이 눌러주세요."
    return "+".join(mods + [key]), None


# ---------------------------------------------------------------- Windows 구현
if IS_WIN:
    import ctypes
    import ctypes.wintypes as wt

    import mss

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetParent.restype = wt.HWND
    user32.GetParent.argtypes = [wt.HWND]
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
    user32.PostThreadMessageW.argtypes = [wt.DWORD, ctypes.c_uint, wt.WPARAM, wt.LPARAM]

    GWL_EXSTYLE = -20
    WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x00080000, 0x00000020
    WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x00000080, 0x08000000, 0x00000008
    HWND_TOPMOST = wt.HWND(-1)
    SWP_NOACTIVATE, SWP_SHOWWINDOW, SWP_NOSIZE, SW_HIDE = 0x0010, 0x0040, 0x0001, 0
    WM_HOTKEY, WM_APP_APPLY, WM_APP_SUSPEND = 0x0312, 0x8001, 0x8002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TITLE_BLOCKLIST = (".py", "overlay", "오버레이", "cmd", "powershell", "terminal", "explorer",
                       "chrome", "edge", "firefox", "claude", "discord")

    def set_dpi_aware():
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass

    _SELF_EXE = os.path.basename(sys.executable).lower() if getattr(sys, "frozen", False) else ""

    def _exe_name(hwnd) -> str:
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return "<self>"
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(520)
            size = wt.DWORD(520)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                name = os.path.basename(buf.value).lower()
                # 이 프로그램의 다른 창(기록 등록 창, 두 번 켠 설정 창)도 exe 이름에 djmax가 들어가서
                # 게임으로 잘못 잡히던 문제 → 같은 exe 이름이거나 overlay가 들어가면 자기 자신으로 취급
                if name == _SELF_EXE or "overlay" in name:
                    return "<self>"
                return name
            return ""
        finally:
            kernel32.CloseHandle(h)

    def find_game_window():
        """게임 창 내용 영역 (x, y, w, h, 제목) 또는 None.
        실행 파일 이름에 'djmax'가 있는 창 우선, 없으면 창 제목으로 (이 프로그램/콘솔/브라우저 제외)."""
        key = config.GAME_WINDOW_KEYWORD.lower()
        by_exe, by_title = [], []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def enum(hwnd, _):
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value
            exe = _exe_name(hwnd)
            if exe == "<self>":
                return True
            if key in exe:
                by_exe.append((hwnd, title))
            elif key in title.lower() and not any(b in title.lower() or b in exe
                                                  for b in TITLE_BLOCKLIST):
                by_title.append((hwnd, title))
            return True

        user32.EnumWindows(enum, 0)
        def biggest(cands):
            best = None
            for hwnd, title in cands:
                rc = wt.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rc))
                pt = wt.POINT(0, 0)
                user32.ClientToScreen(hwnd, ctypes.byref(pt))
                w, h = rc.right - rc.left, rc.bottom - rc.top
                if w > 640 and h > 360 and (best is None or w * h > best[2] * best[3]):
                    best = (pt.x, pt.y, w, h, title)
            return best

        # exe 이름으로 찾고, 쓸 만한 창이 없으면 창 제목으로 (exe 이름을 못 읽는 PC 대비)
        return biggest(by_exe) or biggest(by_title)

    def screen_size():
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    def capture(rect) -> Image.Image:
        x, y, w, h = rect
        with mss.mss() as sct:
            shot = sct.grab({"left": x, "top": y, "width": w, "height": h})
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def toplevel_hwnd(widget):
        widget.update_idletasks()
        return user32.GetParent(widget.winfo_id()) or widget.winfo_id()

    def make_clickthrough(hwnd):
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                              | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST)

    def make_noactivate(hwnd):
        """클릭해도 활성화되지 않는 창 (조정 모드 배경: 위에 뜬 박스를 가리지 않게)"""
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)

    def cursor_pos():
        """마우스의 실제 화면 좌표 (드래그 중 창이 움직여도 정확함)"""
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def set_clickthrough(hwnd, on: bool):
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style = (style | WS_EX_TRANSPARENT) if on else (style & ~WS_EX_TRANSPARENT)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)

    def move_window(hwnd, x, y):
        user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, 0, 0, SWP_NOACTIVATE | SWP_NOSIZE)

    def show_noactivate(hwnd, x, y, w, h):
        user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def hide_window(hwnd):
        user32.ShowWindow(hwnd, SW_HIDE)

    class HotkeyManager:
        """전역 단축키. on_event(action) / on_error(이름)는 다른 스레드에서 불림.
        enabled=False 이면 등록을 풀어서 다른 프로그램에서 그 키가 원래대로 동작함."""

        def __init__(self, on_event, on_error):
            self.on_event, self.on_error = on_event, on_error
            self.keys: dict[str, str] = {}
            self.enabled = True
            self.suspended = False
            self._reported = set()
            self.tid = None
            self._ready = threading.Event()
            threading.Thread(target=self._run, daemon=True).start()
            self._ready.wait(3)

        def set_keys(self, mapping: dict):
            self.keys = dict(mapping)
            self._reported.clear()
            self._post(WM_APP_APPLY)

        def set_enabled(self, on: bool):
            if on != self.enabled:
                self.enabled = on
                self._post(WM_APP_APPLY)

        def suspend(self):
            self.suspended = True
            self._post(WM_APP_APPLY)

        def resume(self):
            self.suspended = False
            self._post(WM_APP_APPLY)

        def _post(self, msg):
            if self.tid:
                user32.PostThreadMessageW(self.tid, msg, 0, 0)

        def _unregister(self):
            for i in range(1, 10):
                user32.UnregisterHotKey(None, i)
            self._ids = {}

        def _apply(self):
            self._unregister()
            if not self.enabled or self.suspended:
                return
            for i, (action, name) in enumerate(self.keys.items(), 1):
                parsed = parse_hotkey(name)
                if parsed and user32.RegisterHotKey(None, i, parsed[0] | MOD_NOREPEAT, parsed[1]):
                    self._ids[i] = action
                elif name not in self._reported:
                    self._reported.add(name)
                    self.on_error(name)

        def _run(self):
            self.tid = kernel32.GetCurrentThreadId()
            msg = wt.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)   # 메시지 큐 생성
            self._ids = {}
            self._ready.set()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY and msg.wParam in self._ids:
                    self.on_event(self._ids[msg.wParam])
                elif msg.message in (WM_APP_APPLY, WM_APP_SUSPEND):
                    self._apply()

    class _SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wt.HWND), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_wchar_p),
                    ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wt.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]

    def send_to_trash(paths) -> bool:
        """파일을 휴지통으로 (나중에 되살릴 수 있음)"""
        FO_DELETE, FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_SILENT, FOF_NOERRORUI = 3, 0x40, 0x10, 0x4, 0x400
        op = _SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = "\0".join(os.path.abspath(p) for p in paths) + "\0\0"
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0

    def foreground_exe() -> str:
        """지금 맨 앞(포커스)에 있는 창의 실행 파일 이름"""
        hwnd = user32.GetForegroundWindow()
        return _exe_name(hwnd) if hwnd else ""

# ---------------------------------------------------------------- 대체 구현 (Windows 아님)
else:
    def set_dpi_aware():
        pass

    def find_game_window():
        return None

    def screen_size():
        return 1920, 1080

    def capture(rect):
        raise RuntimeError("화면 캡처는 Windows에서만 됩니다")

    def toplevel_hwnd(widget):
        return None

    def make_clickthrough(hwnd):
        pass

    def show_noactivate(hwnd, x, y, w, h):
        pass

    def cursor_pos():
        return None

    def set_clickthrough(hwnd, on):
        pass

    def make_noactivate(hwnd):
        pass

    def move_window(hwnd, x, y):
        pass

    def hide_window(hwnd):
        pass

    def foreground_exe():
        return None

    def send_to_trash(paths) -> bool:
        """(테스트용) 프로그램 폴더의 trash 로 옮김"""
        import shutil
        from paths import APP_DIR
        d = APP_DIR / "trash"
        d.mkdir(exist_ok=True)
        for p in paths:
            shutil.move(p, d / os.path.basename(p))
        return True

    class HotkeyManager:
        def __init__(self, on_event, on_error):
            self.keys = {}
            self.enabled = True

        def set_enabled(self, on):
            self.enabled = on

        def set_keys(self, mapping):
            self.keys = dict(mapping)

        def suspend(self):
            pass

        def resume(self):
            pass


def fit_16_9(x, y, w, h):
    """16:9가 아닌 영역이면 가운데 16:9 부분만 사용 (레터박스 대비)."""
    if abs(w / h - 16 / 9) < 0.01:
        return x, y, w, h
    if w / h > 16 / 9:
        nw = round(h * 16 / 9)
        return x + (w - nw) // 2, y, nw, h
    nh = round(w * 9 / 16)
    return x, y + (h - nh) // 2, w, nh


def game_rect():
    """캡처할 영역 (16:9로 맞춤)과 설명 문자열"""
    g = find_game_window()
    if g:
        x, y, w, h, title = g
        return fit_16_9(x, y, w, h), f"{title} ({w}x{h})"
    w, h = screen_size()
    return fit_16_9(0, 0, w, h), None
