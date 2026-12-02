"""조정 모드 배경용 '가상 레더 화면' 만들기.

게임 그림(자켓, 로고 등)은 넣지 않고, 실제 화면과 같은 위치에 회색 박스만 그립니다.
실행: python tools/make_example.py  ->  example.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import layout as L  # noqa: E402

FONTS = ["C:/Windows/Fonts/malgunbd.ttf", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]


def font(px):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default()


W, H = L.BASE_W, L.BASE_H
img = Image.new("RGB", (W, H))
d = ImageDraw.Draw(img)
# 배경: 위는 남색, 아래는 어두운 자주색 그라데이션
for y in range(H):
    t = y / H
    d.line((0, y, W, y), fill=(int(18 + 50 * t), int(18 + 4 * t), int(40 - 10 * t)))
img = img.filter(ImageFilter.GaussianBlur(2))
d = ImageDraw.Draw(img, "RGBA")

# 가운데 어두운 띠 (곡 선택 영역)와 아래 안내 띠
d.rectangle((0, 245, W, 745), fill=(8, 8, 12, 215))
d.rectangle((0, 745, W, 825), fill=(0, 0, 0, 235))
d.text((W / 2, 292), "예시 화면 — 실제 게임의 레더 / 버서스 곡 선택 화면과 같은 배치예요",
       font=font(26), fill=(235, 90, 90), anchor="mm")
d.text((W / 2, 785), "이 화면에 맞춰 박스와 패널 위치를 정하면, 게임에서도 같은 자리에 떠요",
       font=font(20), fill=(200, 200, 210), anchor="mm")

BTN = [("4B", (34, 179, 131)), ("6B", (240, 150, 42)), ("4B", (34, 179, 131)),
       ("6B", (240, 150, 42)), ("4B", (34, 179, 131))]
for i in range(L.CARD_COUNT):
    x = L.card_x(i)
    # 팩 / 제목 자리
    d.text((x, 345), "PACK", font=font(15), fill=(120, 120, 130))
    d.text((x, 364), f"Song Title {i + 1}", font=font(20), fill=(235, 235, 240))
    # 자켓 자리
    d.rectangle((x, 404, x + L.JACKET_W, 617), fill=(62, 62, 74), outline=(150, 150, 165), width=2)
    d.text((x + L.JACKET_W / 2, 500), "JACKET", font=font(18), fill=(150, 150, 165), anchor="mm")
    # 버튼 / 난이도 띠
    name, col = BTN[i]
    d.rectangle((x, 585, x + L.JACKET_W, 617), fill=col + (255,))
    d.text((x + 10, 601), name, font=font(22), fill=(255, 255, 255), anchor="lm")
    d.rectangle((x + 92, 592, x + 170, 611), fill=(20, 20, 26), outline=(224, 66, 140), width=2)
    d.text((x + 131, 601), "SC", font=font(13), fill=(224, 66, 140), anchor="mm")
    # 레벨 별 자리
    for k in range(10):
        cx = x + 9 + k * 18
        d.ellipse((cx - 6, 636, cx + 6, 648), fill=(224, 66, 140) if k < 8 else (60, 60, 70))
    for k in range(5):
        cx = x + 9 + k * 18
        d.ellipse((cx - 6, 656, cx + 6, 668), fill=(60, 60, 70))
    # RATE 자리
    d.rectangle((x, 685, x + 56, 705), fill=(190, 140, 30))
    d.text((x + 28, 695), "RATE", font=font(13), fill=(255, 255, 255), anchor="mm")
    d.text((x + 64, 695), "100.00%", font=font(18), fill=(235, 235, 240), anchor="lm")

img.save(ROOT / "example.png")
print("saved", ROOT / "example.png")
