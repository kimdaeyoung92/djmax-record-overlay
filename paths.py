"""파일 위치.

- exe로 실행할 때: 설정·캐시·아이콘은 %APPDATA%\\DJMAX Record Overlay 에 저장 (exe 옆을 어지럽히지 않음)
- 파이썬으로 실행할 때: 이 폴더에 저장 (개발용)
"""
import os
import shutil
import sys
from pathlib import Path

APP_FOLDER_NAME = "DJMAX Record Overlay"

if getattr(sys, "frozen", False):
    EXE_DIR = Path(sys.executable).resolve().parent
    RES_DIR = Path(getattr(sys, "_MEIPASS", EXE_DIR))      # exe 안에 묶인 리소스
    _appdata = os.environ.get("APPDATA")
    APP_DIR = Path(_appdata) / APP_FOLDER_NAME if _appdata else EXE_DIR
else:
    EXE_DIR = Path(__file__).resolve().parent
    RES_DIR = EXE_DIR
    APP_DIR = EXE_DIR

APP_DIR.mkdir(parents=True, exist_ok=True)

CACHE_DIR = APP_DIR / "cache"
DEBUG_DIR = APP_DIR / "debug"
SETTINGS_FILE = APP_DIR / "settings.json"
ALIAS_FILE = APP_DIR / "aliases.json"
USER_ICON_FILE = APP_DIR / "my_icon.png"                 # 사용자가 고른 아이콘 (복사본)

ICON_FILE = RES_DIR / "icon.ico"
EXAMPLE_FILE = RES_DIR / "example.png"                   # 조정 모드 배경 (가상 레더 화면)
DEFAULT_ICON_FILE = RES_DIR / "my_icon_default.png"      # 기본 내 아이콘 (사자)
LICENSE_DIR = RES_DIR / "licenses"                       # 출처·라이선스 고지
BUNDLED_TESSERACT = RES_DIR / "tesseract" / "tesseract.exe"   # exe 안에 넣은 Tesseract


def migrate_old_files():
    """예전 버전(exe 옆에 저장)의 설정·아이콘을 새 위치로 옮김. 기본 aliases.json도 준비."""
    if EXE_DIR != APP_DIR:
        for name in ("settings.json", "my_icon.png", "aliases.json"):
            old, new = EXE_DIR / name, APP_DIR / name
            if old.exists() and not new.exists():
                try:
                    shutil.copy2(old, new)
                except OSError:
                    pass
    if not ALIAS_FILE.exists() and (RES_DIR / "aliases.json").exists():
        try:
            shutil.copy2(RES_DIR / "aliases.json", ALIAS_FILE)
        except OSError:
            pass
