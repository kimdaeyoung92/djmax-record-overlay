"""OBS 브라우저 소스: 오버레이(카드 밑 박스 + 오른쪽 패널)를 투명 배경 이미지로 내보냄.

OBS에서 [브라우저] 소스로 http://127.0.0.1:<포트>/ 를 추가하고 게임 캡처 위에 올리면
게임 화면과 같은 자리에 기록 박스가 겹쳐 보입니다.
  /            투명 배경 페이지 (0.2초마다 바뀐 게 있으면 새 그림으로 교체)
  /state       {"v": 바뀔 때마다 늘어나는 번호}
  /frame.png   지금 화면 (1920x1080, 투명 PNG)
"""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

import layout as L

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>DJMAX 기록 오버레이</title>
<style>html,body{margin:0;background:transparent;overflow:hidden}
img{position:fixed;left:0;top:0;width:100vw;height:100vh}</style></head>
<body><img id="a" alt="">
<script>
let v = -1;
async function tick() {
  try {
    const j = await (await fetch('/state', {cache: 'no-store'})).json();
    if (j.v !== v) {
      const n = new Image();
      n.onload = () => { document.getElementById('a').src = n.src; };
      n.src = '/frame.png?v=' + j.v;
      v = j.v;
    }
  } catch (e) {}
  setTimeout(tick, 200);
}
tick();
</script></body></html>"""


class ObsServer:
    def __init__(self):
        self.layers = {}          # 이름 -> (ops, x, y, alpha)  (1920x1080 기준 좌표)
        self.version = 0
        self.lock = threading.Lock()
        self._png = (None, b"")   # (버전, PNG)
        self.httpd = None
        self.port = None

    # ------------------------------------------------------------ 내용
    def set_layer(self, name, ops, x=0.0, y=0.0, alpha=250):
        with self.lock:
            self.layers[name] = (ops, x, y, alpha)
            self.version += 1

    def clear(self, name=None):
        with self.lock:
            if name is None:
                self.layers.clear()
            else:
                self.layers.pop(name, None)
            self.version += 1

    def frame_png(self) -> bytes:
        with self.lock:
            v = self.version
            if self._png[0] == v:
                return self._png[1]
            layers = list(self.layers.values())
        import preview                              # PIL로 그리는 코드 (앱 화면과 같은 모양)
        img = Image.new("RGBA", (L.BASE_W, L.BASE_H), (0, 0, 0, 0))
        for ops, x, y, alpha in layers:
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            preview.draw_ops(layer, ops, x, y, alpha=alpha)
            img = Image.alpha_composite(img, layer)
        buf = io.BytesIO()
        img.save(buf, "PNG", compress_level=1)
        data = buf.getvalue()
        with self.lock:
            self._png = (v, data)
        return data

    # ------------------------------------------------------------ 서버
    @property
    def running(self):
        return self.httpd is not None

    def url(self):
        return f"http://127.0.0.1:{self.port}/" if self.port else ""

    def start(self, port: int):
        """성공하면 None, 실패하면 이유 문자열"""
        self.stop()
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, body: bytes, ctype: str):
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split("?")[0]
                try:
                    if path == "/":
                        self._send(PAGE.encode("utf-8"), "text/html; charset=utf-8")
                    elif path == "/state":
                        self._send(json.dumps({"v": srv.version}).encode(), "application/json")
                    elif path == "/frame.png":
                        self._send(srv.frame_png(), "image/png")
                    else:
                        self.send_error(404)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        try:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", int(port)), Handler)
        except OSError as e:
            self.httpd = None
            return f"포트 {port}를 쓸 수 없어요 ({e.strerror or e})"
        self.httpd.daemon_threads = True
        self.port = int(port)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return None

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        self.httpd = None
        self.port = None
