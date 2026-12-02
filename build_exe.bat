@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] 필요한 패키지 설치 중...
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
echo [2/2] exe 만드는 중... (Tesseract도 같이 들어가요. 1~3분 걸려요)
python build.py
if errorlevel 1 goto fail
echo.
echo 완료! dist 폴더의 DJMAX-Record-Overlay.exe 하나만 있으면 어디서든 실행돼요.
explorer dist
pause
exit /b 0
:fail
echo.
echo 실패했어요. 위 메시지를 확인해주세요.
pause
exit /b 1
