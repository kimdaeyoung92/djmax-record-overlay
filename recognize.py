"""캡처한 화면에서 카드 5장의 곡 정보(제목, 버튼, 난이도, 레벨)를 읽습니다."""
from __future__ import annotations

import colorsys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict

import os
import shutil

import numpy as np
import pytesseract
from PIL import Image, ImageOps

import layout as L
from paths import BUNDLED_TESSERACT

TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    os.path.expandvars(r"%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe"),
]

OCR_LANG = "eng"


def setup_tesseract(path: str = "") -> tuple[bool, str]:
    """Tesseract 경로 설정. (성공 여부, 설명) 반환. path가 비면 자동으로 찾음."""
    global OCR_LANG
    cands = [path] if path else []
    if BUNDLED_TESSERACT.exists():               # exe 안에 넣은 Tesseract 우선
        cands.insert(0, str(BUNDLED_TESSERACT))
    which = shutil.which("tesseract")
    cands += TESSERACT_CANDIDATES + ([which] if which else [])
    for c in cands:
        if c and os.path.isfile(c):
            pytesseract.pytesseract.tesseract_cmd = c
            tessdata = os.path.join(os.path.dirname(c), "tessdata")
            if os.path.isdir(tessdata):
                os.environ["TESSDATA_PREFIX"] = tessdata
            try:
                have = set(pytesseract.get_languages(config=""))
            except Exception:
                continue
            langs = [l for l in ("eng", "kor", "jpn") if l in have]
            OCR_LANG = "+".join(langs) or "eng"
            missing = [n for l, n in (("kor", "한국어"), ("jpn", "일본어")) if l not in have]
            msg = "정상" + (f" ({', '.join(missing)} 데이터 없음)" if missing else "")
            return True, msg
    return False, "Tesseract를 찾을 수 없음"


@dataclass
class Card:
    index: int
    title: str          # OCR로 읽은 제목 (잘린 경우 "..." 포함)
    pack: str           # 제목 위 회색 글씨 (수록 팩/앨범), 못 읽으면 ""
    button: str         # "4B" 등, 못 읽으면 ""
    difficulty: str     # "SC" 또는 "NM/HD/MX"(대략) 또는 ""
    level: int          # 켜진 별 개수

    def to_dict(self):
        return asdict(self)


def normalize_screen(img: Image.Image) -> Image.Image:
    """어떤 16:9 해상도든 1920x1080으로 맞춤."""
    img = img.convert("RGB")
    if img.size != (L.BASE_W, L.BASE_H):
        img = img.resize((L.BASE_W, L.BASE_H), Image.LANCZOS)
    return img


def _white_text(crop: Image.Image, thresh: int, scale: int = 3) -> Image.Image:
    """밝은 글자만 남기고 흰 바탕 검은 글씨로 바꿈 (회색 팩 이름은 제거됨)."""
    g = crop.convert("L").resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    g = g.point(lambda v: 0 if v >= thresh else 255)
    return ImageOps.expand(g, border=20, fill=255)


def _ocr_title(img: Image.Image, i: int) -> str:
    crop = img.crop(L.box(i, L.TITLE_BOX))
    txt = pytesseract.image_to_string(
        _white_text(crop, 170), lang=OCR_LANG, config="--psm 6")
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    return " ".join(lines)


def _ocr_pack(img: Image.Image, i: int) -> str:
    """제목 위 회색 팩 이름만 골라 읽기 (흰 제목 줄 위쪽만 사용)"""
    crop = img.crop(L.box(i, L.TITLE_BOX))
    a = np.asarray(crop).astype(int)
    v, sat = a.max(2), a.max(2) - a.min(2)
    white_rows = np.where((v > 200).sum(1) > 3)[0]
    if not len(white_rows) or white_rows.min() < 8:
        return ""
    top = white_rows.min() - 1
    mask = ((v > 75) & (v < 150) & (sat < 40))[:top]
    if mask.sum() < 15:
        return ""
    g = Image.fromarray(np.where(mask, 0, 255).astype("uint8"))
    g = ImageOps.expand(g.resize((g.width * 3, g.height * 3), Image.LANCZOS), border=20, fill=255)
    txt = pytesseract.image_to_string(g, lang="eng", config="--psm 7")
    return " ".join(txt.split())


def _ocr_buttons(img: Image.Image) -> list[str]:
    """버튼 글자 5개를 한 장으로 이어붙여 OCR 한 번에 처리 (속도용)."""
    crops = [img.crop(L.box(i, L.BUTTON_BOX)) for i in range(L.CARD_COUNT)]
    w, h = crops[0].size
    gap = 40
    strip = Image.new("RGB", (w * len(crops) + gap * (len(crops) + 1), h), (0, 0, 0))
    for k, c in enumerate(crops):
        strip.paste(c, (gap + k * (w + gap), 0))
    txt = pytesseract.image_to_string(
        _white_text(strip, 200, scale=4), config="--psm 7 -c tessedit_char_whitelist=4568B ")
    tokens = [t for t in txt.replace("\n", " ").split() if t]
    out = []
    for t in tokens:
        d = next((ch for ch in t if ch in "4568"), "")
        out.append(f"{d}B" if d else "")
    if len(out) != L.CARD_COUNT:          # 한 번에 안 되면 하나씩 다시
        out = []
        for c in crops:
            t = pytesseract.image_to_string(
                _white_text(c, 200, scale=4), config="--psm 7 -c tessedit_char_whitelist=4568B").strip()
            d = next((ch for ch in t if ch in "4568"), "")
            out.append(f"{d}B" if d else "")
    return out


def _difficulty(img: Image.Image, i: int) -> str:
    a = np.asarray(img.crop(L.box(i, L.LABEL_BOX))).reshape(-1, 3).astype(int)
    sat = a[(a.max(1) - a.min(1)) > 80]
    if len(sat) < 20:
        return ""
    hues = [colorsys.rgb_to_hsv(*(p / 255))[0] * 360 for p in sat]
    h = float(np.median(hues))
    if 280 <= h <= 345:
        return "SC"
    if h > 345 or h < 15:
        return "MX"
    if h < 40:
        return "HD"
    return "NM"


def _count_stars(img: Image.Image, i: int, rel) -> int:
    a = np.asarray(img.crop(L.box(i, rel))).astype(int)
    lit = ((a.max(2) - a.min(2)) > 90) & (a.max(2) > 150)
    cols = lit.sum(0) >= 2
    runs, run = 0, 0
    for c in list(cols) + [False]:
        if c:
            run += 1
        else:
            if run >= 4:
                runs += 1
            run = 0
    return runs


def recognize(screen: Image.Image) -> list[Card]:
    img = normalize_screen(screen)
    with ThreadPoolExecutor(max_workers=8) as ex:
        f_titles = [ex.submit(_ocr_title, img, i) for i in range(L.CARD_COUNT)]
        f_packs = [ex.submit(_ocr_pack, img, i) for i in range(L.CARD_COUNT)]
        f_btn = ex.submit(_ocr_buttons, img)
        titles = [f.result() for f in f_titles]
        packs = [f.result() for f in f_packs]
        buttons = f_btn.result()
    cards = []
    for i in range(L.CARD_COUNT):
        level = _count_stars(img, i, L.STAR_ROW1) + _count_stars(img, i, L.STAR_ROW2)
        cards.append(Card(i, titles[i], packs[i], buttons[i], _difficulty(img, i), level))
    return cards


if __name__ == "__main__":
    import sys, time
    print(setup_tesseract())
    im = Image.open(sys.argv[1])
    t = time.time()
    for c in recognize(im):
        print(c)
    print(f"{time.time() - t:.2f}s")
