"""오버레이 박스 / 오른쪽 패널의 '그릴 내용'을 정의 (좌표는 1920x1080 기준 px).

앱(tkinter)과 미리보기(PIL)가 이 목록을 그대로 그리기 때문에 둘의 모양이 같습니다.
op 형식:
  {"t": "rect", "x1", "y1", "x2", "y2", "fill", "outline", "w"}
  {"t": "rrect", "x1", "y1", "x2", "y2", "r", "fill", "outline", "w"}   모서리 둥근 사각형
  {"t": "line", "x1", "y1", "x2", "y2", "color", "w"}
  {"t": "text", "x", "y", "text", "size", "color", "maxw", "shrink", "center"}
  {"t": "rich", "x", "y", "size", "segs": [(글자, 색) 또는 ICON, ...], "align": "left"/"center", "maxw"}
      여러 색 글자 + 내 아이콘을 한 줄로. 배치는 layout_rich()가 계산
"""
import layout as L

# ---------------------------------------------------------------- 색
COL_HARD = "#ff6a3d"
COL_MAX = "#ffd24a"
COL_BADGE = {"MAX COMBO": "#7fd4ff",      # 하늘색
             "PERFECT PLAY": "#c9a8ff"}   # 연한 보라색
BADGE_SHORT = {"MAX COMBO": "MC", "PERFECT PLAY": "PP"}
COL_BUTTON = {"4B": "#22b383", "5B": "#3d9be9", "6B": "#f0962a", "8B": "#9b5cf0"}
COL_TEXT = "#ffffff"
COL_SUB = "#a0a0ae"
COL_BOX = "#0b0b11"            # 바깥 배경 (박스·패널 공통)
COL_EDGE = "#6e6e82"
COL_ACCENT = "#e0428c"

JUDGES = (("HARD", COL_HARD, "hard"), ("MAX", COL_MAX, "max"))
MIN_SIZE = 9
TITLE_CHARS = 16            # 패널에서 곡 제목 최대 글자 수 (넘으면 ...)


ICON = ("@icon", None)       # rich 글자 안에 들어가는 내 아이콘 자리


def is_me(name, my_id):
    return bool(my_id) and bool(name) and name.strip().lower() == my_id.strip().lower()


def layout_rich(op, measure):
    """rich op 배치 계산 -> (조각 목록[(종류, 값, 색, x위치)], 글자 크기, 전체 폭)
    maxw를 넘으면 글자 크기를 줄임. 아이콘은 글자 크기의 1.2배 정사각형"""
    size = op["size"]
    while True:
        items, x = [], 0.0
        segs = op["segs"]
        for n, seg in enumerate(segs):
            if seg == ICON:
                if n > 0:
                    x += size * 0.3                  # 앞 글자와 간격
                items.append(("icon", None, None, x))
                x += size * 1.2
                if n < len(segs) - 1:
                    x += size * 0.3                  # 뒤 글자와 간격
            else:
                text, col = seg
                items.append(("text", text, col, x))
                x += measure(text, size)
        if not op.get("maxw") or x <= op["maxw"] or size <= MIN_SIZE:
            return items, size, x
        size -= 1


def rate_color(rec):
    """정확도 글자 색: MAX COMBO 하늘색, PERFECT PLAY 연한 보라색, 그 외 흰색"""
    return COL_BADGE.get(rec.get("badge", ""), COL_TEXT)


def short_title(t, n=TITLE_CHARS):
    t = (t or "?").strip()
    return t if len(t) <= n else t[:n].rstrip(" -(~") + "..."


def fit(text, size, maxw, measure, shrink=True):
    """maxw 안에 들어가게 글자 크기를 줄이고, 그래도 넘치면 뒤를 …로 자름."""
    if not maxw or not text:
        return text, size
    while shrink and size > MIN_SIZE and measure(text, size) > maxw:
        size -= 1
    if measure(text, size) > maxw:
        while len(text) > 1 and measure(text + "…", size) > maxw:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, size


class _Pen:
    """박스 안쪽 좌표(배율 1 기준)를 화면 기준 좌표로 바꿔서 op을 쌓음"""

    def __init__(self, ops, ox, oy, k):
        self.ops, self.ox, self.oy, self.k = ops, ox, oy, k

    def X(self, v):
        return self.ox + v * self.k

    def Y(self, v):
        return self.oy + v * self.k

    def rect(self, x1, y1, x2, y2, fill, outline, w=2):
        self.ops.append({"t": "rect", "x1": self.X(x1), "y1": self.Y(y1), "x2": self.X(x2),
                         "y2": self.Y(y2), "fill": fill, "outline": outline, "w": w * self.k})

    def rrect(self, x1, y1, x2, y2, r, fill, outline=None, w=0):
        self.ops.append({"t": "rrect", "x1": self.X(x1), "y1": self.Y(y1), "x2": self.X(x2),
                         "y2": self.Y(y2), "r": r * self.k, "fill": fill,
                         "outline": outline or fill, "w": w * self.k})

    def line(self, x1, y1, x2, y2, color, w=1):
        self.ops.append({"t": "line", "x1": self.X(x1), "y1": self.Y(y1), "x2": self.X(x2),
                         "y2": self.Y(y2), "color": color, "w": w * self.k})

    def text(self, x, y, text, size, color, maxw=None, shrink=True, center=False):
        self.ops.append({"t": "text", "x": self.X(x), "y": self.Y(y), "text": text,
                         "size": size * self.k, "color": color,
                         "maxw": maxw * self.k if maxw else None, "shrink": shrink, "center": center})

    def rich(self, x, y, size, segs, align="center", maxw=None):
        self.ops.append({"t": "rich", "x": self.X(x), "y": self.Y(y), "size": size * self.k,
                         "segs": segs, "align": align, "maxw": maxw * self.k if maxw else None})

    def player(self, x, y, size, name, color, maxw, my_id, prefix=""):
        """플레이어 이름. 내 아이디면 이름 뒤에 내 아이콘"""
        segs = [(prefix, color)] if prefix else []
        segs.append((name, color))
        if is_me(name, my_id):
            segs.append(ICON)                    # 내 아이디면 이름 뒤에 내 아이콘
        self.rich(x, y, size, segs, align="left", maxw=maxw)

    def grip(self, w, h):
        """오른쪽 아래 크기 조정 손잡이"""
        for i in range(3):
            o = 7 + i * 7
            self.line(w - 5 - o, h - 5, w - 5, h - 5 - o, COL_ACCENT, 2)


# ---------------------------------------------------------------- 예시 데이터 (조정 모드)
def demo_results():
    """조정 모드에서 보여줄 가짜 기록 (실제 아이디·기록은 안 씀, 플레이어는 전부 'player')"""
    rec = lambda r, b, s, p: {"rate": r, "badge": b, "score": s, "player": p}
    none = {"rate": "--", "badge": "", "score": "", "player": ""}
    out = []
    for i, (btn, lv, t) in enumerate((("4B", 8, "Example Song Title One"), ("6B", 9, "Example Two"),
                                       ("4B", 9, "Example Song Three"), ("6B", 9, "Example Four"),
                                       ("4B", 10, "Example Five"))):
        out.append({"card": {"button": btn}, "level": lv, "title": t, "note": "",
                    "hard": rec("99.98%", "MAX COMBO" if i % 2 else "PERFECT PLAY",
                                "999874", "player"),
                    "max": rec("98.21%", "MAX COMBO", "982157", "player") if i != 1 else none})
    return out


# ---------------------------------------------------------------- 카드 밑 박스
BOX_W, BOX_H = 310, 206
SEC_H, SEC_GAP, PAD_TOP = 89, 10, 8      # 기록 칸 높이, HARD-MAX 칸 사이 간격, 위 여백
COL_SECTION = "#16161f"                  # 기록 칸 배경 (패널 곡 칸과 같은 색)
COL_DIVIDER = "#2a2a34"
BOX_SCALE_MIN, BOX_SCALE_MAX = 0.6, 1.0  # 1.0보다 크면 옆 박스와 겹침


def card_box(i, align="right", scale=1.0, dx=0.0, dy=0.0):
    """i번째 카드 밑 박스 (x1, y1, x2, y2) — 1080 기준
    align: "right"  = 자켓 왼쪽 끝에서 시작해 오른쪽으로 펼쳐짐 (처음 버전 위치)
           "center" = 자켓 가운데
           "left"   = 자켓 오른쪽 끝에서 왼쪽으로 펼쳐짐
           "free"   = 자유 배치: 5개가 한 묶음으로 dx, dy만큼 옮겨진 자리 (간격도 크기에 맞춰 줄어듦)"""
    w, h = BOX_W * scale, BOX_H * scale
    jx = L.card_x(i)
    if align == "free":
        x1 = L.card_x(0) - 12 + i * L.CARD_STEP * scale
    elif align == "center":
        x1 = jx + L.JACKET_W / 2 - w / 2
    elif align == "left":
        x1 = jx + L.JACKET_W + 12 - w
    else:
        x1 = jx - 12
    y1 = L.OVERLAY_TOP
    return x1 + dx, y1 + dy, x1 + dx + w, y1 + dy + h


def to_free(align, scale, dx, dy):
    """지금 보이는 자리 그대로 '자유 배치'로 바꿀 때의 dx, dy"""
    x1, y1, _, _ = card_box(0, align, scale, dx, dy)
    return x1 - (L.card_x(0) - 12), y1 - L.OVERLAY_TOP


def overlay_bounds(align="right", scale=1.0, dx=0.0, dy=0.0, margin=4):
    a = card_box(0, align, scale, dx, dy)
    b = card_box(L.CARD_COUNT - 1, align, scale, dx, dy)
    return a[0] - margin, a[1] - margin, b[2] + margin, b[3] + margin


def overlay_ops(results, align="right", scale=1.0, dx=0.0, dy=0.0, edit=False, my_id=""):
    ops = []
    for i, r in enumerate(results[:L.CARD_COUNT]):
        x1, y1, _, _ = card_box(i, align, scale, dx, dy)
        p = _Pen(ops, x1, y1, scale)
        p.rect(0, 0, BOX_W, BOX_H, COL_BOX, COL_ACCENT if edit else COL_EDGE, 3 if edit else 2)
        lx, rx = 18, 158                       # 왼쪽(기록), 오른쪽(라벨) 열
        for k, (name, color, key) in enumerate(JUDGES):
            rec = r[key]
            top = PAD_TOP + k * (SEC_H + SEC_GAP)
            p.rrect(8, top, BOX_W - 8, top + SEC_H, 10, COL_SECTION)   # 기록 칸 (둥근 회색)
            p.text(BOX_W / 2, top + 4, name, 17, color, center=True)
            p.line(18, top + 28, BOX_W - 18, top + 28, COL_DIVIDER, 1)  # HARD/MAX 밑 경계선
            p.text(lx, top + 33, rec["rate"], 28, rate_color(rec), maxw=134)
            if rec["score"]:
                p.text(lx, top + 67, f"({rec['score']}점)", 15, COL_SUB, maxw=134)
            if rec["badge"]:
                p.text(rx, top + 38, rec["badge"], 15, COL_BADGE.get(rec["badge"], COL_TEXT), maxw=136)
            elif k == 0 and r["note"]:
                p.text(rx, top + 38, r["note"], 15, COL_SUB, maxw=136)
            if rec["player"]:
                p.player(rx, top + 61, 18, rec["player"], COL_TEXT, 136, my_id, prefix="by ")
        if edit:
            p.grip(BOX_W, BOX_H)
    return ops


# ---------------------------------------------------------------- 오른쪽 패널
PANEL_SCALE_MIN, PANEL_SCALE_MAX = 0.5, 2.5


def panel_ops(results, hotkey="Delete", show_key="Insert", edit=False, scale=1.0, my_id=""):
    """패널 안쪽 좌표 (0,0 기준, 배율 적용). (ops, w, h) 반환"""
    if edit:
        results = demo_results()          # 조정 모드는 항상 예시 데이터
    W, pad, gap = L.PANEL_W, 12, 8
    block_h = 82
    n = len(results)
    head = 22 if (edit or not n) else 0     # 평소엔 제목 줄 없음 (조정 모드/빈 패널만)
    H = pad + head + (n * (block_h + gap) if n else 30) + pad - (gap if n else 0)
    ops = []
    p = _Pen(ops, 0, 0, scale)
    p.rect(0, 0, W - 1, H - 1, COL_BOX, COL_ACCENT if edit else COL_EDGE, 3 if edit else 2)
    if edit:
        p.text(W / 2, pad - 2, "드래그: 이동  ·  오른쪽 아래 모서리: 크기", 13, COL_ACCENT, center=True)
    y = pad + head
    if not n:
        p.text(W / 2, y + 4 - head, f"아직 인식한 곡이 없어요 ({show_key})", 15, COL_TEXT, center=True)
    for r in results:
        btn = r["card"].get("button", "")
        bcol = COL_BUTTON.get(btn, COL_SUB)
        # 곡 하나 = 카드 하나 (테두리 + 왼쪽 버튼 색 막대)
        p.rrect(pad, y, W - pad, y + block_h, 9, bcol)                 # 왼쪽 버튼 색 막대
        p.rrect(pad + 5, y, W - pad, y + block_h, 9, COL_SECTION)
        lvl = f"SC{r['level']}" if r.get("level") else ""
        p.rich(W / 2 + 3, y + 6, 15, [(f"{btn} {lvl}".strip() + "   ", bcol),
                                       (short_title(r.get("title")), COL_TEXT)])
        p.line(pad + 16, y + 30, W - pad - 10, y + 30, COL_DIVIDER, 1)
        for k, (name, color, key) in enumerate(JUDGES):
            rec = r[key]
            yy = y + 36 + k * 22
            p.text(pad + 18, yy, name, 14, color)
            p.text(pad + 74, yy, rec["rate"], 15, rate_color(rec))
            if rec["badge"]:
                p.text(pad + 146, yy, BADGE_SHORT.get(rec["badge"], ""), 15,
                       COL_BADGE.get(rec["badge"], COL_TEXT))
            if rec["score"]:
                p.text(pad + 176, yy, f"({rec['score']})", 15, COL_SUB)
            if rec["player"]:
                p.player(pad + 276, yy, 15, rec["player"], "#dcdce4", W - pad * 2 - 284, my_id)
            elif k == 0 and r.get("note"):
                p.text(pad + 176, yy, r["note"], 14, COL_SUB)
        y += block_h + gap
    if edit:
        p.grip(W, H)
    return ops, W * scale, H * scale


def panel_default_pos(w, h):
    """기본 위치: 게임 화면 오른쪽 가운데 (1080 기준 왼쪽 위 좌표)"""
    return L.BASE_W - w - L.PANEL_MARGIN, (L.BASE_H - h) / 2
