"""고정 설정. (단축키, 표시 시간 등 자주 바꾸는 건 프로그램 UI에서 바꾸세요)"""

# hard-archive 기록 자동 갱신 주기(시간). 사이트 부담을 나누려고 설치마다
# ±AUTO_JITTER_MIN분 범위에서 무작위로 정한 값을 더함 (예: 어떤 PC는 22시간 40분, 어떤 PC는 25시간 5분)
CACHE_HOURS = 24
AUTO_JITTER_MIN = 120

# 프로그램이 켜져 있는 동안 자동 갱신이 필요한지 확인하는 간격(분)
AUTO_CHECK_MINUTES = 30

# '랭킹 새로고침' 버튼으로 직접 받을 수 있는 하루 횟수 (사이트 기록도 사람이 직접 올려서 실시간이 아님)
MANUAL_REFRESH_PER_DAY = 3

# 인식할 버튼 모드 (레더/버서스에 섞여 나올 수 있는 것 전부)
BUTTONS = ["4B", "5B", "6B", "8B"]

# 게임 실행 파일/창 이름에 포함된 글자
GAME_WINDOW_KEYWORD = "DJMAX"

# 곡 매칭 최소 점수(0~1). 이보다 낮으면 '인식 실패'로 표시.
MATCH_THRESHOLD = 0.6

# 단축키 누를 때마다 캡처 화면과 인식 결과를 debug 폴더에 저장
SAVE_DEBUG = True

# 게임 화면 위 오버레이(곡 스캔 단축키, 기록 박스·패널, OBS 브라우저 소스) 사용 여부.
# False면 설정 창에 기록 등록 도우미만 보이고 단축키도 잡지 않음. 코드는 그대로 있으니 True로 바꾸면 다시 켜짐.
OVERLAY_ENABLED = False
