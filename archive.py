"""hard-archive.com 기록 받아오기(캐시) + 인식된 곡과 매칭."""
from __future__ import annotations

import json
import re
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import requests
from bs4 import BeautifulSoup

import config

BASE_URL = "https://hard-archive.com/button/{button}?judge={judge}"
from paths import CACHE_DIR, ALIAS_FILE
CACHE_FILE = CACHE_DIR / "records_v3.json"
JUDGES = ("hard", "max")


# ---------------------------------------------------------------- 데이터 받기
def _parse(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for tr in soup.select("table tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 7:
            continue
        diff = tds[3].get_text(strip=True)          # 예: SC15
        m = re.match(r"([A-Z]+)(\d+)", diff)
        rate = tds[6].get_text(strip=True)
        score_txt = tds[5].get_text(" ", strip=True)       # 예: "999,708 (없음)"
        sm = re.match(r"([\d,]+)", score_txt)
        badge_img = tds[6].find("img")
        badge = (badge_img.get("title") or badge_img.get("alt") or "") if badge_img else ""
        link = tds[1].find("a", href=True)
        sid = re.search(r"/song/([0-9a-f-]{36})", link["href"]) if link else None
        rows.append({
            "song_id": sid.group(1) if sid else "",       # 기록 등록할 때 곡 선택에 씀
            "pack": tds[0].get_text(strip=True),
            "title": tds[1].get_text(strip=True),
            "difficulty": m.group(1) if m else diff,
            "level": int(m.group(2)) if m else 0,
            "player": tds[4].get_text(" ", strip=True),
            "rate": rate,                             # 기록 없으면 ""
            "score": sm.group(1).replace(",", "") if sm else "",
            "badge": badge,                           # "MAX COMBO" / "PERFECT PLAY" / ""
        })
    return rows


def fetch_all() -> dict:
    """{'4B': [{title, difficulty, level, hard:{player,rate}, max:{...}}], ...}"""
    data = {}
    headers = {"User-Agent": "djmax-overlay (personal use)"}
    for b in config.BUTTONS:
        merged: dict[tuple, dict] = {}
        for j in JUDGES:
            r = requests.get(BASE_URL.format(button=b, judge=j), headers=headers, timeout=30)
            r.raise_for_status()
            for row in _parse(r.text):
                key = (row["title"], row["difficulty"], row["level"])
                e = merged.setdefault(key, {
                    "song_id": row["song_id"],
                    "pack": row["pack"], "title": row["title"],
                    "difficulty": row["difficulty"], "level": row["level"],
                })
                e[j] = {k: row[k] for k in ("player", "rate", "score", "badge")}
            time.sleep(0.5)  # 사이트 부담 줄이기
        data[b] = list(merged.values())
    return data


def updated_at() -> float | None:
    """마지막으로 기록을 받은 시각 (없으면 None)"""
    return CACHE_FILE.stat().st_mtime if CACHE_FILE.exists() else None


def needs_refresh(max_age_hours: float) -> bool:
    if not CACHE_FILE.exists():
        return True
    return (time.time() - CACHE_FILE.stat().st_mtime) / 3600 >= max_age_hours


def load(force: bool = False, log=print, max_age_hours: float | None = None) -> dict:
    """캐시가 있고 오래되지 않았으면 캐시 사용, 아니면 새로 받기."""
    if max_age_hours is None:
        max_age_hours = config.CACHE_HOURS
    if not force and not needs_refresh(max_age_hours):
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    try:
        data = fetch_all()
    except Exception as e:  # 네트워크 실패 시 오래된 캐시라도 사용
        if CACHE_FILE.exists():
            log(f"기록을 새로 받지 못해 이전 데이터를 사용합니다: {e}")
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        raise
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


# ---------------------------------------------------------------- 매칭
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    return "".join(ch for ch in s if ch.isalnum())


def _aliases() -> dict:
    if ALIAS_FILE.exists():
        try:
            raw = json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
            return {_norm(k): v for k, v in raw.items() if not k.startswith("_")}
        except Exception:
            pass
    return {}


def _lev_ratio(a: str, b: str) -> float:
    """글자 하나가 틀린 경우에 강한 유사도 (1 - 편집거리 / 긴 쪽 길이)"""
    if not a or not b:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 1 - prev[-1] / max(len(a), len(b))


def _sim(a: str, b: str) -> float:
    return max(SequenceMatcher(None, a, b).ratio(), _lev_ratio(a, b))


def _title_score(ocr: str, site: str) -> float:
    truncated = ocr.rstrip().endswith(("...", "…"))
    o = _norm(ocr.rstrip(". …"))
    s = _norm(site)
    if not o or not s:
        return 0.0
    full = _sim(o, s)
    if truncated:  # 잘린 제목: 사이트 제목 앞부분과 비교
        pre = _sim(o, s[: len(o)])
        return max(full, pre)
    return full


def match(card, data: dict):
    """인식한 카드 -> 사이트 패턴 항목 (못 찾으면 None)"""
    if card.difficulty and card.difficulty != "SC":
        return None                       # 사이트는 SC 패턴만 기록
    rows = data.get(card.button) or []
    if not rows or not card.title:
        return None
    alias = _aliases().get(_norm(card.title.rstrip(". …")))
    best, best_score, best_title = None, 0.0, 0.0
    for r in rows:
        ts = 1.0 if alias and r["title"] == alias else _title_score(card.title, r["title"])
        if ts < config.MATCH_THRESHOLD:
            continue                      # 제목이 충분히 비슷한 곡만 후보 (가산점만으로 엉뚱한 곡이 잡히지 않게)
        sc = ts
        if getattr(card, "pack", "") and r.get("pack"):   # 같은 제목 구분용 팩(앨범) 가산점
            sc += 0.1 * SequenceMatcher(None, _norm(card.pack), _norm(r["pack"])).ratio()
        if card.level and r["level"] == card.level:
            sc += 0.15                    # 레벨 일치 가산점
        elif card.level:
            sc -= 0.15
        if sc > best_score:
            best, best_score, best_title = r, sc, ts
    return best


def record(entry: dict | None, judge: str) -> dict:
    """{'rate','player','score','badge'} — 기록 없으면 rate='--', 나머지 빈 값"""
    rec = (entry or {}).get(judge) or {}
    if not rec.get("rate"):
        return {"rate": "--", "player": "", "score": "", "badge": ""}
    return {"rate": rec["rate"], "player": rec.get("player", ""),
            "score": rec.get("score", ""), "badge": rec.get("badge", "")}
