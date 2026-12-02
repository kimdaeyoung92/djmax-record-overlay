"""레더/버서스 곡 선택 화면의 위치 정보.

모든 좌표는 1920x1080 기준 픽셀이고, 다른 16:9 해상도(2560x1440, 4K 등)는
캡처 화면을 1920x1080으로 줄여서 같은 좌표를 그대로 씁니다.
"""

BASE_W, BASE_H = 1920, 1080

CARD_COUNT = 5
CARD_X0 = 229          # 첫 번째 카드 자켓 왼쪽 x
CARD_STEP = 320        # 카드 간격
JACKET_W = 182

# 카드 x 기준 상대 좌표 (x1, y1, x2, y2)
TITLE_BOX = (-4, 330, 300, 400)     # 팩 이름 + 곡 제목(최대 2줄)
BUTTON_BOX = (2, 588, 50, 614)      # "4B" 글자
LABEL_BOX = (97, 595, 163, 608)     # 난이도 라벨(SC 등) 안쪽
STAR_ROW1 = (0, 633, 186, 651)      # 별 10개 줄
STAR_ROW2 = (0, 653, 186, 671)      # 별 5개 줄 (레벨 11~15)

# 카드 밑 박스 기본 위쪽 y (1920x1080 기준). 박스 크기·모양은 render.py
OVERLAY_TOP = 712

# 오른쪽 고정 패널
PANEL_W = 470
PANEL_MARGIN = 16


def card_x(i: int) -> int:
    return CARD_X0 + CARD_STEP * i


def box(i: int, rel):
    x = card_x(i)
    return (x + rel[0], rel[1], x + rel[2], rel[3])
