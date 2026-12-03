"""기록 스크린샷 인식 (레더/버서스 라운드 결과 화면, 왼쪽 결과 패널).

읽는 것: 곡 제목, 버튼, 레벨(별), 판정 모드, 내 정확도, BREAK(0이면 맥스 콤보),
         SCORE LEAD(점수 차), 상대 점수 → 내 점수 = 상대 점수 ± 점수 차 (정확도로 검증)
숫자 글꼴은 hard-archive 기록 스크린샷 200장으로 학습한 모델(models/)을 씀.
"""
from __future__ import annotations

import datetime
import os
import re
from dataclasses import dataclass, field, asdict

import numpy as np
import pytesseract
from PIL import Image, ImageOps

import archive
import recognize                      # OCR 언어 설정(OCR_LANG) 공유
from paths import RES_DIR
from rec_digits import DigitReader, glyph, mask_color, rate_boxes, segment

W, H = 1600, 900
HEADER = (68, 84, 432, 132)            # 'ROUND N' 빨간 머리띠 (1600x900 기준)
REG = {                                # 1600x900 기준 좌표
    "title":  (150, 136, 432, 164),
    "stars":  (150, 188, 432, 200),
    "button": (72, 218, 150, 247),
    "lead":   (175, 390, 330, 450),
    "judge":  (180, 552, 335, 580),
    "rate":   (90, 642, 215, 680),
    "brk":    (100, 702, 200, 738),
    "oscore": (1335, 522, 1480, 570),
}
MODEL_DIR = RES_DIR / "models"


def rate_of(score: int) -> float:
    """사이트와 같은 계산: 점수 / 10000, 소수 둘째 자리 버림"""
    return (score // 100) / 100


# ---------------------------------------------------------------- 그림 처리
def _mask_yellow(c):
    a = np.asarray(c.convert("RGB")).astype(int)
    return (a[:, :, 0] > 150) & (a[:, :, 1] > 110) & (a[:, :, 2] < 130)


def _mask_red(c):
    a = np.asarray(c.convert("RGB")).astype(int)
    return (a[:, :, 0] > 110) & (a[:, :, 0] - a[:, :, 1] > 40)


def _bw(c, thr, scale=3):
    g = np.asarray(c.convert("L").resize((c.width * scale, c.height * scale), Image.LANCZOS)).astype(int)
    return ImageOps.expand(Image.fromarray(np.where(g > thr, 0, 255).astype("uint8")), 20, fill=255)


def _count_stars(c):
    a = np.asarray(c.convert("RGB")).astype(int)
    lit = ((a.max(2) - a.min(2)) > 90) & (a.max(2) > 140)
    cols = lit.sum(0) >= 2
    runs = run = 0
    for v in list(cols) + [False]:
        if v:
            run += 1
        else:
            if run >= 3:
                runs += 1
            run = 0
    return runs


def _lead_sign(c):
    """SCORE LEAD 숫자 색: 파랑 = 내가 앞섬(+), 주황 = 상대가 앞섬(-)"""
    a = np.asarray(c.convert("RGB")).astype(int)
    m = (a.max(2) - a.min(2)) > 140
    if m.sum() < 20:
        return 0
    px = a[m]
    return 1 if (px[:, 2] > px[:, 0]).mean() > 0.5 else -1


def to_16_9(img: Image.Image) -> Image.Image:
    """16:9가 아니면 가운데 16:9 부분만 (위아래/양옆 검은 띠 제거) 후 1600x900"""
    img = img.convert("RGB")
    w, h = img.size
    if abs(w / h - 16 / 9) > 0.01:
        if w / h > 16 / 9:
            nw = round(h * 16 / 9)
            img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = round(w * 9 / 16)
            img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return img.resize((W, H), Image.LANCZOS)


def shot_datetime(path: str) -> datetime.datetime:
    """달성 날짜·시간: 스팀 스크린샷 이름(960170_YYYYMMDDHHMMSS) → 'YYYYMMDDHHMMSS' 이름 → 파일 수정 시각"""
    name = os.path.basename(path)
    for pat in (r"^960170_(\d{14})", r"^(20\d{12})"):
        m = re.match(pat, name)
        if m:
            try:
                return datetime.datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
            except ValueError:
                pass
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


# ---------------------------------------------------------------- 결과
PERFECT_SCORE = 1_000_000          # 정확도 100% = 퍼펙트 플레이


@dataclass
class Shot:
    path: str
    ok: bool = False                 # 인식 가능한 화면인지 (레더 결과 화면)
    title_ocr: str = ""
    button: str = ""
    level: int = 0
    judge: str = ""                  # hard / max
    rate: float | None = None
    max_combo: bool = False
    score: int | None = None
    score_checked: bool = False      # 정확도로 검증됨
    song_id: str = ""
    title: str = ""                  # 사이트 곡 제목
    when: str = ""                   # "YYYY-MM-DD HH:MM:SS"
    top_score: int | None = None     # 현재 1등 점수 (없으면 None)
    top_rate: str = ""
    top_player: str = ""
    is_new_top: bool = False         # 1등 갱신 후보
    problem: str = ""                # 문제 있으면 이유

    def to_dict(self):
        return asdict(self)


class RecordScanner:
    def __init__(self):
        self.lead = DigitReader.load(str(MODEL_DIR / "lead_digits.npz"))
        self.rate = DigitReader.load(str(MODEL_DIR / "rate_digits.npz"))
        self.zero = np.load(str(MODEL_DIR / "zero_glyph.npy"))

    def _read_rate(self, m):
        rb = rate_boxes(m)
        if not rb:
            return None
        boxes, ni = rb
        s = "".join(min(((np.abs(glyph(m, b) - v).mean(), k) for k, v in self.rate.mean.items()))[1]
                    for b in boxes)
        try:
            return float(s[:ni] + "." + s[ni:])
        except ValueError:
            return None

    @staticmethod
    def is_result_screen(im) -> bool:
        a = np.asarray(im.crop(HEADER)).astype(int)
        red = (a[:, :, 0] > 180) & (a[:, :, 1] < 90) & (a[:, :, 2] < 110)
        return red.mean() > 0.5

    def scan(self, path: str, data: dict) -> Shot:
        s = Shot(path=path)
        try:
            s.when = shot_datetime(path).strftime("%Y-%m-%d %H:%M:%S")
            im = to_16_9(Image.open(path))
        except Exception as e:
            s.problem = f"사진을 열 수 없음 ({e})"
            return s
        if not self.is_result_screen(im):
            s.problem = "레더/버서스 결과 화면이 아님"
            return s
        s.ok = True
        cr = {k: im.crop(v) for k, v in REG.items()}
        s.title_ocr = " ".join(pytesseract.image_to_string(
            _bw(cr["title"], 150), lang=recognize.OCR_LANG, config="--psm 6").split())
        b = pytesseract.image_to_string(_bw(cr["button"], 170),
                                        config="--psm 7 -c tessedit_char_whitelist=4568B")
        s.button = next((f"{ch}B" for ch in b if ch in "4568"), "")
        s.level = _count_stars(cr["stars"])
        j = pytesseract.image_to_string(_bw(cr["judge"], 170),
                                        config="--psm 7 -c tessedit_char_whitelist=HARDMXJUGENT")
        s.judge = "hard" if j.strip().startswith("H") else ("max" if j.strip().startswith("M") else "")
        s.rate = self._read_rate(_mask_yellow(cr["rate"]))
        m = _mask_red(cr["brk"])
        sg = segment(m)
        s.max_combo = len(sg) == 1 and float(np.abs(glyph(m, sg[0]) - self.zero).mean()) < 0.27
        lead_txt, _ = self.lead.read(mask_color(cr["lead"]))
        lead = int(lead_txt) if lead_txt.isdigit() else None
        sign = _lead_sign(cr["lead"])
        o = pytesseract.image_to_string(_bw(cr["oscore"], 170),
                                        config="--psm 7 -c tessedit_char_whitelist=0123456789").strip()
        oscore = int(o) if o.isdigit() else None
        # 점수: 상대 점수 ± 점수 차. 정확도와 맞는 쪽을 고름 (안 되면 글자 색으로)
        if oscore is not None and lead is not None:
            if s.rate is not None:
                c = [v for v in {oscore + lead, oscore - lead}
                     if 0 <= v <= 1_000_000 and abs(rate_of(v) - s.rate) < 0.001]
                if len(c) == 1:
                    s.score, s.score_checked = c[0], True
            if s.score is None and sign:
                v = oscore + sign * lead
                if 0 <= v <= 1_000_000:
                    s.score = v
        if s.score is None:
            s.problem = "점수를 읽지 못함"
        # 곡 찾기 (버튼 + 제목 + 레벨)
        if s.button and s.title_ocr:
            card = type("C", (), {"title": s.title_ocr, "pack": "", "button": s.button,
                                  "difficulty": "SC", "level": s.level})()
            entry = archive.match(card, data)
            if entry:
                s.song_id, s.title, s.level = entry.get("song_id", ""), entry["title"], entry["level"]
                if s.judge in ("hard", "max"):
                    top = entry.get(s.judge) or {}
                    if top.get("score"):
                        s.top_score = int(top["score"])
                    s.top_rate, s.top_player = top.get("rate", ""), top.get("player", "")
        if not s.title and not s.problem:
            s.problem = "곡을 찾지 못함"
        if not s.judge and not s.problem:
            s.problem = "판정 모드를 읽지 못함"
        # 1등보다 높으면 갱신. 퍼펙트(1,000,000)는 더 올릴 수 없으니 1등도 퍼펙트면 같은 점수여도 등록 대상
        s.is_new_top = (not s.problem and s.score is not None
                        and (s.top_score is None or s.score > s.top_score
                             or s.score == s.top_score == PERFECT_SCORE))
        return s


def best_per_pattern(shots: list[Shot], only_new: bool = True) -> list[Shot]:
    """같은 곡·버튼·판정 사진이 여러 장이면 점수가 제일 높은 것만.
    only_new=False (테스트 모드): 1등이 아니어도 인식된 기록은 전부"""
    best: dict[tuple, Shot] = {}
    for s in shots:
        if only_new and not s.is_new_top:
            continue
        if not only_new and (s.problem or s.score is None):
            continue
        k = (s.song_id, s.button, s.level, s.judge)
        if k not in best or (s.score or 0) > (best[k].score or 0):
            best[k] = s
    return sorted(best.values(), key=lambda x: (x.button, -x.level, x.title))
