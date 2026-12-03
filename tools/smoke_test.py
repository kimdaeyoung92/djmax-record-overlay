"""빌드 전 확인: Tesseract가 동작하고 예시 화면의 5곡을 제대로 읽는지."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from recognize import recognize, setup_tesseract  # noqa: E402

ok, msg = setup_tesseract()
print("tesseract:", ok, msg)
assert ok, msg
cards = recognize(Image.open(ROOT / "example.png"))
for c in cards:
    print(c)
assert [c.title for c in cards] == [f"Song Title {i}" for i in range(1, 6)], "제목 인식 실패"
assert [c.button for c in cards] == ["4B", "6B", "4B", "6B", "4B"], "버튼 인식 실패"
assert all(c.difficulty == "SC" and c.level == 8 for c in cards), "난이도/레벨 인식 실패"
from rec_reader import RecordScanner  # noqa: E402
RecordScanner()                         # 기록 등록 도우미 숫자 모델 불러오기
print("OK")
