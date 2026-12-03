"""설정 창의 '기록 등록 도우미' 칸.

스크린샷 여러 장 → 인식 → 현재 1등보다 높은 기록만 목록으로 → [등록하기] 누르면
등록 창(register_window.py, 별도 프로세스)이 열려서 사이트 등록 화면을 자동으로 채움.
제출은 사용자가 직접.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from paths import APP_DIR

JOB_DIR = APP_DIR / "register"
DONE_FILE = APP_DIR / "registered.json"          # 이미 제출한 기록 (다시 안 보여주려고)
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
ROW_BG = "#16161e"                               # 목록 한 줄 배경 (버튼이 잘 보이게 조금 어둡게)
BTN_COLOR = {"4B": "#22b383", "5B": "#3d9be9", "6B": "#f0962a", "8B": "#9b5cf0"}


def record_key(s) -> str:
    return f"{s['song_id']}|{s['button']}|{s['level']}|{s['judge']}|{s['score']}"


def load_done() -> dict:
    try:
        return json.loads(DONE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_done(d: dict):
    try:
        DONE_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


class RegisterPanel:
    def __init__(self, app, parent, ui):
        """ui: app 모듈의 디자인 도구 (FlatButton, font, 색)"""
        self.app, self.ui = app, ui
        self.scanner = None
        self.busy = False
        self.items: list[dict] = []          # 1등 갱신 후보
        self.jobs: dict[str, Path] = {}      # record_key -> job 파일
        self.done = load_done()
        self.not_top: list[dict] = []        # 1등이 아닌 기록
        self.fails: list[dict] = []          # 인식 못한 사진
        self.view = "new"                    # 목록에 보여줄 것: new / not_top / fail
        self.proc = None                     # 열려 있는 등록 창 (하나만 씀)
        U = ui
        top = tk.Frame(parent, bg=U.CARD)
        top.pack(fill="x")
        U.FlatButton(top, "폴더 고르기", self.pick_folder).pack(side="right")
        U.FlatButton(top, "사진 고르기", self.pick_files, primary=True).pack(side="right", padx=(0, 6))
        self.status = tk.Label(top, text="스크린샷을 고르면 1등을 갱신한\n기록만 골라서 보여줘요.",
                               bg=U.CARD, fg=U.SUB, font=U.font(10), justify="left", anchor="w")
        self.status.pack(side="left", fill="x")

        # 테스트 모드: 1등이 아니어도 목록에 보여주고, 등록 창에서 업로드·제출을 막음
        self.test_var = tk.BooleanVar(value=False)
        tk.Checkbutton(parent, text="테스트 모드 (1등 아니어도 표시 · 사진 업로드와 제출은 막음)",
                       variable=self.test_var, bg=U.CARD, fg=U.SUB, selectcolor=U.CARD_HI,
                       activebackground=U.CARD, activeforeground=U.TEXT, font=U.font(9),
                       anchor="w", command=self._render, highlightthickness=0, bd=0
                       ).pack(fill="x", pady=(6, 0))

        # 목록 종류 고르기
        tabs = tk.Frame(parent, bg=U.CARD)
        tabs.pack(fill="x", pady=(6, 0))
        self.tab_btns = {}
        for key, label in (("new", "1등 갱신"), ("not_top", "1등 아님"), ("fail", "인식 못함")):
            b = U.FlatButton(tabs, label, lambda k=key: self._set_view(k))
            b.pack(side="left", padx=(0, 4))
            self.tab_btns[key] = (b, label)

        # 목록 (스크롤)
        box = tk.Frame(parent, bg=U.CARD)
        box.pack(fill="both", expand=True, pady=(8, 0))
        # 윈도우 배율(125%/150%)에 맞춰 목록 칸 크기도 같이 키움 (글자만 커지고 칸은 그대로면 잘림)
        try:
            k = max(1.0, float(box.tk.call("tk", "scaling")) / 1.3333)
        except Exception:
            k = 1.0
        self.canvas = tk.Canvas(box, bg=U.CARD, highlightthickness=0,
                                height=int(200 * k), width=int(540 * k))
        sb = tk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.list = tk.Frame(self.canvas, bg=U.CARD)
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        win_id = self.canvas.create_window((0, 0), window=self.list, anchor="nw")
        # 목록 폭 = 보이는 칸 폭 (넘치는 글자는 잘리고, 오른쪽 버튼은 항상 보이게)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(win_id, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self._update_tabs()
        self._render()
        app.root.after(1000, self._watch_jobs)

    def _wheel(self, e):
        try:
            if str(e.widget).startswith(str(self.canvas)):
                self.canvas.yview_scroll(int(-e.delta / 120), "units")
        except Exception:
            pass

    # ------------------------------------------------------------ 사진 고르기
    def pick_files(self):
        fs = filedialog.askopenfilenames(title="기록 스크린샷 고르기 (여러 장 가능)",
                                         filetypes=[("이미지", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if fs:
            self.start(list(fs))

    def pick_folder(self):
        d = filedialog.askdirectory(title="스크린샷 폴더 고르기")
        if d:
            fs = [str(p) for p in Path(d).rglob("*") if p.suffix.lower() in IMG_EXT]
            if not fs:
                self.status.config(text="그 폴더에는 사진이 없어요.")
                return
            self.start(sorted(fs))

    def start(self, files):
        if self.busy:
            return
        if self.app.data is None:
            self.status.config(text="랭킹 데이터를 불러오는 중이에요. 잠시 후 다시 해주세요.")
            return
        self.busy = True
        self.status.config(text=f"분석 준비 중… (0/{len(files)})")
        threading.Thread(target=self._scan, args=(files, bool(self.test_var.get())), daemon=True).start()

    def _scan(self, files, test=False):
        from rec_reader import RecordScanner, best_per_pattern
        try:
            if self.scanner is None:
                self.scanner = RecordScanner()
            shots, n = [], len(files)
            for i, f in enumerate(files, 1):
                shots.append(self.scanner.scan(f, self.app.data))
                if i % 3 == 0 or i == n:
                    self.app.events.put(("reg_progress", i, n))
            best = best_per_pattern(shots, only_new=not test)
            stat = {
                "total": n,
                "new": len(best),
                "not_top": sum(1 for s in shots if s.ok and not s.problem and not s.is_new_top),
                "fail": sum(1 for s in shots if not s.ok or s.problem),
            }
            not_top = [s.to_dict() for s in shots if s.ok and not s.problem and not s.is_new_top]
            fails = [s.to_dict() for s in shots if not s.ok or s.problem]
            self.app.events.put(("reg_done", [s.to_dict() for s in best], stat, not_top, fails))
        except Exception as e:
            self.app.events.put(("reg_error", str(e)))

    # app의 이벤트 루프에서 호출
    def on_event(self, ev):
        kind = ev[0]
        if kind == "reg_progress":
            self.status.config(text=f"분석 중… ({ev[1]}/{ev[2]})")
        elif kind == "reg_done":
            self.busy = False
            self.items = ev[1]
            st = ev[2]
            self.not_top, self.fails = ev[3], ev[4]
            self.view = "new"
            self._update_tabs()
            head = "[테스트] 인식된 기록" if self.test_var.get() else "1등 갱신"
            self.status.config(text=f"{st['total']}장 중 {head} {len(self.items)}건\n"
                                    f"1등 아님 {st['not_top']} · 인식 못함 {st['fail']}")
            self._render()
        elif kind == "reg_error":
            self.busy = False
            self.status.config(text=f"분석 실패: {ev[1][:60]}")

    # ------------------------------------------------------------ 목록
    def _set_view(self, key):
        self.view = key
        self._update_tabs()
        self._render()

    def _update_tabs(self):
        counts = {"new": len(self.items), "not_top": len(self.not_top), "fail": len(self.fails)}
        for key, (b, label) in self.tab_btns.items():
            b.config(text=f"{label} {counts[key]}")
            b.set_primary(key == self.view)

    def _render(self):
        U = self.ui
        for w in self.list.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)
        if self.view in ("fail", "not_top"):
            lst = self.fails if self.view == "fail" else self.not_top
            if lst:
                bar = tk.Frame(self.list, bg=U.CARD)
                bar.pack(fill="x", pady=(0, 2))
                U.FlatButton(bar, f"전체 삭제 ({len(lst)})",
                             lambda: self._delete([it["path"] for it in lst])).pack(side="right")
                tk.Label(bar, text="삭제하면 휴지통으로 가요 (되살리기 가능)",
                         bg=U.CARD, fg=U.SUB, font=U.font(9)).pack(side="left")
        if self.view == "fail":
            for it in self.fails:
                self._fail_row(it)
            if not self.fails:
                tk.Label(self.list, text="인식 못한 사진이 없어요.", bg=U.CARD, fg=U.SUB,
                         font=U.font(10)).pack(anchor="w", pady=6)
            return
        if self.view == "not_top":
            for it in self.not_top:
                self._info_row(it)
            if not self.not_top:
                tk.Label(self.list, text="없어요.", bg=U.CARD, fg=U.SUB, font=U.font(10)).pack(anchor="w", pady=6)
            return
        if not self.items:
            tk.Label(self.list, text="레더/버서스 결과 화면 스크린샷만 인식해요.\n"
                                     "등록은 사이트 화면에서 직접 [다음]을 눌러 제출해요.",
                     bg=U.CARD, fg=U.SUB, font=U.font(10), justify="left").pack(anchor="w", pady=6)
            return
        for it in self.items:
            self._row(it)

    def _record_row(self, it, buttons):
        """기록 한 칸: 1줄 = 키 난이도 곡 판정, 2~3줄 = 1등 점수 →/| 내 점수 + by 이름"""
        U = self.ui
        fr = tk.Frame(self.list, bg=ROW_BG, padx=10, pady=8)
        fr.pack(fill="x", pady=3)
        tk.Frame(fr, bg=BTN_COLOR.get(it["button"], U.SUB), width=4).pack(side="left", fill="y", padx=(0, 10))
        # 버튼 먼저 오른쪽에 붙여서 글자가 길어도 버튼은 항상 보이게
        btns = tk.Frame(fr, bg=ROW_BG)
        btns.pack(side="right")
        for w in reversed(buttons(btns)):
            w.pack(side="right", padx=(4, 0))
        body = tk.Frame(fr, bg=ROW_BG)
        body.pack(side="left", fill="x", expand=True)

        title = it["title"] if len(it["title"]) <= 20 else it["title"][:20] + "…"
        judge = "HARD" if it["judge"] == "hard" else "MAX"
        line1 = tk.Frame(body, bg=ROW_BG)
        line1.pack(anchor="w")
        tk.Label(line1, text=f"{it['button']} SC{it['level']}", bg=ROW_BG,
                 fg=BTN_COLOR.get(it["button"], U.TEXT), font=U.font(11, True)).pack(side="left")
        tk.Label(line1, text=f"  {title}", bg=ROW_BG, fg=U.TEXT, font=U.font(11, True)).pack(side="left")
        tk.Label(line1, text=f"  {judge}", bg=ROW_BG,
                 fg="#ff6a3d" if judge == "HARD" else "#ffd24a", font=U.font(11, True)).pack(side="left")

        new_top = bool(it.get("is_new_top"))
        if new_top and it.get("top_score") and int(it["top_score"]) == it["score"]:
            tk.Label(line1, text="  퍼펙트 공동 1등", bg=ROW_BG, fg="#c9a7ff",
                     font=U.font(10, True)).pack(side="left")
        if it.get("top_score"):
            ts = int(it["top_score"])
            old = f"{(ts // 100) / 100:.2f}%({ts:,})"
            old_by = f"by {it.get('top_player') or '-'}"
        else:
            old, old_by = "기록 없음", ""
        mine = f"{(it['score'] // 100) / 100:.2f}%({it['score']:,})"
        g = tk.Frame(body, bg=ROW_BG)
        g.pack(anchor="w", pady=(4, 0))
        tk.Label(g, text=old, bg=ROW_BG, fg=U.SUB, font=U.font(12)).grid(row=0, column=0, sticky="w")
        tk.Label(g, text=" → " if new_top else " | ", bg=ROW_BG,
                 fg=U.ACCENT if new_top else U.SUB, font=U.font(12, True)).grid(row=0, column=1)
        mf = tk.Frame(g, bg=ROW_BG)
        mf.grid(row=0, column=2, sticky="w")
        tk.Label(mf, text=mine, bg=ROW_BG, fg=U.TEXT, font=U.font(12, True)).pack(side="left")
        if it["score"] >= 1_000_000:
            tk.Label(mf, text=" PP", bg=ROW_BG, fg="#c9a7ff", font=U.font(11, True)).pack(side="left")
        elif it.get("max_combo"):
            tk.Label(mf, text=" MC", bg=ROW_BG, fg="#5ec8ff", font=U.font(11, True)).pack(side="left")
        tk.Label(g, text=old_by, bg=ROW_BG, fg=U.SUB, font=U.font(10)).grid(row=1, column=0, sticky="w")
        tk.Label(g, text="by 나", bg=ROW_BG, fg=U.SUB, font=U.font(10)).grid(row=1, column=2, sticky="w")
        if not it.get("score_checked", True):
            tk.Label(body, text="⚠ 점수 검증 못 함 — 등록 화면에서 확인",
                     bg=ROW_BG, fg=U.WARN, font=U.font(10)).pack(anchor="w", pady=(2, 0))

    def _row(self, it):
        """1등 갱신 기록: [보기] [등록하기]"""
        U = self.ui
        key = record_key(it)
        test = bool(self.test_var.get())

        def buttons(parent):
            out = [U.FlatButton(parent, "보기", lambda p=it["path"]: self._open_file(p))]
            if key in self.done and not test:
                out.append(tk.Label(parent, text="제출함 ✓", bg=ROW_BG, fg=U.OK, font=U.font(11, True)))
            else:
                out.append(U.FlatButton(parent, "테스트" if test else "등록하기",
                                        lambda i=it, t=test: self.open_register(i, t), primary=not test))
            return out
        self._record_row(it, buttons)

    @staticmethod
    def _open_file(path):
        try:
            if os.name == "nt":
                os.startfile(path)
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            pass

    @staticmethod
    def _show_in_folder(path):
        try:
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
        except Exception:
            pass

    def _delete(self, paths):
        """사진을 휴지통으로 (확인 받고)"""
        from tkinter import messagebox
        import winapi
        paths = [p for p in paths if os.path.exists(p)]
        if not paths:
            return
        msg = (f"이 사진을 휴지통으로 옮길까요?\n{os.path.basename(paths[0])}" if len(paths) == 1
               else f"사진 {len(paths)}장을 휴지통으로 옮길까요?\n(휴지통에서 되살릴 수 있어요)")
        if not messagebox.askyesno("사진 삭제", msg, parent=self.app.root):
            return
        try:
            ok = winapi.send_to_trash(paths)
        except Exception:
            ok = False
        if not ok:
            self.app.log("사진을 휴지통으로 옮기지 못했어요.")
            return
        gone = set(paths)
        self.fails = [it for it in self.fails if it["path"] not in gone]
        self.not_top = [it for it in self.not_top if it["path"] not in gone]
        self.app.log(f"사진 {len(paths)}장을 휴지통으로 옮겼어요.")
        self._update_tabs()
        self._render()

    def _fail_row(self, it):
        """인식 못한 사진: 파일 이름 + 이유 + [보기] [폴더]"""
        U = self.ui
        fr = tk.Frame(self.list, bg=ROW_BG, padx=8, pady=6)
        fr.pack(fill="x", pady=3)
        U.FlatButton(fr, "삭제", lambda p=it["path"]: self._delete([p])).pack(side="right")
        U.FlatButton(fr, "폴더", lambda p=it["path"]: self._show_in_folder(p)).pack(side="right", padx=(0, 4))
        U.FlatButton(fr, "보기", lambda p=it["path"]: self._open_file(p)).pack(side="right", padx=(0, 4))
        body = tk.Frame(fr, bg=ROW_BG)
        body.pack(side="left", fill="x", expand=True)
        name = os.path.basename(it["path"])
        if len(name) > 36:
            name = name[:17] + "…" + name[-17:]
        tk.Label(body, text=name, bg=ROW_BG, fg=U.TEXT, font=U.font(10, True)).pack(anchor="w")
        reason = it.get("problem") or "인식 못함"
        if it.get("title_ocr") and reason in ("곡을 찾지 못함", "판정 모드를 읽지 못함", "점수를 읽지 못함"):
            reason += f" (읽은 제목: {it['title_ocr'][:16]})"
        tk.Label(body, text=reason, bg=ROW_BG, fg=U.WARN, font=U.font(10)).pack(anchor="w")

    def _info_row(self, it):
        """1등이 아닌 기록: [보기] [삭제]"""
        U = self.ui
        self._record_row(it, lambda parent: [
            U.FlatButton(parent, "보기", lambda p=it["path"]: self._open_file(p)),
            U.FlatButton(parent, "삭제", lambda p=it["path"]: self._delete([p]))])

    # ------------------------------------------------------------ 등록 창
    def open_register(self, it, test=False):
        JOB_DIR.mkdir(parents=True, exist_ok=True)
        key = record_key(it)
        name = ("test_" if test else "") + hashlib.md5(key.encode()).hexdigest()[:12] + ".json"
        job = JOB_DIR / name
        old = {}
        if job.exists():
            try:
                old = json.loads(job.read_text(encoding="utf-8"))
            except Exception:
                pass
        date, tm = it["when"].split(" ")
        data = {
            "key": key, "path": it["path"], "song_id": it["song_id"], "title": it["title"],
            "button": it["button"], "lv": f"SC{it['level']}", "judge": it["judge"],
            "score": it["score"], "max_combo": it["max_combo"], "date": date, "time": tm,
            "uploaded_url": "" if test else old.get("uploaded_url", ""), "status": "open",
            "test": test,
        }
        job.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        if not test:
            self.jobs[key] = job
        # 등록 창이 이미 열려 있으면 새 창을 띄우지 않고 그 창에서 이 기록으로 바꿈
        (JOB_DIR / "active.txt").write_text(str(job), encoding="utf-8")
        if self.proc is not None and self.proc.poll() is None:
            self.app.log(f"열려 있는 등록 창에서 바꿨어요: {it['title']}")
            return
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--register", str(job)]
        else:
            cmd = [sys.executable, str(Path(__file__).with_name("app.py")), "--register", str(job)]
        try:
            flags = 0x08000000 if os.name == "nt" else 0      # 콘솔 창 안 띄움
            self.proc = subprocess.Popen(cmd, creationflags=flags)
            self.app.log(f"등록 창을 열었어요: {it['title']}")
        except Exception as e:
            self.app.log(f"등록 창을 열지 못했어요: {e}")

    def _watch_jobs(self):
        """등록 창에서 제출이 끝났는지 확인 → '제출함'으로 표시"""
        changed = False
        for key, job in list(self.jobs.items()):
            try:
                d = json.loads(job.read_text(encoding="utf-8"))
            except Exception:
                continue
            if d.get("status") == "submitted" and not d.get("test"):
                self.done[key] = {"time": time.strftime("%Y-%m-%d %H:%M"), "url": d.get("record_url", "")}
                self.jobs.pop(key)
                changed = True
                self.app.log(f"제출 완료: {d.get('title')}")
        if changed:
            save_done(self.done)
            self._render()
        self.app.root.after(1000, self._watch_jobs)
