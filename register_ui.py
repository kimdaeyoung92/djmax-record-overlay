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
        self.proc = None                     # 열려 있는 등록 창 (하나만 씀)
        U = ui
        top = tk.Frame(parent, bg=U.CARD)
        top.pack(fill="x")
        U.FlatButton(top, "폴더 고르기", self.pick_folder).pack(side="right")
        U.FlatButton(top, "사진 고르기", self.pick_files, primary=True).pack(side="right", padx=(0, 6))
        self.status = tk.Label(top, text="스크린샷을 고르면 1등을 갱신한\n기록만 골라서 보여줘요.",
                               bg=U.CARD, fg=U.SUB, font=U.font(9), justify="left", anchor="w")
        self.status.pack(side="left", fill="x")

        # 테스트 모드: 1등이 아니어도 목록에 보여주고, 등록 창에서 업로드·제출을 막음
        self.test_var = tk.BooleanVar(value=False)
        tk.Checkbutton(parent, text="테스트 모드 (1등 아니어도 표시 · 사진 업로드와 제출은 막음)",
                       variable=self.test_var, bg=U.CARD, fg=U.SUB, selectcolor=U.CARD_HI,
                       activebackground=U.CARD, activeforeground=U.TEXT, font=U.font(8),
                       anchor="w", command=self._render).pack(fill="x", pady=(6, 0))

        # 목록 (스크롤)
        box = tk.Frame(parent, bg=U.CARD)
        box.pack(fill="both", expand=True, pady=(8, 0))
        self.canvas = tk.Canvas(box, bg=U.CARD, highlightthickness=0, height=270, width=380)
        sb = tk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.list = tk.Frame(self.canvas, bg=U.CARD)
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.list, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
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
            self.app.events.put(("reg_done", [s.to_dict() for s in best], stat))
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
            head = "[테스트] 인식된 기록" if self.test_var.get() else "1등 갱신"
            self.status.config(text=f"{st['total']}장 중 {head} {len(self.items)}건\n"
                                    f"1등 아님 {st['not_top']} · 인식 못함 {st['fail']}")
            self._render()
        elif kind == "reg_error":
            self.busy = False
            self.status.config(text=f"분석 실패: {ev[1][:60]}")

    # ------------------------------------------------------------ 목록
    def _render(self):
        U = self.ui
        for w in self.list.winfo_children():
            w.destroy()
        if not self.items:
            tk.Label(self.list, text="레더/버서스 결과 화면 스크린샷만 인식해요.\n"
                                     "등록은 사이트 화면에서 직접 [다음]을 눌러 제출해요.",
                     bg=U.CARD, fg=U.SUB, font=U.font(9), justify="left").pack(anchor="w", pady=6)
            return
        for it in self.items:
            self._row(it)

    def _row(self, it):
        U = self.ui
        key = record_key(it)
        fr = tk.Frame(self.list, bg=U.CARD_HI, padx=8, pady=6)
        fr.pack(fill="x", pady=3)
        tk.Frame(fr, bg=BTN_COLOR.get(it["button"], U.SUB), width=4).pack(side="left", fill="y", padx=(0, 8))
        body = tk.Frame(fr, bg=U.CARD_HI)
        body.pack(side="left", fill="x", expand=True)
        title = it["title"] if len(it["title"]) <= 18 else it["title"][:18] + "..."
        judge = "HARD" if it["judge"] == "hard" else "MAX"
        line1 = tk.Frame(body, bg=U.CARD_HI)
        line1.pack(anchor="w")
        tk.Label(line1, text=f"{it['button']} SC{it['level']}", bg=U.CARD_HI,
                 fg=BTN_COLOR.get(it["button"], U.TEXT), font=U.font(9, True)).pack(side="left")
        tk.Label(line1, text=f"  {title}", bg=U.CARD_HI, fg=U.TEXT, font=U.font(9, True)).pack(side="left")
        tk.Label(line1, text=f"  {judge}", bg=U.CARD_HI,
                 fg="#ff6a3d" if judge == "HARD" else "#ffd24a", font=U.font(9, True)).pack(side="left")
        old = f"{it['top_rate']} ({int(it['top_score']):,})" if it["top_score"] else "기록 없음"
        if not it.get("is_new_top"):
            old += " (1등 아님)"
        mine = f"{(it['score'] // 100) / 100:.2f}% ({it['score']:,})"
        mc = " MC" if it["max_combo"] else ""
        tk.Label(body, text=f"1등 {old}  →  내 {mine}{mc}", bg=U.CARD_HI, fg=U.SUB,
                 font=U.font(8)).pack(anchor="w")
        if not it["score_checked"]:
            tk.Label(body, text="⚠ 점수를 정확도로 검증 못 했어요. 등록 화면에서 확인해주세요.",
                     bg=U.CARD_HI, fg=U.WARN, font=U.font(8)).pack(anchor="w")
        test = bool(self.test_var.get())
        if key in self.done and not test:
            tk.Label(fr, text="제출함 ✓", bg=U.CARD_HI, fg=U.OK, font=U.font(9, True)).pack(side="right")
        else:
            U.FlatButton(fr, "테스트" if test else "등록하기",
                         lambda i=it, t=test: self.open_register(i, t), primary=not test).pack(side="right")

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
