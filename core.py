"""인식 + 매칭을 묶은 공통 로직 (오버레이 앱과 미리보기에서 같이 사용)."""
from __future__ import annotations

import json
import time

from PIL import Image

import archive
import config
from recognize import recognize

from paths import DEBUG_DIR


def analyze(screen: Image.Image, data: dict) -> list[dict]:
    """화면 -> 카드별 표시 정보 리스트"""
    out = []
    for c in recognize(screen):
        entry = archive.match(c, data)
        if entry:
            note = ""
        elif c.difficulty and c.difficulty != "SC":
            note = "SC 아님"
        else:
            note = "인식 실패"
        out.append({
            "card": c.to_dict(),
            "title": entry["title"] if entry else c.title,
            "level": entry["level"] if entry else c.level,
            "note": note,
            "hard": archive.record(entry, "hard"),
            "max": archive.record(entry, "max"),
        })
    if config.SAVE_DEBUG:
        d = DEBUG_DIR
        d.mkdir(parents=True, exist_ok=True)
        screen.convert("RGB").save(d / "last_capture.png")
        (d / "last_result.json").write_text(
            json.dumps({"time": time.ctime(), "cards": out}, ensure_ascii=False, indent=2),
            encoding="utf-8")
    return out


def summary(r: dict) -> str:
    c = r["card"]
    return f"{c['button']} SC{r['level']} {r['title']}" + (f" [{r['note']}]" if r["note"] else "")
