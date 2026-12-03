"""기록 등록 창 (별도 프로세스). app.exe --register <job.json>

- 프로그램 전용 브라우저 창(WebView2)으로 hard-archive 등록 화면을 엶. 로그인은 이 창에 저장됨.
- 등록 화면이 열리면 곡·버튼·난이도·판정·점수·날짜·시간·맥스콤보를 채우고,
  스크린샷을 사이트에 올려서 링크를 넣음 (사이트의 '파일 첨부하기'와 같은 방식).
- 제출([다음])은 사용자가 직접. 제출이 성공하면 job 파일에 표시 → 설정 창이 '제출함'으로 바꿈.
"""
from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

from paths import APP_DIR

SITE = "https://hard-archive.com"
CREATE_URL = SITE + "/record/create"

FILL_JS = r"""
(function () {
  if (window.__dro_started) return;
  window.__dro_started = true;

  function banner(text, color) {
    let b = document.getElementById('dro-banner');
    if (!b) {
      b = document.createElement('div');
      b.id = 'dro-banner';
      b.style.cssText = 'position:fixed;left:0;right:0;top:0;z-index:99999;padding:12px 18px;' +
        'font:bold 15px "Malgun Gothic",sans-serif;color:#fff;box-shadow:0 2px 8px rgba(0,0,0,.4)';
      document.body.appendChild(b);
      document.body.style.paddingTop = '48px';
    }
    b.style.background = color || '#e0428c';
    b.textContent = text;
  }

  function setVal(sel, v, ev) {
    const el = document.querySelector(sel);
    if (!el) return false;
    el.value = v;
    el.dispatchEvent(new Event(ev || 'change', { bubbles: true }));
    return true;
  }

  async function run() {
    const api = window.pywebview.api;
    const job = await api.get_job();
    if (location.host !== 'hard-archive.com') return;          // 디스코드 로그인 화면 등

    // 등록 화면이 아니면: 로그인됐는지 확인하고 등록 화면으로
    if (location.pathname !== '/record/create') {
      if (job.status === 'submitted') { banner('등록 완료! 이 창은 닫아도 돼요.', '#22b383'); return; }
      const r = await fetch('/record/create', { credentials: 'include' });
      if (r.status === 200) { location.href = '/record/create'; return; }
      banner('먼저 로그인해주세요 (오른쪽 위 로그인 → 디스코드). 로그인하면 자동으로 등록 화면으로 넘어가요.', '#3d5afe');
      return;
    }
    if (!document.getElementById('score')) {                   // 로그인 안 된 상태의 등록 주소
      location.href = '/auth/login';
      return;
    }

    // 제출 성공 감지: 사이트가 POST 응답 201을 받으면 기록 페이지로 이동함
    const origFetch = window.fetch.bind(window);
    window.fetch = async function (url, opt) {
      if (job.test && opt && opt.method === 'POST') {             // 테스트 모드: 서버로 보내는 요청 전부 막음
        banner('테스트 모드라서 제출·업로드를 막았어요. 이 창은 닫아도 돼요.', '#f0962a');
        throw new Error('test mode');
      }
      const resp = await origFetch(url, opt);
      try {
        const u = typeof url === 'string' ? url : url.url;
        if (opt && opt.method === 'POST' && (u === location.href || u === location.pathname) && resp.status === 201) {
          const t = await resp.clone().text();
          await api.submitted(t);
        }
      } catch (e) {}
      return resp;
    };

    banner('자동으로 채우는 중…');
    setVal('#button', job.button);
    setVal('#lv', job.lv);
    setVal("input[name='song.id']", job.song_id, 'input');
    setVal('#song', job.title, 'input');
    setVal('#judge', job.judge);
    setVal('#date', job.date, 'input');
    setVal('#time', job.time, 'input');
    setVal('#effector', 'none');
    setVal('#score', String(job.score), 'input');               // 사이트가 달성 판정을 계산
    const mc = document.getElementById('max-combo');
    if (mc && !mc.disabled) mc.checked = !!job.max_combo;

    // 테스트 모드: 업로드하지 않고 [다음] 버튼도 막음
    if (job.test) {
      const act = document.getElementById('action');
      if (act) { act.disabled = true; act.textContent = '테스트 모드 — 제출 불가'; }
      setVal('#screenshot', '', 'input');
      await api.filled();
      banner('[테스트 모드] 자동 채우기만 확인하는 화면이에요. 사진 업로드와 제출은 막혀 있어요.', '#f0962a');
      return;
    }

    // 스크린샷: 이미 올린 게 있으면 그 링크, 없으면 사이트에 업로드
    let url = job.uploaded_url;
    if (!url) {
      banner('스크린샷을 사이트에 올리는 중…');
      try {
        const img = await api.image();
        const blob = await (await origFetch('data:' + img.mime + ';base64,' + img.b64)).blob();
        const memo = (job.title + ' ' + job.button + ' ' + job.lv).trim();
        const resp = await origFetch('/file/upload?memo=' + encodeURIComponent(memo), { method: 'POST', body: blob });
        const js = await resp.json();
        if (resp.status === 201 && js.url) { url = js.url; await api.uploaded(url); }
        else { banner('스크린샷 업로드 실패: ' + (js.message || resp.status) + ' — [파일 첨부하기]로 직접 올려주세요.', '#d9534f'); }
      } catch (e) {
        banner('스크린샷 업로드 실패 — [파일 첨부하기]로 직접 올려주세요.', '#d9534f');
      }
    }
    if (url) setVal('#screenshot', url, 'input');
    await api.filled();
    if (url) banner('자동으로 채웠어요. 내용을 확인하고 맨 아래 [다음]을 눌러 제출하세요.', '#22b383');
  }

  if (window.pywebview && window.pywebview.api && window.pywebview.api.get_job) run();
  else window.addEventListener('pywebviewready', run);
})();
"""


ACTIVE_FILE = APP_DIR / "register" / "active.txt"    # 설정 창이 '지금 등록할 기록'을 적는 곳


class Api:
    def __init__(self, job_path: Path):
        self.switch(job_path)

    def switch(self, job_path: Path):
        self.path = Path(job_path)
        self.job = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self):
        self.path.write_text(json.dumps(self.job, ensure_ascii=False, indent=1), encoding="utf-8")

    def get_job(self):
        return {k: v for k, v in self.job.items() if k != "path"}

    def image(self):
        if self.job.get("test"):
            raise RuntimeError("테스트 모드에서는 업로드하지 않음")
        """스크린샷 → base64 (png/jpg는 그대로, 다른 형식이나 16MB 넘는 건 jpg로)"""
        p = Path(self.job["path"])
        raw = p.read_bytes()
        ext = p.suffix.lower()
        if ext in (".png", ".jpg", ".jpeg") and len(raw) < 15_000_000:
            mime = "image/png" if ext == ".png" else "image/jpeg"
            return {"mime": mime, "b64": base64.b64encode(raw).decode()}
        from PIL import Image
        buf = io.BytesIO()
        Image.open(p).convert("RGB").save(buf, "JPEG", quality=92)
        return {"mime": "image/jpeg", "b64": base64.b64encode(buf.getvalue()).decode()}

    def uploaded(self, url):
        self.job["uploaded_url"] = url
        self._save()

    def filled(self):
        if self.job.get("status") != "submitted":
            self.job["status"] = "filled"
            self._save()

    def submitted(self, record_url=""):
        if self.job.get("test"):
            return
        self.job["status"] = "submitted"
        self.job["record_url"] = record_url
        self._save()


def main(job_path: str):
    import webview
    api = Api(Path(job_path))
    title = f"기록 등록 — {api.job['title']} {api.job['button']} {api.job['lv']}"
    win = webview.create_window(title, CREATE_URL, js_api=api, width=1150, height=960)

    def on_loaded():
        try:
            win.evaluate_js(FILL_JS)
        except Exception:
            pass

    win.events.loaded += on_loaded

    def watch_active():
        """창 하나를 계속 씀: 설정 창에서 다른 기록의 [등록하기]를 누르면 이 창에서 새로 채움"""
        import threading
        import time

        def loop():
            last = str(api.path)
            while True:
                time.sleep(0.5)
                try:
                    cur = ACTIVE_FILE.read_text(encoding="utf-8").strip()
                except Exception:
                    continue
                if cur and cur != last and Path(cur).exists():
                    last = cur
                    try:
                        api.switch(Path(cur))
                        win.load_url(CREATE_URL)
                    except Exception:
                        continue
                    for step in (lambda: win.set_title(
                                     f"기록 등록 — {api.job['title']} {api.job['button']} {api.job['lv']}"),
                                 win.restore, win.show):
                        try:
                            step()                 # 창을 앞으로 (최소화돼 있으면 되살림)
                        except Exception:
                            pass

        threading.Thread(target=loop, daemon=True).start()

    store = APP_DIR / "webview"            # 로그인 유지용 브라우저 저장소
    store.mkdir(parents=True, exist_ok=True)
    webview.start(watch_active, private_mode=False, storage_path=str(store))


def selftest(out_path: str):
    """빌드 확인용: 등록 창에 필요한 모듈이 exe 안에 들어갔는지"""
    msg = "ok"
    try:
        import webview  # noqa: F401
        from webview.platforms import edgechromium  # noqa: F401
    except Exception as e:
        msg = f"fail: {e!r}"
    Path(out_path).write_text(msg, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
