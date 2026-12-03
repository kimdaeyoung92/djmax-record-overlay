"""exe 만들기 (Windows).

  python build.py                      # 설치된 Tesseract를 자동으로 찾아서 exe 안에 같이 넣음
  python build.py --tesseract "D:\\Tesseract-OCR"

결과: dist/DJMAX-Record-Overlay.exe  (받는 사람은 이 파일 하나만 있으면 됨)
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "DJMAX-Record-Overlay"
LANGS = ["eng", "kor", "jpn"]
TESS_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR",
    r"C:\Program Files (x86)\Tesseract-OCR",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR"),
]


def find_tesseract(arg):
    for d in ([arg] if arg else []) + TESS_CANDIDATES:
        if d and (Path(d) / "tesseract.exe").exists():
            return Path(d)
    which = shutil.which("tesseract")
    return Path(which).parent if which else None


def stage_tesseract(src: Path) -> Path:
    """필요한 파일만 build/tesseract 로 복사 (실행 파일 + DLL + 언어 데이터 3개)"""
    dst = ROOT / "build" / "tesseract"
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "tessdata").mkdir(parents=True)
    shutil.copy2(src / "tesseract.exe", dst)
    for dll in src.glob("*.dll"):
        shutil.copy2(dll, dst)
    for lang in LANGS:
        f = src / "tessdata" / f"{lang}.traineddata"
        if not f.exists():
            sys.exit(f"[오류] {f} 가 없어요. Tesseract를 설치할 때 Korean/Japanese 언어를 체크했는지 확인하세요.")
        shutil.copy2(f, dst / "tessdata")
    for sub in ("configs", "tessconfigs"):
        if (src / "tessdata" / sub).exists():
            shutil.copytree(src / "tessdata" / sub, dst / "tessdata" / sub)
    shutil.copy2(ROOT / "licenses" / "tesseract-LICENSE.txt", dst / "LICENSE.txt")
    size = sum(f.stat().st_size for f in dst.rglob("*") if f.is_file()) / 1e6
    print(f"Tesseract 복사 완료: {src} -> {dst} ({size:.0f} MB)")
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tesseract", help="Tesseract 설치 폴더")
    args = ap.parse_args()

    src = find_tesseract(args.tesseract)
    if not src:
        sys.exit("[오류] Tesseract를 찾지 못했어요. --tesseract 로 설치 폴더를 알려주세요.")
    tess = stage_tesseract(src)

    sep = os.pathsep
    data = [("icon.ico", "."), ("example.png", "."), ("my_icon_default.png", "."),
            ("aliases.json", "."), ("licenses", "licenses"), ("models", "models"),
            (str(tess), "tesseract")]
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", NAME, "--icon", "icon.ico",
           "--hidden-import", "PIL.ImageTk", "--hidden-import", "PIL._tkinter_finder",
           # 기록 등록 창 (pywebview + WebView2)
           "--hidden-import", "webview.platforms.edgechromium",
           "--hidden-import", "webview.platforms.winforms",
           "--collect-data", "webview", "--collect-all", "clr_loader", "--collect-all", "pythonnet"]
    for s, d in data:
        cmd += ["--add-data", f"{s}{sep}{d}"]
    cmd.append("app.py")
    print(" ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    exe = next((p for p in (ROOT / "dist").glob(f"{NAME}*") if p.is_file()), None)
    if exe:
        print(f"\n완료: {exe}  ({exe.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
