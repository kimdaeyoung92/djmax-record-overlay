"""새 버전 확인 (GitHub Releases). 하루에 한 번만 물어봄."""
from __future__ import annotations

import re
import time

import requests

import settings
from version import __version__

REPO = "kimdaeyoung92/djmax-record-overlay"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
CHECK_HOURS = 24


def _ver(s: str) -> tuple:
    """'v1.0.10' -> (1, 0, 10)"""
    return tuple(int(n) for n in re.findall(r"\d+", s or "")[:3]) or (0,)


def is_newer(latest: str, current: str = __version__) -> bool:
    return _ver(latest) > _ver(current)


def check(force: bool = False):
    """새 버전이 있으면 (버전, 페이지 주소), 없으면 None.
    마지막 확인 후 24시간이 안 지났으면 저장해둔 결과를 씀 (GitHub에 묻지 않음)."""
    now = time.time()
    last = float(settings.get("update_checked_at") or 0)
    latest = settings.get("update_latest") or ""
    url = settings.get("update_url") or RELEASES_URL
    if force or now - last >= CHECK_HOURS * 3600:
        try:
            r = requests.get(API_URL, timeout=10,
                             headers={"Accept": "application/vnd.github+json",
                                      "User-Agent": "djmax-record-overlay"})
            if r.status_code == 200:
                d = r.json()
                latest, url = d.get("tag_name", ""), d.get("html_url") or RELEASES_URL
                settings.set("update_latest", latest)
                settings.set("update_url", url)
            settings.set("update_checked_at", now)
        except Exception:
            pass   # 인터넷이 안 되면 다음에 다시
    if latest and is_newer(latest):
        return latest.lstrip("vV"), url
    return None
