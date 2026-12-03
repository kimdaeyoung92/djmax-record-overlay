"""DJMAX 기록 오버레이 — 메인 프로그램 (설정 창 + 게임 위 오버레이)

실행: python app.py  (또는 빌드한 exe)
"""
from __future__ import annotations

import sys

# 등록 창 / 빌드 확인용으로 실행된 경우 (설정 창은 안 띄움)
if __name__ == "__main__" and len(sys.argv) >= 3 and sys.argv[1] in ("--register", "--selftest"):
    import register_window
    if sys.argv[1] == "--register":
        register_window.main(sys.argv[2])
    else:
        register_window.selftest(sys.argv[2])
    sys.exit(0)

import os
import queue
import webbrowser
import threading
import time
import tkinter as tk
from tkinter import filedialog

import winapi

winapi.set_dpi_aware()   # tkinter 창 만들기 전에 호출해야 함

import archive          # noqa: E402
import config           # noqa: E402
import layout as L      # noqa: E402
import render           # noqa: E402
import settings         # noqa: E402
import updater          # noqa: E402
from core import analyze   # noqa: E402
from obs import ObsServer           # noqa: E402
from overlay import Layer           # noqa: E402
from paths import EXAMPLE_FILE, ICON_FILE, LICENSE_DIR, USER_ICON_FILE  # noqa: E402
from version import __version__  # noqa: E402
from recognize import setup_tesseract  # noqa: E402
from register_ui import RegisterPanel  # noqa: E402

OVERLAY = bool(getattr(config, "OVERLAY_ENABLED", True))
APP_NAME = "DJMAX 기록 오버레이" if OVERLAY else "DJMAX 기록 등록 도우미"

# ---------------------------------------------------------------- 디자인
BG = "#0f0f15"
CARD = "#191922"
CARD_HI = "#22222d"
LINE = "#2a2a36"
TEXT = "#ececf2"
SUB = "#8c8c9c"
ACCENT = "#e0428c"       # SC 핑크
ACCENT_HI = "#f05aa0"
OK = "#3ddc84"
WARN = "#ffc94a"
ERR = "#ff5a5a"
F = "Malgun Gothic"


def font(size, bold=False):
    return (F, size, "bold") if bold else (F, size)


class FlatButton(tk.Label):
    def __init__(self, master, text, command, primary=False, width=None, **kw):
        self.bg = ACCENT if primary else CARD_HI
        self.bg_hi = ACCENT_HI if primary else "#2d2d3a"
        super().__init__(master, text=text, bg=self.bg, fg="#ffffff" if primary else TEXT,
                         font=font(9, True), padx=12, pady=5, cursor="hand2",
                         width=width, **kw)
        self.command = command
        self.bind("<Button-1>", lambda e: self.command())
        self.bind("<Enter>", lambda e: self.config(bg=self.bg_hi))
        self.bind("<Leave>", lambda e: self.config(bg=self.bg))

    def set_primary(self, on: bool):
        self.bg = ACCENT if on else CARD_HI
        self.bg_hi = ACCENT_HI if on else "#2d2d3a"
        self.config(bg=self.bg, fg="#ffffff" if on else TEXT)


class Switch(tk.Canvas):
    def __init__(self, master, value: bool, command):
        super().__init__(master, width=46, height=24, bg=CARD, highlightthickness=0, cursor="hand2")
        self.value, self.command = value, command
        self.bind("<Button-1>", self._toggle)
        self._draw()

    def _draw(self):
        self.delete("all")
        col = ACCENT if self.value else "#3a3a48"
        self.create_oval(2, 2, 22, 22, fill=col, outline=col)
        self.create_oval(24, 2, 44, 22, fill=col, outline=col)
        self.create_rectangle(12, 2, 34, 22, fill=col, outline=col)
        x = 26 if self.value else 4
        self.create_oval(x, 4, x + 16, 20, fill="#ffffff", outline="#ffffff")

    def _toggle(self, _=None):
        self.value = not self.value
        self._draw()
        self.command(self.value)


def card(parent, title, grow=False):
    """grow=True 면 남는 세로 공간을 끝까지 채움 (오른쪽 등록 도우미 칸)"""
    outer = tk.Frame(parent, bg=CARD, width=400)
    outer.pack(fill="both" if grow else "x", expand=grow, padx=16, pady=(0, 12))
    tk.Label(outer, text=title, bg=CARD, fg=SUB, font=font(9, True)).pack(anchor="w", padx=16, pady=(12, 4))
    body = tk.Frame(outer, bg=CARD)
    body.pack(fill="both" if grow else "x", expand=grow, padx=16, pady=(0, 12))
    return body


def row(body):
    r = tk.Frame(body, bg=CARD)
    r.pack(fill="x", pady=4)
    return r


# ---------------------------------------------------------------- 앱
class App:
    def __init__(self):
        settings.load()
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        try:
            if ICON_FILE.exists():
                self.root.iconbitmap(default=str(ICON_FILE))
        except Exception:
            pass

        self.events: queue.Queue = queue.Queue()
        self.data = None
        self.busy = False
        self.loading = False
        self.hide_job = None
        self.results = None
        self.rect = None
        self.capturing = None          # 단축키 바꾸는 중인 설정 키
        self.editing = False           # 박스·패널 위치·크기 조정 중
        self.edit_rect = None
        self.drag = None
        self.backdrop = None
        self.card_prm = None
        self.bd_align = {}
        self.logs: list[str] = []
        self.obs = ObsServer()             # OBS 브라우저 소스
        self.draw_rect = None              # 박스·패널을 그릴 때 기준이 된 게임 화면 (x, y, w, h)

        self._build_ui()
        self.cards = Layer(self.root, "cards")     # 카드 밑 박스
        self.panel = Layer(self.root, "panel")     # 오른쪽 패널
        for layer in (self.cards, self.panel):
            layer.set_icon(settings.icon_path())
            layer.on_change = self._obs_sync
            # 방송에만 보이기를 켜도 위치 조정 중에는 내 화면에 보여야 함
            layer.local = lambda: self.editing or not (settings.get("obs_enabled") and settings.get("obs_only"))
        if OVERLAY and settings.get("obs_enabled"):
            self._obs_start()

        self.hotkeys = winapi.HotkeyManager(
            on_event=lambda a: self.events.put(("hotkey", a)),
            on_error=lambda n: self.events.put(("log", f"단축키 {n} 등록 실패 (다른 프로그램이 사용 중일 수 있음)")))
        self._apply_hotkeys()
        self.game_present = False
        if OVERLAY:
            self.root.after(300, self._watch_focus)

        threading.Thread(target=self._init_tesseract, daemon=True).start()
        threading.Thread(target=self._check_update, daemon=True).start()
        self.manual_pending = False
        self.root.after(50, self._poll)
        self.refresh_data(force=False)            # 시작: 캐시가 오래됐을 때만 새로 받음
        self.root.after(config.AUTO_CHECK_MINUTES * 60 * 1000, self._auto_check)
        if OVERLAY:
            self.root.after(500, self._watch_game)
        self.log("준비 중…")

    # ============================================================ UI
    def _build_ui(self):
        root = self.root
        tk.Frame(root, bg=ACCENT, height=4).pack(fill="x")
        # 새 버전 알림 띠 (새 버전이 있을 때만 보임)
        self.update_bar = tk.Frame(root, bg="#2a1a24", highlightbackground=ACCENT, highlightthickness=1)
        self.update_label = tk.Label(self.update_bar, text="", bg="#2a1a24", fg=TEXT, font=font(10, True))
        self.update_label.pack(side="left", padx=(16, 8), pady=8)
        self.update_btn = FlatButton(self.update_bar, "다운로드", lambda: None, primary=True)
        self.update_btn.pack(side="right", padx=(0, 12), pady=6)
        head = tk.Frame(root, bg=BG)
        self.head_frame = head
        head.pack(fill="x", padx=20, pady=(16, 14))
        tk.Label(head, text=APP_NAME, bg=BG, fg=TEXT, font=font(17, True)).pack(anchor="w")
        tk.Label(head, text="레더 · 버서스 곡의 HARD / MAX 판정 1위 기록 (hard-archive.com)" if OVERLAY else
                 "레더 · 버서스 결과 스크린샷에서 1등 갱신 기록을 찾아 hard-archive.com 등록 화면을 채워줘요",
                 bg=BG, fg=SUB, font=font(9)).pack(anchor="w", pady=(2, 0))

        # -- 상태
        cols = tk.Frame(root, bg=BG)
        cols.pack(fill="both")
        left = tk.Frame(cols, bg=BG, width=430)
        right = tk.Frame(cols, bg=BG, width=430)
        hidden = tk.Frame(root, bg=BG)          # 오버레이를 꺼두면 관련 칸은 여기(화면에 안 붙임)에 만들어 둠
        if OVERLAY:
            left.pack(side="left", fill="y", anchor="n")
            right.pack(side="left", fill="y", anchor="n")
            ov_left = ov_right = None
        else:
            left.pack(fill="x")
            right.pack(fill="both", expand=True)
            ov_left = ov_right = hidden

        b = card(left, "상태")
        self.st_data = self._status_row(b, "랭킹 데이터")
        self.btn_refresh = FlatButton(self.st_data["row"], "랭킹 새로고침",
                                      self._on_refresh_click, primary=True)
        self.btn_refresh.pack(side="right")
        self.st_ocr = self._status_row(b, "글자 인식 (Tesseract)")
        FlatButton(self.st_ocr["row"], "경로 지정", self._pick_tesseract).pack(side="right")
        self.st_game = self._status_row(b if OVERLAY else tk.Frame(hidden, bg=CARD), "게임 창")

        # -- 표시
        b = card(ov_left or left, "표시")
        r = row(b)
        tk.Label(r, text="카드 밑 기록 표시 시간", bg=CARD, fg=TEXT, font=font(10)).pack(side="left")
        step = tk.Frame(r, bg=CARD)
        step.pack(side="right")
        FlatButton(step, "−", lambda: self._step_seconds(-1)).pack(side="left")
        self.sec_label = tk.Label(step, text="", bg=CARD, fg=TEXT, font=font(11, True), width=6)
        self.sec_label.pack(side="left")
        FlatButton(step, "+", lambda: self._step_seconds(1)).pack(side="left")
        self._step_seconds(0)

        r = row(b)
        tk.Label(r, text="기록이 사라지면 패널 자동 표시", bg=CARD, fg=TEXT,
                 font=font(10)).pack(side="left")
        Switch(r, settings.get("auto_panel"), lambda v: settings.set("auto_panel", v)).pack(side="right")

        r = row(b)
        tk.Label(r, text="기록 박스 위치", bg=CARD, fg=TEXT, font=font(10)).pack(side="left")
        self.ui_align = {}
        for val, label in (("free", "자유"), ("right", "오른쪽"), ("center", "가운데"), ("left", "왼쪽")):
            btn = FlatButton(r, label, lambda v=val: self._set_align(v))
            btn.pack(side="right", padx=(6, 0))
            self.ui_align[val] = btn
        self._sync_align_buttons()

        r = row(b)
        tk.Label(r, text="박스 · 패널 위치와 크기", bg=CARD, fg=TEXT, font=font(10)).pack(side="left")
        FlatButton(r, "초기화", self._reset_layout).pack(side="right")
        self.btn_edit = FlatButton(r, "조정하기", self._toggle_edit, width=8)
        self.btn_edit.pack(side="right", padx=(0, 6))

        # -- 단축키
        b = card(ov_left or left, "단축키  ·  버튼을 누른 뒤 원하는 키를 누르세요 (Esc 취소)")
        self.hk_buttons = {}
        for key, label in (("hotkey_show", "곡 스캔"),
                           ("hotkey_panel", "기록 닫기 · 오른쪽 패널 켜기/끄기")):
            r = row(b)
            tk.Label(r, text=label, bg=CARD, fg=TEXT, font=font(10)).pack(side="left")
            btn = FlatButton(r, settings.get(key), lambda k=key: self._start_capture(k), width=12)
            btn.pack(side="right")
            self.hk_buttons[key] = btn
        self.hk_msg = tk.Label(b, text="", bg=CARD, fg=WARN, font=font(9), anchor="w", justify="left",
                               wraplength=360)
        self.hk_msg.pack(fill="x")
        self.hk_help = tk.Label(b, text="", bg=CARD_HI, fg="#c8c8d4", font=font(9), anchor="w",
                                justify="left", padx=10, pady=8)
        self.hk_help.pack(fill="x", pady=(4, 0))
        self._update_hk_help()

        # -- 내 아이디
        b = card(ov_left or left, "내 기록 표시  ·  내 아이디 기록엔 이름 뒤에 아이콘")
        r = row(b)
        self.icon_preview = tk.Label(r, bg=CARD)
        self.icon_preview.pack(side="left", padx=(0, 8))
        tk.Label(r, text="내 아이디", bg=CARD, fg=TEXT, font=font(10)).pack(side="left")
        FlatButton(r, "기본", self._reset_icon).pack(side="right")
        FlatButton(r, "아이콘 변경", self._pick_icon).pack(side="right", padx=(6, 6))
        self.id_var = tk.StringVar(value=settings.get("my_id"))
        ent = tk.Entry(r, textvariable=self.id_var, bg=CARD_HI, fg=TEXT, insertbackground=TEXT,
                       relief="flat", font=font(10, True), width=14, highlightthickness=1,
                       highlightbackground=LINE, highlightcolor=ACCENT)
        ent.pack(side="right", ipady=4, padx=(10, 0))
        ent.bind("<KeyRelease>", lambda e: self._on_id_change())
        self._update_icon_preview()

        # -- OBS 방송
        b = card(ov_right or right, "OBS 방송  ·  기록 박스를 방송 화면에도 보이게")
        r = row(b)
        tk.Label(r, text="OBS 브라우저 소스", bg=CARD, fg=TEXT, font=font(10)).pack(side="left")
        Switch(r, settings.get("obs_enabled"), self._set_obs_enabled).pack(side="right")
        r = row(b)
        FlatButton(r, "주소 복사", self._copy_obs_url).pack(side="right")
        self.obs_url_label = tk.Label(r, text="", bg=CARD, fg=SUB, font=font(10, True), anchor="w")
        self.obs_url_label.pack(side="left")
        r = row(b)
        tk.Label(r, text="내 화면에는 안 띄우기 (방송에만 보이기)", bg=CARD, fg=TEXT,
                 font=font(10)).pack(side="left")
        Switch(r, settings.get("obs_only"), self._set_obs_only).pack(side="right")
        tk.Label(b, text="OBS 소스 + → 브라우저 → 주소 붙여넣기, 너비 1920 · 높이 1080\n"
                         "→ 게임 캡처 위에 놓고 우클릭 → 변환 → 화면에 맞추기",
                 bg=CARD_HI, fg="#c8c8d4", font=font(9), anchor="w", justify="left",
                 padx=10, pady=6).pack(fill="x", pady=(4, 0))
        self._update_obs_label()

        # -- 기록 등록 도우미 (오른쪽 한 줄 전체)
        b = card(right, "기록 등록 도우미  ·  hard-archive 1등 갱신 기록 등록", grow=True)
        import sys as _sys
        self.register = RegisterPanel(self, b, _sys.modules[__name__])
        if not OVERLAY:                         # 등록 도우미만 쓰는 화면: 목록을 넓고 길게
            k = max(1.0, float(root.tk.call("tk", "scaling")) / 1.3333)
            self.register.canvas.config(width=int(820 * k), height=int(340 * k))

        # -- 로그
        self.log_label = tk.Label(root, text="", bg=BG, fg=SUB, font=font(9), anchor="w",
                                  justify="left")
        self.log_label.pack(fill="x", padx=20, pady=(0, 6))

        # -- 출처 / 라이선스
        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", padx=20, pady=(0, 12))

        def link(text, cmd):
            lb = tk.Label(foot, text=text, bg=BG, fg="#6f6f80", font=font(8), cursor="hand2")
            lb.bind("<Button-1>", lambda e: cmd())
            lb.bind("<Enter>", lambda e: lb.config(fg=TEXT))
            lb.bind("<Leave>", lambda e: lb.config(fg="#6f6f80"))
            lb.pack(side="left")

        def sep():
            tk.Label(foot, text="  ·  ", bg=BG, fg="#4a4a58", font=font(8)).pack(side="left")

        link("기록 출처: hard-archive.com", lambda: webbrowser.open("https://hard-archive.com"))
        sep()
        link("글자 인식: Tesseract OCR (Apache-2.0)",
             lambda: webbrowser.open("https://github.com/tesseract-ocr/tesseract"))
        sep()
        link("오픈소스 라이선스", self._open_licenses)
        tk.Label(foot, text=f"v{__version__}", bg=BG, fg="#4a4a58", font=font(8)).pack(side="right")

    def _status_row(self, body, name):
        r = row(body)
        dot = tk.Label(r, text="●", bg=CARD, fg=SUB, font=font(10))
        dot.pack(side="left")
        col = tk.Frame(r, bg=CARD)
        col.pack(side="left", padx=(6, 0))
        tk.Label(col, text=name, bg=CARD, fg=TEXT, font=font(10, True)).pack(anchor="w")
        val = tk.Label(col, text="확인 중…", bg=CARD, fg=SUB, font=font(9), justify="left")
        val.pack(anchor="w")
        return {"row": r, "dot": dot, "val": val}

    def _set_status(self, st, color, text):
        st["dot"].config(fg=color)
        st["val"].config(text=text)

    def log(self, msg):
        stamp = time.strftime("%H:%M:%S")
        self.logs = (self.logs + [f"{stamp}  {msg}"])[-3:]
        self.log_label.config(text="\n".join(self.logs))

    # ============================================================ 설정 동작
    def _step_seconds(self, d):
        v = max(3, min(60, int(settings.get("show_seconds")) + d))
        if d:
            settings.set("show_seconds", v)
        self.sec_label.config(text=f"{v}초")
        if hasattr(self, "hk_help"):
            self._update_hk_help()

    # -- 내 아이디 / 아이콘
    def _on_id_change(self):
        settings.set("my_id", self.id_var.get().strip())
        self._redraw_visible()

    def _update_icon_preview(self):
        try:
            from PIL import Image, ImageTk
            img = Image.open(settings.icon_path()).convert("RGBA").resize((28, 28), Image.LANCZOS)
            self._icon_tk = ImageTk.PhotoImage(img, master=self.root)
            self.icon_preview.config(image=self._icon_tk)
        except Exception:
            self.icon_preview.config(image="", text="?")

    def _pick_icon(self):
        path = filedialog.askopenfilename(title="아이콘 이미지 선택",
                                          filetypes=[("이미지", "*.png *.jpg *.jpeg *.webp *.gif *.bmp")])
        if not path:
            return
        try:
            from PIL import Image
            img = Image.open(path).convert("RGBA")
            if img.getbbox():
                img = img.crop(img.getbbox())          # 투명한 여백 잘라내기
            side = max(img.size)                         # 정사각형으로 (가운데 맞춤)
            sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
            sq.resize((256, 256), Image.LANCZOS).save(USER_ICON_FILE)
        except Exception as e:
            self.log(f"아이콘을 불러오지 못했어요: {e}")
            return
        settings.set("my_icon", True)
        self._apply_icon()
        self.log("아이콘을 바꿨어요.")

    def _reset_icon(self):
        settings.set("my_icon", False)
        self._apply_icon()

    def _apply_icon(self):
        for layer in (self.cards, self.panel):
            layer.set_icon(settings.icon_path())
        self._update_icon_preview()
        self._redraw_visible()

    def _redraw_visible(self):
        """설정이 바뀌면 떠 있는 박스·패널 다시 그리기"""
        if self.cards.visible:
            self._show_cards()
        if self.panel.visible:
            self._show_panel()

    # -- 새 버전 알림
    def _check_update(self):
        res = updater.check()
        if res:
            self.events.put(("update", res[0], res[1]))

    def _show_update(self, ver, url):
        self.update_label.config(text=f"새 버전이 나왔어요: v{ver}  (지금 v{__version__})")
        self.update_btn.command = lambda: webbrowser.open(url)
        self.update_bar.pack(fill="x", padx=16, pady=(12, 0), before=self.head_frame)
        self.log(f"새 버전(v{ver})이 있어요. 위쪽 [다운로드]를 누르면 받는 페이지가 열려요.")

    def _open_licenses(self):
        f = LICENSE_DIR / "THIRD_PARTY_NOTICES.txt"
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(f))
            else:
                webbrowser.open(f.as_uri())
        except Exception as e:
            self.log(f"라이선스 파일을 열지 못했어요: {e}")

    def _pick_tesseract(self):
        path = filedialog.askopenfilename(title="tesseract.exe 선택",
                                          filetypes=[("tesseract.exe", "tesseract.exe"), ("exe", "*.exe")])
        if path:
            settings.set("tesseract_cmd", path)
            threading.Thread(target=self._init_tesseract, daemon=True).start()
        threading.Thread(target=self._check_update, daemon=True).start()

    def _init_tesseract(self):
        ok, msg = setup_tesseract(settings.get("tesseract_cmd"))
        self.events.put(("ocr", ok, msg))

    def _update_hk_help(self):
        a, b = settings.get("hotkey_show"), settings.get("hotkey_panel")
        sec = settings.get("show_seconds")
        self.hk_help.config(text=(
            f"① {a}  곡 5개가 뜬 화면에서 누르면 스캔해서 곡 밑에 기록 표시\n"
            f"② {b}  기록 바로 닫기 ({sec}초가 지나면 자동으로 닫혀요)\n"
            f"③ 닫히면 오른쪽에 기록 패널이 떠요  →  {b}로 켜기/끄기\n"
            f"※ 기록이 떠 있을 때 {a}를 또 눌러도 다시 스캔하지 않아요\n"
            f"※ 단축키는 게임 화면이 앞에 있을 때만 동작해요"))

    def _apply_hotkeys(self):
        if not OVERLAY:                # 오버레이를 꺼두면 단축키를 잡지 않음 (Insert/Delete 원래대로)
            return
        self.hotkeys.set_keys({"show": settings.get("hotkey_show"),
                               "panel": settings.get("hotkey_panel")})

    def _start_capture(self, key):
        if self.capturing:
            return
        self.capturing = key
        self.hotkeys.suspend()            # 지금 단축키가 눌려도 동작 안 하게
        self.hk_buttons[key].config(text="키를 누르세요…")
        self.hk_buttons[key].set_primary(True)
        self.hk_msg.config(text="")
        self.root.focus_force()
        self.root.bind("<KeyPress>", self._on_capture_key)

    def _end_capture(self):
        key = self.capturing
        self.capturing = None
        self.root.unbind("<KeyPress>")
        self.hk_buttons[key].config(text=settings.get(key))
        self.hk_buttons[key].set_primary(False)
        self._apply_hotkeys()
        self._update_hk_help()

    def _on_capture_key(self, event):
        if event.keysym == "Escape":
            self._end_capture()
            return
        name, err = winapi.event_to_hotkey(event)
        if err:
            self.hk_msg.config(text=err)
            return
        if not name:
            return                         # Ctrl/Alt만 누른 상태: 다음 키 기다림
        other = "hotkey_panel" if self.capturing == "hotkey_show" else "hotkey_show"
        if name == settings.get(other):
            self.hk_msg.config(text=f"{name}는 이미 다른 기능에 쓰고 있어요.")
            return
        settings.set(self.capturing, name)
        self.log(f"단축키 변경: {name}")
        self._end_capture()

    # ============================================================ 데이터
    def _update_refresh_button(self):
        if self.loading:
            return
        left = settings.manual_refresh_left()
        total = config.MANUAL_REFRESH_PER_DAY
        if left > 0:
            self.btn_refresh.config(text=f"랭킹 새로고침  {left}/{total}")
            self.btn_refresh.set_primary(True)
        else:
            self.btn_refresh.config(text="오늘 횟수 다 씀")
            self.btn_refresh.set_primary(False)

    def _on_refresh_click(self):
        if self.loading:
            return
        if settings.manual_refresh_left() <= 0:
            self.log(f"새로고침은 하루 {config.MANUAL_REFRESH_PER_DAY}번까지예요. "
                     "내일 다시 누를 수 있고, 자동 갱신은 계속돼요.")
            return
        settings.use_manual_refresh()
        self.refresh_data(force=True, manual=True)

    def _auto_check(self):
        """켜져 있는 동안 주기적으로: 자동 갱신 시간이 지났으면 받기 (수동 횟수와 별개)"""
        self._update_refresh_button()           # 날짜가 바뀌면 횟수 다시 표시
        if not self.loading and archive.needs_refresh(settings.auto_refresh_hours()):
            self.refresh_data(force=False)
        self.root.after(config.AUTO_CHECK_MINUTES * 60 * 1000, self._auto_check)

    def refresh_data(self, force=True, manual=False):
        if self.loading:
            return
        self.loading = True
        self.manual_pending = manual
        self.btn_refresh.config(text="받는 중…")
        self._set_status(self.st_data, WARN, "기록 불러오는 중…")
        hours = settings.auto_refresh_hours()

        def work():
            try:
                data = archive.load(force=force, log=lambda m: self.events.put(("log", m)),
                                    max_age_hours=hours)
                self.events.put(("data", data, None))
            except Exception as e:
                self.events.put(("data", None, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_data(self, data, err):
        self.loading = False
        if data is None and self.manual_pending:
            settings.use_manual_refresh(-1)      # 실패하면 횟수 돌려줌
        self.manual_pending = False
        self._update_refresh_button()
        if data is None:
            self._set_status(self.st_data, ERR, f"불러오기 실패: {err[:40]}")
            self.log("랭킹을 받지 못했어요. 인터넷 연결을 확인해주세요.")
            return
        self.data = data
        n = sum(len(v) for v in data.values())
        t = archive.updated_at()
        when = time.strftime("%m/%d %H:%M", time.localtime(t)) if t else "-"
        nxt = time.strftime("%m/%d %H:%M", time.localtime(t + settings.auto_refresh_hours() * 3600)) if t else "-"
        self._set_status(self.st_data, OK, f"{n:,}개 패턴  ·  {when} 받음\n"
                                           f"하루 1번 자동 갱신 (다음: {nxt}쯤)")
        self.log("랭킹 데이터 준비 완료")

    # ============================================================ 게임 창 감시
    def _watch_game(self):
        def work():
            g = winapi.find_game_window()
            self.events.put(("game", g))
        threading.Thread(target=work, daemon=True).start()
        self.root.after(3000, self._watch_game)

    def _watch_focus(self):
        """게임이 맨 앞에 있을 때만 단축키를 잡음 → 다른 프로그램에서는 Insert/Delete가 원래대로 동작.
        게임 창을 못 찾는 경우엔 항상 켜둠."""
        if not self.capturing:
            fg = winapi.foreground_exe()
            if fg is None:                     # Windows가 아님 (테스트)
                active = True
            else:
                key = config.GAME_WINDOW_KEYWORD.lower()
                active = (key in fg) or not self.game_present
            self.hotkeys.set_enabled(active)
        self.root.after(250, self._watch_focus)

    def _on_game(self, g):
        self.game_present = bool(g)
        if g:
            x, y, w, h, title = g
            ratio_ok = abs(w / h - 16 / 9) < 0.02
            self._set_status(self.st_game, OK if ratio_ok else WARN,
                             f"{title}  ·  {w}x{h}" + ("" if ratio_ok else "  (16:9가 아니에요)"))
        else:
            self._set_status(self.st_game, WARN, "찾지 못함 — 게임을 켜면 자동으로 잡혀요")

    # ============================================================ 이벤트 루프
    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "hotkey":
                    if self.editing:
                        pass
                    elif ev[1] == "show":
                        self._on_show_key()
                    elif ev[1] == "panel":
                        self._on_panel_key()
                elif kind == "result":
                    if not any(not r["note"] for r in ev[2]) and self.results:
                        # 한 곡도 못 찾음 = 곡 선택 화면이 아닐 가능성. 이전 기록은 그대로 둠
                        self.log("곡 선택 화면이 아닌 것 같아요. 이전 기록을 그대로 둘게요.")
                        continue
                    self.rect, self.results = ev[1], ev[2]
                    self._show_cards_timed()
                elif kind == "data":
                    self._on_data(ev[1], ev[2])
                elif kind == "ocr":
                    self._set_status(self.st_ocr, OK if ev[1] else ERR,
                                     ev[2] if ev[1] else "찾을 수 없음 — 설치 후 '경로 지정'을 눌러주세요")
                elif kind == "game":
                    self._on_game(ev[1])
                elif kind == "update":
                    self._show_update(ev[1], ev[2])
                elif kind.startswith("reg_"):
                    self.register.on_event(ev)
                elif kind == "log":
                    self.log(ev[1])
        except queue.Empty:
            pass
        self.root.after(50, self._poll)

    # ============================================================ 인식 / 오버레이
    def _on_show_key(self):
        """스캔 키: 곡 인식만 함. 기록이 떠 있을 때는 무시 (실수로 두 번 눌러 엉뚱한 화면을 찍지 않게)"""
        if self.cards.visible:
            self.log(f"이미 기록이 떠 있어요. 닫으려면 {settings.get('hotkey_panel')}를 누르세요.")
            return
        if self.busy:
            return
        if self.data is None:
            self.log("아직 랭킹 데이터를 불러오는 중이에요.")
            return
        self.busy = True
        threading.Thread(target=self._work, daemon=True).start()

    def _on_panel_key(self):
        """닫기/패널 키: 기록이 떠 있으면 바로 닫기(→ 오른쪽 패널), 그 뒤로는 패널 켜기/끄기"""
        if self.cards.visible:
            self._hide_cards()
        elif self.panel.visible:
            self.panel.hide()
        else:
            self._show_panel()

    def _work(self):
        try:
            rect, desc = winapi.game_rect()
            if not desc:
                self.events.put(("log", "게임 창을 못 찾아서 화면 전체를 캡처했어요."))
            t = time.time()
            res = analyze(winapi.capture(rect), self.data)
            ok = sum(1 for r in res if not r["note"])
            self.events.put(("log", f"인식 완료 {time.time() - t:.1f}초 · {ok}/5곡 매칭"))
            self.events.put(("result", rect, res))
        except Exception as e:
            self.events.put(("log", f"인식 실패: {e}"))
        finally:
            self.busy = False

    # -- 카드 밑 박스
    def _card_params(self, **over):
        off = settings.get("card_offset") or [0, 0]
        prm = {"align": settings.get("card_align"), "scale": float(settings.get("card_scale") or 1),
               "dx": float(off[0]), "dy": float(off[1])}
        prm.update(over)
        return prm

    def _show_cards(self, **over):
        rect = self.edit_rect if self.editing else self.rect
        self.draw_rect = rect
        x, y, w, h = rect
        s = w / L.BASE_W
        prm = self._card_params(**over)
        # 조정 모드는 실제 기록·아이디 대신 항상 예시 데이터(player)로 보여줌
        results = render.demo_results() if self.editing else self.results
        bx1, by1, bx2, by2 = render.overlay_bounds(**prm)
        self.cards.show(x + round(bx1 * s), y + round(by1 * s),
                        round((bx2 - bx1) * s), round((by2 - by1) * s),
                        render.overlay_ops(results, edit=self.editing,
                                           my_id=settings.get("my_id"), **prm), s, bx1, by1)
        self.card_prm = prm

    def _show_cards_timed(self):
        self.panel.hide()                      # 박스가 떠 있는 동안 패널은 숨김
        self._show_cards()
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
        self.hide_job = self.root.after(int(settings.get("show_seconds")) * 1000, self._hide_cards)

    def _hide_cards(self):
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
            self.hide_job = None
        self.cards.hide()
        if settings.get("auto_panel") and self.results:
            self._show_panel()

    # -- 오른쪽 패널
    def _show_panel(self, at=None, scale=None):
        """at: 화면 좌표 (x, y)를 직접 지정 (크기 조정 중), scale: 패널 배율 직접 지정"""
        rect = self.edit_rect if self.editing else (self.rect or winapi.game_rect()[0])
        self.draw_rect = rect
        gx, gy, gw, gh = rect
        s = gw / L.BASE_W
        ps = scale if scale is not None else float(settings.get("panel_scale") or 1.0)
        ops, pw, ph = render.panel_ops(self.results or [], settings.get("hotkey_panel"),
                                       settings.get("hotkey_show"), edit=self.editing, scale=ps,
                                       my_id=settings.get("my_id"))
        w, h = round(pw * s) + 1, round(ph * s) + 1
        if at:
            sx, sy = at
        else:
            bx, by = settings.get("panel_pos") or render.panel_default_pos(pw, ph)
            sx, sy = gx + round(bx * s), gy + round(by * s)
            sx = max(gx, min(sx, gx + gw - w))       # 게임 화면 밖으로 안 나가게
            sy = max(gy, min(sy, gy + gh - h))
        self.panel.show(sx, sy, w, h, ops, s)

    # ============================================================ OBS 브라우저 소스
    def _obs_start(self):
        err = self.obs.start(int(settings.get("obs_port") or 18640))
        if err:
            self.log(f"OBS 브라우저 소스를 못 켰어요: {err}")
        else:
            for layer in (self.cards, self.panel):
                self._obs_sync(layer)
        self._update_obs_label()

    def _set_obs_enabled(self, v):
        settings.set("obs_enabled", v)
        if v:
            self._obs_start()
            if self.obs.running:
                self.log("OBS 브라우저 소스를 켰어요. 주소를 OBS에 붙여넣으세요.")
        else:
            self.obs.stop()
            self._update_obs_label()
        self._refresh_local_layers()

    def _set_obs_only(self, v):
        settings.set("obs_only", v)
        self._refresh_local_layers()

    def _refresh_local_layers(self):
        """'방송에만 보이기'를 바꾸면 지금 떠 있는 박스·패널을 내 화면에 다시 띄우거나 숨김"""
        for layer in (self.cards, self.panel):
            if layer.visible and layer.last:
                layer.show(*layer.geom, *layer.last)

    def _update_obs_label(self):
        if not hasattr(self, "obs_url_label"):
            return
        if self.obs.running:
            self.obs_url_label.config(text=self.obs.url(), fg=ACCENT_HI)
        else:
            port = int(settings.get("obs_port") or 18640)
            self.obs_url_label.config(text=f"http://127.0.0.1:{port}/  (꺼짐)", fg=SUB)

    def _copy_obs_url(self):
        url = self.obs.url() or f"http://127.0.0.1:{int(settings.get('obs_port') or 18640)}/"
        self.root.clipboard_clear()
        self.root.clipboard_append(url)
        self.log("OBS 주소를 복사했어요." + ("" if self.obs.running else " (OBS 브라우저 소스를 켜야 보여요)"))

    def _obs_sync(self, layer):
        """박스·패널이 바뀔 때마다 OBS 화면(1920x1080 기준)에도 같은 자리에 그림"""
        if not self.obs.running:
            return
        if not layer.visible or not layer.last or not self.draw_rect:
            self.obs.clear(layer.name)
            return
        ops, scale, ox, oy = layer.last
        gx, gy = self.draw_rect[0], self.draw_rect[1]
        sx, sy = layer.geom[0], layer.geom[1]
        self.obs.set_layer(layer.name, ops, (sx - gx) / scale - ox, (sy - gy) / scale - oy,
                           alpha=250 if layer is self.cards else 240)

    # ============================================================ 위치·크기 조정 모드
    def _toggle_edit(self):
        if self.editing:
            self._end_edit()
        else:
            self._start_edit()

    def _start_edit(self):
        self.editing = True
        rect, _ = winapi.game_rect()
        self.edit_rect = self.rect if (self.rect and self.rect[2] == rect[2]) else rect
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
            self.hide_job = None
        self.cards.hide()
        self.panel.hide()
        self.btn_edit.config(text="완료")
        self.btn_edit.set_primary(True)
        self._open_backdrop()
        for layer, handler in ((self.cards, "card"), (self.panel, "panel")):
            layer.set_interactive(True)
            c = layer.canvas
            c.bind("<ButtonPress-1>", lambda e, h=handler: self._drag_start(h, e))
            c.bind("<B1-Motion>", self._drag_move)
            c.bind("<ButtonRelease-1>", self._drag_end)
        self._show_cards()
        self._show_panel()
        self._raise_layers()
        self.root.after(200, self._raise_layers)
        self.log("박스와 패널을 드래그해서 옮기고, 오른쪽 아래 모서리로 크기를 바꾸세요.")

    def _end_edit(self):
        if not self.editing:
            return
        self.editing = False
        self.drag = None
        for layer in (self.cards, self.panel):
            for ev in ("<ButtonPress-1>", "<B1-Motion>", "<ButtonRelease-1>"):
                layer.canvas.unbind(ev)
            layer.set_interactive(False)
            layer.hide()
        if self.backdrop:
            self.backdrop.destroy()
            self.backdrop = None
        self.btn_edit.config(text="조정하기")
        self.btn_edit.set_primary(False)
        if self.results and settings.get("auto_panel"):
            self._show_panel()
        self.log("위치·크기를 저장했어요. 다음부터 이 자리에 떠요.")

    def _open_backdrop(self):
        """조정 모드 배경: 예시 레더 화면 + 도구 막대"""
        x, y, w, h = self.edit_rect
        bd = tk.Toplevel(self.root)
        bd.overrideredirect(True)
        bd.attributes("-topmost", True)
        bd.configure(bg="#000000")
        bd.geometry(f"{w}x{h}+{x}+{y}")
        cv = tk.Canvas(bd, width=w, height=h, bg="#000000", highlightthickness=0)
        cv.pack()
        try:
            from PIL import Image, ImageTk
            img = Image.open(EXAMPLE_FILE).convert("RGB").resize((w, h), Image.LANCZOS)
            self._bd_img = ImageTk.PhotoImage(img)
            cv.create_image(0, 0, anchor="nw", image=self._bd_img)
        except Exception as e:
            self.log(f"예시 화면을 못 불러왔어요: {e}")
        # 도구 막대 (화면 위 가운데)
        bar = tk.Frame(bd, bg=CARD, highlightbackground=ACCENT, highlightthickness=2)
        tk.Label(bar, text="위치 · 크기 조정", bg=CARD, fg=TEXT, font=font(11, True)).pack(
            side="left", padx=(14, 16), pady=8)
        tk.Label(bar, text="기록 박스 위치", bg=CARD, fg=SUB, font=font(9)).pack(side="left")
        self.bd_align = {}
        for val, label in (("left", "왼쪽"), ("center", "가운데"), ("right", "오른쪽"), ("free", "자유")):
            btn = FlatButton(bar, label, lambda v=val: self._set_align(v))
            btn.pack(side="left", padx=(6, 0))
            self.bd_align[val] = btn
        FlatButton(bar, "초기화", self._reset_layout).pack(side="left", padx=(16, 0))
        FlatButton(bar, "완료", self._end_edit, primary=True).pack(side="left", padx=(6, 14))
        cv.create_window(w // 2, 16, window=bar, anchor="n")
        hint = tk.Label(bd, text="박스나 패널을 드래그해서 옮기고, 핑크색 모서리를 끌어서 크기를 바꾸세요.  "
                                 "기록 박스를 끌어서 옮기면 '자유'로 바뀌고, 왼쪽·가운데·오른쪽을 누르면 "
                                 "카드 밑 정해진 자리로 돌아가요.  (예시 화면 — 실제 게임에서도 같은 자리에 떠요)",
                        bg="#000000", fg="#dddddd", font=font(9))
        cv.create_window(w // 2, 70, window=hint, anchor="n")
        bd.update_idletasks()
        bd_hwnd = winapi.toplevel_hwnd(bd)
        winapi.make_noactivate(bd_hwnd)       # 배경을 눌러도 박스를 가리지 않게
        bd.bind("<ButtonRelease-1>", lambda e: self._raise_layers(), add="+")
        self.backdrop = bd
        self._sync_align_buttons()

    def _raise_layers(self):
        self.cards.raise_()
        self.panel.raise_()

    def _set_align(self, val):
        prm = self._card_params()
        if val == "free":
            if prm["align"] != "free":     # 지금 자리 그대로 자유 배치로
                dx, dy = render.to_free(prm["align"], prm["scale"], prm["dx"], prm["dy"])
                settings.set("card_offset", [round(dx, 1), round(dy, 1)])
        else:
            settings.set("card_offset", [0, 0])     # 왼쪽/가운데/오른쪽은 카드 밑 정해진 자리
        settings.set("card_align", val)
        self._sync_align_buttons()
        if self.editing:
            self._show_cards()

    def _sync_align_buttons(self):
        cur = settings.get("card_align")
        for group in (getattr(self, "bd_align", {}), self.ui_align):
            for val, btn in group.items():
                try:
                    btn.set_primary(val == cur)
                except tk.TclError:
                    pass

    def _reset_layout(self):
        for k in ("card_align", "card_offset", "card_scale", "panel_pos", "panel_scale"):
            settings.set(k, settings.DEFAULTS[k])
        self._sync_align_buttons()
        if self.editing:
            self._show_cards()
            self._show_panel()
        elif self.panel.visible:
            self._show_panel()
        self.log("박스와 패널을 기본 위치·크기로 되돌렸어요.")

    # -- 드래그
    @staticmethod
    def _mouse(e):
        """마우스 화면 좌표. Windows에서는 OS에 직접 물어봄
        (창을 움직이는 중에는 tkinter의 x_root가 옛 창 위치 기준으로 계산돼서 튀는 문제가 있음)"""
        return winapi.cursor_pos() or (e.x_root, e.y_root)

    def _drag_start(self, which, e):
        layer = self.cards if which == "card" else self.panel
        x, y, w, h = layer.geom
        s = self.edit_rect[2] / L.BASE_W
        mx, my = self._mouse(e)
        d = {"which": which, "mx": mx, "my": my, "x": x, "y": y, "s": s, "mode": "move"}
        if which == "panel":
            ps = float(settings.get("panel_scale") or 1.0)
            corner = 30 * ps * s
            if e.x >= w - corner and e.y >= h - corner:
                d["mode"] = "resize"
            d.update(scale=ps, w=w)
        else:
            prm = self.card_prm
            # 누른 위치(1080 기준)가 어떤 박스의 오른쪽 아래 모서리인지 확인
            bx1, by1, _, _ = render.overlay_bounds(**prm)
            px, py = bx1 + e.x / s, by1 + e.y / s
            corner = 30 * prm["scale"]
            for i in range(L.CARD_COUNT):
                x1, y1, x2, y2 = render.card_box(i, **prm)
                if x2 - corner <= px <= x2 and y2 - corner <= py <= y2:
                    d["mode"] = "resize"
            if d["mode"] == "move" and prm["align"] != "free":
                # 끌어서 옮기면 자동으로 '자유' 배치로 바뀜 (지금 자리에서 시작)
                fdx, fdy = render.to_free(prm["align"], prm["scale"], prm["dx"], prm["dy"])
                prm = dict(prm, align="free", dx=fdx, dy=fdy)
                settings.set("card_align", "free")
                self._sync_align_buttons()
            d.update(prm=dict(prm))
        try:
            layer.canvas.config(cursor="size_nw_se" if d["mode"] == "resize" else "fleur")
        except tk.TclError:   # Windows 전용 커서
            layer.canvas.config(cursor="sizing" if d["mode"] == "resize" else "fleur")
        self.drag = d

    def _drag_move(self, e):
        d = self.drag
        if not d:
            return
        mx, my = self._mouse(e)
        dx, dy = mx - d["mx"], my - d["my"]
        s = d["s"]
        if d["which"] == "panel":
            if d["mode"] == "move":
                self.panel.move(d["x"] + dx, d["y"] + dy)
            else:
                ns = max(render.PANEL_SCALE_MIN,
                         min(render.PANEL_SCALE_MAX, d["scale"] * (d["w"] + dx) / d["w"]))
                d["new_scale"] = ns
                self._show_panel(at=(d["x"], d["y"]), scale=ns)
        else:
            prm = d["prm"]
            if d["mode"] == "move":
                # 다시 그리지 않고 창만 옮김 (부드럽고 정확함). 저장은 놓을 때
                self.cards.move(d["x"] + dx, d["y"] + dy)
                d["moved"] = (dx, dy)
            else:
                base_w = render.BOX_W * prm["scale"] * s
                k = 2 if prm["align"] == "center" else 1     # 가운데 정렬은 양쪽으로 커짐
                ns = prm["scale"] * (base_w + dx * k) / base_w
                ns = max(render.BOX_SCALE_MIN, min(render.BOX_SCALE_MAX, ns))
                self._show_cards(scale=ns)
        self._raise_layers()

    def _drag_end(self, e):
        d = self.drag
        self.drag = None
        if not d:
            return
        if d["which"] == "panel":
            self.panel.canvas.config(cursor="fleur")
            if "new_scale" in d:
                settings.set("panel_scale", round(d["new_scale"], 3))
            gx, gy, gw, gh = self.edit_rect
            s = gw / L.BASE_W
            x, y, _, _ = self.panel.geom
            settings.set("panel_pos", [round((x - gx) / s, 1), round((y - gy) / s, 1)])
        else:
            self.cards.canvas.config(cursor="fleur")
            prm = self.card_prm
            if "moved" in d:                      # 옮긴 만큼 자유 배치 위치에 더함
                mdx, mdy = d["moved"]
                p0 = d["prm"]
                prm = dict(p0, dx=p0["dx"] + mdx / d["s"], dy=p0["dy"] + mdy / d["s"])
                self.card_prm = prm
            settings.set("card_align", prm["align"])
            settings.set("card_offset", [round(prm["dx"], 1), round(prm["dy"], 1)])
            settings.set("card_scale", round(prm["scale"], 3))
            self._sync_align_buttons()
            self._show_cards()                    # 저장한 값으로 다시 그려서 화면과 설정을 맞춤
            self._raise_layers()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()
