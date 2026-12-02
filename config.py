"""고정 설정. (단축키, 표시 시간 등 자주 바꾸는 건 프로그램 UI에서 바꾸세요)"""

# hard-archive 데이터 캐시 유지 시간(시간). 이 시간이 지나면 실행 시 새로 받음.
CACHE_HOURS = 12

# 인식할 버튼 모드 (레더/버서스에 섞여 나올 수 있는 것 전부)
BUTTONS = ["4B", "5B", "6B", "8B"]

# 게임 실행 파일/창 이름에 포함된 글자
GAME_WINDOW_KEYWORD = "DJMAX"

# 곡 매칭 최소 점수(0~1). 이보다 낮으면 '인식 실패'로 표시.
MATCH_THRESHOLD = 0.6

# 단축키 누를 때마다 캡처 화면과 인식 결과를 debug 폴더에 저장
SAVE_DEBUG = True
