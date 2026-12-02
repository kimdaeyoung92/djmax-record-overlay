"""스크린샷 파일로 테스트: 오버레이(카드 밑 박스)와 오른쪽 패널을 그려서 저장.

사용법:  python preview.py 스크린샷.png
  -> preview_overlay.png (단축키 직후 화면), preview_panel.png (기록이 사라진 뒤 패널 화면)
  settings.json의 정렬/위치/크기 설정을 그대로 반영합니다.
"""
import sys
import time
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

import archive
import layout as L
import render
import settings
from core import analyze, summary

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
]


@lru_cache(maxsize=128)
def _font_px(px):
    for f in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default()


@lru_cache(maxsize=32)
def _icon(px):
    try:
        return Image.open(settings.icon_path()).convert("RGBA").resize((px, px), Image.LANCZOS)
    except Exception:
        return None


def _font(size):
    return _font_px(max(6, round(size)))


def draw_ops(img: Image.Image, ops, ox=0, oy=0, alpha=250):
    d = ImageDraw.Draw(img, "RGBA")
    measure = lambda t, s: d.textlength(t, font=_font(s))
    rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    for op in ops:
        t = op["t"]
        if t == "rect":
            d.rectangle((op["x1"] + ox, op["y1"] + oy, op["x2"] + ox, op["y2"] + oy),
                        fill=rgb(op["fill"]) + (alpha,),
                        outline=rgb(op["outline"]) if op["w"] >= 0.5 else None,
                        width=max(1, round(op["w"])))
        elif t == "rrect":
            d.rounded_rectangle((op["x1"] + ox, op["y1"] + oy, op["x2"] + ox, op["y2"] + oy),
                                radius=max(1, round(op["r"])), fill=rgb(op["fill"]) + (255,),
                                outline=rgb(op["outline"]) if op["w"] >= 0.5 else None,
                                width=max(1, round(op["w"])) if op["w"] >= 0.5 else 0)
        elif t == "line":
            d.line((op["x1"] + ox, op["y1"] + oy, op["x2"] + ox, op["y2"] + oy),
                   fill=rgb(op["color"]), width=max(1, round(op["w"])))
        elif t == "rich":
            items, size, total = render.layout_rich(op, measure)
            x0 = op["x"] + ox - (total / 2 if op.get("align") == "center" else 0)
            y0 = op["y"] + oy + (op["size"] - size) * 0.6
            for kind, val, col, dxx in items:
                if kind == "icon":
                    ic = _icon(round(size * 1.2))
                    if ic:
                        img.paste(ic, (round(x0 + dxx), round(y0 + size * 0.08)), ic)
                else:
                    d.text((x0 + dxx, y0), val, font=_font(size), fill=rgb(col))
        else:
            text, size = render.fit(op["text"], op["size"], op.get("maxw"), measure,
                                    op.get("shrink", True))
            dy = (op["size"] - size) * 0.6
            x = op["x"] + ox - (measure(text, size) / 2 if op.get("center") else 0)
            d.text((x, op["y"] + oy + dy), text, font=_font(size), fill=rgb(op["color"]))
    return img


def card_params():
    off = settings.get("card_offset") or [0, 0]
    return dict(align=settings.get("card_align"), scale=float(settings.get("card_scale")),
                dx=off[0], dy=off[1])


if __name__ == "__main__":
    settings.load()
    src = Image.open(sys.argv[1])
    data = archive.load()
    t = time.time()
    res = analyze(src, data)
    print(f"분석 {time.time() - t:.2f}초")
    for r in res:
        print(summary(r), "| HARD", r["hard"], "| MAX", r["max"])
    base = src.convert("RGB").resize((L.BASE_W, L.BASE_H))
    me = settings.get("my_id")
    draw_ops(base.copy(), render.overlay_ops(res, my_id=me, **card_params())).save("preview_overlay.png")
    ps = float(settings.get("panel_scale"))
    ops, w, h = render.panel_ops(res, scale=ps, my_id=me)
    px, py = settings.get("panel_pos") or render.panel_default_pos(w, h)
    draw_ops(base.copy(), ops, px, py, alpha=240).save("preview_panel.png")
    print("저장: preview_overlay.png, preview_panel.png")
