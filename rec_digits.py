"""고정 글꼴 숫자 인식 (템플릿 매칭). 게임 UI 숫자처럼 글꼴이 하나로 정해진 곳에 씀."""
import numpy as np
from PIL import Image

GW, GH = 24, 40


def mask_color(c, sat_min=140):
    """채도가 높은(파랑/주황 등) 글자 픽셀"""
    a = np.asarray(c.convert("RGB")).astype(int)
    return (a.max(2) - a.min(2)) > sat_min


def mask_bright(c, thr=150):
    a = np.asarray(c.convert("L")).astype(int)
    return a > thr


def raw_boxes(mask):
    """세로 줄 기준 덩어리 전부 (작은 점 포함)"""
    cols = mask.sum(0) > 0
    boxes, x, W = [], 0, mask.shape[1]
    while x < W:
        if cols[x]:
            s = x
            while x < W and cols[x]:
                x += 1
            rows = np.where(mask[:, s:x].sum(1) > 0)[0]
            boxes.append((s, x, rows.min(), rows.max() + 1))
        x += 1
    return boxes


def rate_boxes(mask):
    """'99.97%' -> 정수부 숫자 상자들 + 소수 2자리 상자 (점 위치로 나눔, % 는 버림)"""
    boxes = raw_boxes(mask)
    if not boxes:
        return None
    hmax = max(b[3] - b[2] for b in boxes)
    dots = [i for i, b in enumerate(boxes) if (b[3] - b[2]) < hmax * 0.35 and b[2] > hmax * 0.4]
    if not dots:
        return None
    d = dots[0]
    big = lambda b: (b[3] - b[2]) >= hmax * 0.6
    ints = [b for b in boxes[:d] if big(b)]
    if not ints:
        return None
    ints = split_merged(mask, ints, hmax)
    dw = sorted(b[1] - b[0] for b in ints)[len(ints) // 2]     # 숫자 하나 폭
    after = [b for b in boxes[d + 1:] if big(b)]
    if not after:
        return None
    decs = split_merged(mask, after, hmax, dw=dw)[:2]
    if len(decs) != 2:
        return None
    return ints + decs, len(ints)


def segment(mask, min_w=2, min_h_ratio=0.5):
    """세로 줄 기준으로 글자 덩어리 나누기 -> [(x1, x2, y1, y2)]"""
    cols = mask.sum(0) > 0
    boxes, x = [], 0
    W = mask.shape[1]
    while x < W:
        if cols[x]:
            s = x
            while x < W and cols[x]:
                x += 1
            sub = mask[:, s:x]
            rows = np.where(sub.sum(1) > 0)[0]
            boxes.append((s, x, rows.min(), rows.max() + 1))
        x += 1
    if not boxes:
        return []
    hmax = max(b[3] - b[2] for b in boxes)
    boxes = [b for b in boxes if (b[1] - b[0]) >= min_w and (b[3] - b[2]) >= hmax * min_h_ratio]
    return split_merged(mask, boxes, hmax)


def split_merged(mask, boxes, hmax, aspect=0.55, dw=None):
    """붙어버린 글자 나누기: 폭이 글자 하나 폭(높이 x aspect)의 몇 배인지 보고,
    그 근처에서 세로 픽셀이 가장 적은 곳을 잘라냄"""
    out = []
    if dw is None:
        widths = sorted(b[1] - b[0] for b in boxes)
        normal = [w for w in widths if w >= hmax * 0.4] or widths
        dw = normal[len(normal) // 2]                 # 보통 글자 폭 (중간값)
    for (x1, x2, y1, y2) in boxes:
        w0 = x2 - x1
        n = max(1, round(w0 / dw)) if w0 > dw * 1.35 else 1
        if n == 1:
            out.append((x1, x2, y1, y2))
            continue
        col = mask[y1:y2, x1:x2].sum(0)
        cuts, w = [0], (x2 - x1) / n
        for k in range(1, n):
            c = int(k * w)
            lo, hi = max(1, c - 4), min(len(col) - 1, c + 4)
            cuts.append(lo + int(np.argmin(col[lo:hi + 1])))
        cuts.append(x2 - x1)
        for a, b in zip(cuts, cuts[1:]):
            sub = mask[y1:y2, x1 + a:x1 + b]
            rows = np.where(sub.sum(1) > 0)[0]
            if len(rows):
                out.append((x1 + a, x1 + b, y1 + rows.min(), y1 + rows.max() + 1))
    return out


def glyph(mask, box):
    x1, x2, y1, y2 = box
    g = Image.fromarray((mask[y1:y2, x1:x2] * 255).astype("uint8")).resize((GW, GH), Image.BILINEAR)
    return np.asarray(g).astype(float) / 255


class DigitReader:
    def __init__(self, templates=None):
        self.t = templates or {}

    def learn(self, mask, text):
        boxes = segment(mask)
        if len(boxes) != len(text):
            return False
        for b, ch in zip(boxes, text):
            self.t.setdefault(ch, []).append(glyph(mask, b))
        return True

    def finalize(self):
        self.mean = {k: np.mean(v, 0) for k, v in self.t.items()}

    def read(self, mask):
        out, conf = "", 1.0
        for b in segment(mask):
            g = glyph(mask, b)
            scores = sorted(((np.abs(g - m).mean(), k) for k, m in self.mean.items()))
            out += scores[0][1]
            if len(scores) > 1:
                conf = min(conf, scores[1][0] - scores[0][0])
        return out, conf

    def save(self, path):
        np.savez_compressed(path, **{k: v for k, v in self.mean.items()})

    @classmethod
    def load(cls, path):
        d = np.load(path)
        r = cls()
        r.mean = {k: d[k] for k in d.files}
        return r
