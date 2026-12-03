# DJMAX 기록 오버레이 (DJMAX Record Overlay)

DJMAX RESPECT V의 **레더 / 버서스 곡 선택 화면**에서 단축키(기본 **Insert**)를 누르면, 5곡 아래에
[hard-archive.com](https://hard-archive.com)의 **HARD / MAX 판정 1위 기록**을 띄워주는 프로그램입니다.
정확도, 점수, MAX COMBO·PERFECT PLAY, 플레이어가 표시됩니다.

- 기록은 설정한 시간(기본 12초)이 지나거나 **Delete**를 누르면 닫히고, 화면 오른쪽에 5곡의 기록이 패널로 남습니다. 패널도 **Delete**로 켜고 끕니다.
- 게임 파일이나 메모리는 건드리지 않습니다. 화면을 캡처해서 글자를 읽는 방식입니다.

## 설치

> 처음 쓰는 분은 단계별로 자세히 정리한 **[설치법.txt](설치법.txt)**를 보세요.

1. [Releases](../../releases)에서 **`DJMAX-Record-Overlay.exe`**를 받으세요.
2. 받은 exe를 실행하면 끝입니다. 따로 설치할 것은 없습니다. 글자 인식 프로그램(Tesseract)도 exe 안에 들어 있습니다.

> 서명되지 않은 개인 제작 프로그램이라, 처음 실행할 때 Windows가 "PC 보호" 경고를 띄울 수 있습니다.
> **추가 정보 → 실행**을 누르면 됩니다.

## 사용법

1. 디제이맥스를 평소처럼 실행하세요. 전체 화면 / 테두리 없는 창 / 창 모드 모두 동작하고, 16:9 해상도는 모두 지원합니다. (혹시 기록이 안 보이면 테두리 없는 창 모드로 바꿔보세요)
2. 프로그램을 켜고, 설정 창의 **상태**가 모두 초록불인지 확인하세요.
3. 레더/버서스에서 5곡이 뜨면 **Insert**를 눌러 스캔하세요. 바로 닫으려면 **Delete**, 오른쪽 패널을 켜고 끌 때도 **Delete**입니다.
   기록이 떠 있을 때 Insert를 또 눌러도 다시 스캔하지 않습니다. 단축키는 게임 화면이 앞에 있을 때만 동작해서, 다른 프로그램에서는 Insert/Delete가 원래대로 작동합니다.

설정 창은 최소화해도 동작하고, 창을 닫으면 프로그램이 종료됩니다.

## 설정

| 항목 | 설명 |
|---|---|
| 랭킹 데이터 | 프로그램이 켜져 있으면 **하루 1번 자동으로 갱신**됩니다. 상태 칸에 마지막으로 받은 시각과 다음 자동 갱신 예정 시각이 나옵니다. |
| 랭킹 새로고침 | hard-archive 기록을 바로 새로 받습니다. 사이트 부담을 줄이려고 **하루 3번**까지만 누를 수 있습니다. 받기에 실패하면 횟수는 돌려받습니다. 자동 갱신은 이와 별개로 약 하루(24시간)에 한 번 되고, PC마다 시간이 조금씩(최대 ±2시간) 다릅니다. |
| 단축키 | 버튼을 누른 뒤 원하는 키를 누르세요. Esc를 누르면 취소됩니다. 게임 조작 키와 겹치지 않게, 글자 키는 Ctrl/Alt와 같이 눌러야 합니다. |
| 표시 시간 | 카드 밑 기록이 떠 있는 시간입니다 (3~60초). |
| 패널 자동 표시 | 켜두면 카드 밑 기록이 사라질 때 오른쪽 패널이 뜹니다. |
| 기록 박스 위치 | **왼쪽 · 가운데 · 오른쪽(기본)**: 각 곡 카드 밑 정해진 자리에 붙습니다. **자유**: 5개 박스를 한 묶음으로 원하는 곳에 둡니다(방송 화면 배치용). 조정 모드에서 박스를 끌어서 옮기면 자동으로 자유가 됩니다. |
| 위치와 크기 | **조정하기**를 누르면 예시 화면 위에서 박스와 패널을 드래그해 옮기고, 핑크색 모서리를 끌어 크기를 바꿀 수 있습니다. **완료**를 누르면 저장됩니다. |
| 내 아이디 · 아이콘 | 랭킹에 내 아이디가 있으면 이름 뒤에 내 아이콘이 붙습니다. 아이콘은 png/jpg 이미지로 바꿀 수 있습니다. |

설정과 캐시는 `%APPDATA%\DJMAX Record Overlay` 폴더에 저장됩니다.

새 버전이 나오면 설정 창 맨 위에 알림이 뜹니다(하루 한 번 확인). 새 exe로 바꿔 끼우기만 하면 설정은 그대로 이어집니다.

## 문제 해결

- **곡을 잘못 인식할 때**: `%APPDATA%\DJMAX Record Overlay\debug` 폴더를 확인하세요. 마지막 1장만 저장됩니다. `last_capture.png`는 캡처한 화면, `last_result.json`은 인식 결과입니다.
- **게임 제목과 사이트 제목이 달라 매칭이 안 될 때**: 같은 폴더의 `aliases.json`에 `"게임 제목": "사이트 제목"`을 추가하세요.
- **SC가 아닌 패턴**: hard-archive에는 SC 패턴 기록만 있어서 "SC 아님"으로 표시됩니다.
- **같은 제목의 곡**: 제목 위 수록 팩 이름도 읽어서 구분합니다. 다만 게임에서 VARIETY로 묶여 표시되는 곡은 구분이 안 될 수 있습니다.

## 출처 · 라이선스

- 기록 데이터: [hard-archive.com](https://hard-archive.com). 이 프로그램은 hard-archive.com과 공식적인 관계가 없는 개인 제작 도구입니다.
- DJMAX RESPECT V는 NEOWIZ의 상표이며, 이 프로그램은 NEOWIZ와 관계가 없습니다.
- 글자 인식: [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) (Apache License 2.0)
- 자세한 고지는 [licenses/THIRD_PARTY_NOTICES.txt](licenses/THIRD_PARTY_NOTICES.txt)를 참고하세요.

---

## 개발자용

### 직접 실행
```
pip install -r requirements.txt
python app.py
```
[Tesseract](https://github.com/UB-Mannheim/tesseract/wiki)가 설치되어 있어야 합니다. Korean과 Japanese 언어 데이터를 포함해서 설치하세요.

### exe 만들기
- **내 PC에서**: `build_exe.bat`을 실행하면 `dist/DJMAX-Record-Overlay.exe`가 생깁니다. 설치된 Tesseract가 exe 안에 같이 들어갑니다.
- **GitHub에서 자동으로**: 저장소의 Releases에서 새 릴리스를 만들어 Publish 하거나(태그 예: `v1.0.1`), `v`로 시작하는 태그를 push하면 GitHub Actions가 exe를 만들어 그 릴리스에 붙입니다 (`.github/workflows/build.yml`).

### 테스트
- `python tools/smoke_test.py`: 예시 화면(`example.png`)으로 글자 인식이 되는지 확인합니다.
- `python preview.py 스크린샷.png`: 스크린샷 위에 오버레이를 그려서 `preview_overlay.png`와 `preview_panel.png`로 저장합니다.
- `python tools/make_example.py`: 조정 모드 배경용 가상 화면(`example.png`)을 다시 만듭니다.
