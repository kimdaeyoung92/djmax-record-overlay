"""게임 위에 뜨는 투명·클릭통과 창. render.py의 op 목록을 그림."""
import tkinter as tk
import tkinter.font as tkfont

import render
import winapi

CHROMA = "#010203"   # 이 색은 투명 처리됨
FONT = "Malgun Gothic"


class Layer:
    def __init__(self, master, name=""):
        self.name = name
        self.on_change = None        # 보이는 내용이 바뀔 때 부름 (OBS 브라우저 소스로 보내기)
        self.local = lambda: True    # False면 내 화면에는 안 띄움 (OBS 방송에만)
        self.last = None             # 마지막으로 그린 (ops, scale, ox, oy)
        self.win = tk.Toplevel(master)
        self.win.geometry("1x1+0+0")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=CHROMA)
        if winapi.IS_WIN:
            self.win.attributes("-transparentcolor", CHROMA)
        self.canvas = tk.Canvas(self.win, bg=CHROMA, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.hwnd = winapi.toplevel_hwnd(self.win)
        winapi.make_clickthrough(self.hwnd)
        self.win.update()
        self._hide_native()
        self.visible = False
        self._fonts = {}
        self.geom = (0, 0, 0, 0)     # 현재 화면 위치·크기 (x, y, w, h)
        self.icon_path = None
        self._icons = {}

    def _hide_native(self):
        if winapi.IS_WIN:
            winapi.hide_window(self.hwnd)
        else:
            self.win.withdraw()

    def set_icon(self, path):
        self.icon_path = path
        self._icons = {}

    def _icon(self, px):
        """내 아이콘 (크기별로 한 번만 만들어 둠)"""
        if px not in self._icons:
            try:
                from PIL import Image, ImageTk
                img = Image.open(self.icon_path).convert("RGBA").resize((px, px), Image.LANCZOS)
                self._icons[px] = ImageTk.PhotoImage(img, master=self.win)
            except Exception:
                self._icons[px] = None
        return self._icons[px]

    def _font(self, px):
        if px not in self._fonts:
            self._fonts[px] = tkfont.Font(family=FONT, size=-px, weight="bold")
        return self._fonts[px]

    def _rrect(self, x1, y1, x2, y2, r, fill, outline, wd):
        """모서리 둥근 사각형 (점을 부드럽게 이은 다각형)"""
        r = max(1.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.canvas.create_polygon(pts, smooth=True, fill=fill,
                                   outline=outline if wd else "", width=wd)

    def _changed(self):
        if self.on_change:
            try:
                self.on_change(self)
            except Exception:
                pass

    def show(self, sx, sy, w, h, ops, scale, ox=0.0, oy=0.0):
        """ops(1080 기준 좌표)를 scale 배 해서 그리고, 화면 (sx, sy)에 w x h 크기로 표시.
        ox, oy: 창 왼쪽 위가 되는 1080 기준 좌표"""
        self.last = (ops, scale, ox, oy)
        if not self.local():                 # 방송에만 보이기: 내 화면 창은 숨긴 채로 둠
            self.canvas.delete("all")
            self._hide_native()
            self.visible = True
            self.geom = (sx, sy, w, h)
            self._changed()
            return
        c = self.canvas
        c.delete("all")
        X = lambda v: (v - ox) * scale
        Y = lambda v: (v - oy) * scale
        measure = lambda t, s: self._font(max(7, round(s * scale))).measure(t) / scale
        fnt = lambda size: self._font(max(7, round(size * scale)))
        for op in ops:
            t = op["t"]
            if t == "rect":
                wd = round(op["w"] * scale)
                c.create_rectangle(X(op["x1"]), Y(op["y1"]), X(op["x2"]), Y(op["y2"]),
                                   fill=op["fill"], outline=op["outline"] if wd else "",
                                   width=max(1, wd) if wd else 0)
            elif t == "rrect":
                self._rrect(X(op["x1"]), Y(op["y1"]), X(op["x2"]), Y(op["y2"]), op["r"] * scale,
                            op["fill"], op["outline"], round(op["w"] * scale))
            elif t == "line":
                c.create_line(X(op["x1"]), Y(op["y1"]), X(op["x2"]), Y(op["y2"]),
                              fill=op["color"], width=max(1, round(op["w"] * scale)))
            elif t == "rich":
                items, size, total = render.layout_rich(op, measure)
                x0 = op["x"] - (total / 2 if op.get("align") == "center" else 0)
                y0 = op["y"] + (op["size"] - size) * 0.6
                for kind, val, col, dxx in items:
                    if kind == "icon":
                        ic = self._icon(max(6, round(size * 1.2 * scale)))
                        if ic:
                            c.create_image(X(x0 + dxx), Y(y0 + size * 0.08), anchor="nw", image=ic)
                    else:
                        c.create_text(X(x0 + dxx), Y(y0), anchor="nw", text=val,
                                      font=fnt(size), fill=col)
            else:
                text, size = render.fit(op["text"], op["size"], op.get("maxw"), measure,
                                        op.get("shrink", True))
                dy = (op["size"] - size) * 0.6
                c.create_text(X(op["x"]), Y(op["y"] + dy),
                              anchor="n" if op.get("center") else "nw", text=text,
                              font=fnt(size), fill=op["color"])
        c.config(width=w, height=h)
        self.win.geometry(f"{w}x{h}+{sx}+{sy}")
        if winapi.IS_WIN:
            self.win.update_idletasks()
            # 게임 포커스를 뺏지 않도록 활성화 없이 맨 위에 표시
            winapi.show_noactivate(self.hwnd, sx, sy, w, h)
        else:
            self.win.deiconify()
        self.win.update()
        self.visible = True
        self.geom = (sx, sy, w, h)
        self._changed()

    def move(self, x, y):
        _, _, w, h = self.geom
        self.geom = (x, y, w, h)
        if self.local():
            if winapi.IS_WIN:
                winapi.move_window(self.hwnd, x, y)
            else:
                self.win.geometry(f"+{x}+{y}")
        self._changed()

    def raise_(self):
        """맨 위로 다시 올리기 (조정 모드 배경보다 위에 있게)"""
        if not self.local():
            return
        if self.visible and winapi.IS_WIN:
            winapi.show_noactivate(self.hwnd, *self.geom)
        elif self.visible:
            self.win.lift()

    def set_interactive(self, on: bool):
        """True: 마우스로 잡을 수 있음 (위치 조정용) / False: 클릭이 게임으로 통과"""
        winapi.set_clickthrough(self.hwnd, not on)
        self.canvas.config(cursor="fleur" if on else "")

    def hide(self):
        self.canvas.delete("all")
        self._hide_native()
        self.visible = False
        self.last = None
        self._changed()
