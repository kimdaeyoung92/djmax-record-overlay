"""사용자 설정 (UI에서 바꾸면 settings.json에 저장됨)."""
import datetime
import json
import random

import config

from paths import DEFAULT_ICON_FILE, SETTINGS_FILE, USER_ICON_FILE, migrate_old_files

DEFAULTS = {
    "hotkey_show": "Insert",    # 인식해서 카드 밑 박스 띄우기
    "hotkey_panel": "Delete",   # 기록 바로 닫기 + 오른쪽 패널 켜기/끄기
    "show_seconds": 12,         # 카드 밑 박스 표시 시간(초)
    "auto_panel": True,         # 박스가 사라진 뒤 오른쪽 패널 자동 표시
    "tesseract_cmd": "",        # 비워두면 자동으로 찾음
    "my_id": "",                # 내 아이디 (기록에 이 아이디가 있으면 이름 뒤에 내 아이콘 표시)
    "my_icon": False,           # True면 직접 고른 아이콘(my_icon.png), False면 기본 사자 아이콘
    "card_align": "right",      # 카드 밑 박스 정렬: "left" / "center" / "right" (render.card_box 참고)
    "align_v2": False,          # 정렬 이름 바꾼 뒤 옛 설정을 옮겼는지
    "keys_v3": False,           # 닫기/패널 키 기본값을 Delete로 바꾼 뒤 옛 설정을 옮겼는지
    "card_offset": [0, 0],      # 카드 밑 박스 5개 전체 이동량 [x, y] (1920x1080 기준)
    "card_scale": 1.0,          # 카드 밑 박스 크기 배율
    "panel_pos": None,          # 오른쪽 패널 왼쪽 위 위치 [x, y] (1920x1080 기준). None=오른쪽 가운데
    "panel_scale": 1.0,         # 오른쪽 패널 크기 배율
    "auto_offset_min": None,    # 자동 갱신 주기에 더할 분 (설치마다 무작위로 한 번 정해짐)
    "refresh_day": "",          # 수동 새로고침 횟수를 센 날짜
    "refresh_count": 0,         # 그날 수동 새로고침 한 횟수
    "update_checked_at": 0,     # 마지막으로 새 버전을 확인한 시각
    "update_latest": "",        # 그때 확인한 최신 버전
    "update_url": "",           # 최신 버전 다운로드 페이지
    "obs_enabled": False,       # OBS 브라우저 소스 켜기
    "obs_port": 18640,          # OBS 브라우저 소스 주소의 포트
    "obs_only": False,          # True면 내 화면에는 안 띄우고 방송(OBS)에만
}

_data = dict(DEFAULTS)


def load():
    global _data
    migrate_old_files()
    _data = dict(DEFAULTS)
    try:
        if SETTINGS_FILE.exists():
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            _data.update({k: v for k, v in saved.items() if k in DEFAULTS})
            # 예전 "left"(자켓 왼쪽에서 시작)는 지금의 "right"
            if not saved.get("align_v2"):
                if saved.get("card_align", "left") == "left":
                    _data["card_align"] = "right"
                _data["align_v2"] = True
            # 예전 기본 패널 키(Home)는 새 기본값(Delete)으로
            if not saved.get("keys_v3"):
                if saved.get("hotkey_panel") in ("Home", "F9", None):
                    _data["hotkey_panel"] = "Delete"
                _data["keys_v3"] = True
            # 이전 기본값(F8/F9) 그대로면 새 기본값(Insert/Delete)으로 바꿈
            if saved.get("hotkey_show") == "F8" and saved.get("hotkey_panel") == "F9":
                _data["hotkey_show"], _data["hotkey_panel"] = "Insert", "Delete"
    except Exception:
        pass
    return _data


def get(key):
    return _data.get(key, DEFAULTS[key])


def set(key, value):
    _data[key] = value
    try:
        SETTINGS_FILE.write_text(json.dumps(_data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def icon_path():
    """지금 쓸 내 아이콘 파일"""
    if get("my_icon") and USER_ICON_FILE.exists():
        return USER_ICON_FILE
    return DEFAULT_ICON_FILE


def auto_refresh_hours() -> float:
    """이 PC의 자동 갱신 주기(시간): 24시간 ± 최대 2시간 (처음 한 번 무작위로 정해서 저장)"""
    off = get("auto_offset_min")
    if off is None:
        off = random.randint(-config.AUTO_JITTER_MIN, config.AUTO_JITTER_MIN)
        set("auto_offset_min", off)
    return config.CACHE_HOURS + off / 60


def manual_refresh_left() -> int:
    """오늘 남은 수동 새로고침 횟수"""
    today = datetime.date.today().isoformat()
    used = get("refresh_count") if get("refresh_day") == today else 0
    return max(0, config.MANUAL_REFRESH_PER_DAY - int(used))


def use_manual_refresh(delta: int = 1):
    """수동 새로고침 1회 사용 (delta=-1이면 실패해서 돌려줌)"""
    today = datetime.date.today().isoformat()
    used = get("refresh_count") if get("refresh_day") == today else 0
    _data["refresh_day"] = today
    set("refresh_count", max(0, int(used) + delta))
