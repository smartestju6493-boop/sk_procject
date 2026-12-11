"""공통 설정 (환경변수 / .env 에서 읽음)."""
import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dotenv 가 없어도 동작
    pass

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://poi_user:poi_password@127.0.0.1:5433/poi_db")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "300"))

NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID", "")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET", "")

# 가게 1곳당 자동 수집 시 분석할 최대 사진 수 (사진 1장당 OCR+LLM 30~60초 소요)
COLLECT_MAX_IMAGES = int(os.getenv("COLLECT_MAX_IMAGES", "6"))
# 이미지 다운로드 제한
DOWNLOAD_MAX_BYTES = int(os.getenv("DOWNLOAD_MAX_BYTES", str(8 * 1024 * 1024)))
DOWNLOAD_TIMEOUT = int(os.getenv("DOWNLOAD_TIMEOUT", "15"))

# 검증 가드레일 임계치 (Phase 6)
CONFIDENCE_THRESHOLD = int(os.getenv("CONFIDENCE_THRESHOLD", "60"))

# 사용자 업로드 썸네일 저장 위치 (/uploads 로 서빙)
UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads"))


def naver_keys_ready() -> bool:
    return bool(NAVER_CLIENT_ID and NAVER_CLIENT_SECRET and NAVER_CLIENT_ID != "your_naver_client_id_here")
