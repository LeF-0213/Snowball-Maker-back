from pydantic_settings import BaseSettings # 환경 변수 (.env)를 Python 객체로 안전하게 매핑
from functools import lru_cache # 메모이제이션 기능을 사용하여 함수 결과를 캐시하고 중복 계산을 방지

class Settings(BaseSettings):
    # ── 앱 ────────────────────────────────────────────────
    app_env: str = "development"
    debug: bool = True
    allowed_origins: str = "http://localhost:5173,http://localhost:3000"

    # ── DB ────────────────────────────────────────────────
    database_url: str
    postgres_user: str = "snowball_user"
    postgres_password: str
    postgres_db: str = "snowball"

    # ── Redis ────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"

    # ── MinIO ────────────────────────────────────────────────
    minio_endpoint: str = "localhost:9000"
    minio_root_user: str = "minioadmin"
    minio_root_password: str
    minio_bucket_receipts: str = "receipts"
    minio_bucket_ocr_models: str = "ocr-models"
    minio_secure: bool = False

    # ── JWT ────────────────────────────────────────────────
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    
    # ── LLM ─────────────────────────────────
    anthropic_api_key: str = ""
    openai_api_key: str = ""

    # ── OCR ─────────────────────────────────
    ocr_base_model: str = "paddleocr/ppocr_v4_3 server_det"
    ocr_model_path: str = "" # MinIO 내 현재 활성 모델 경로 (비어있으면 베이스 모델 사용)
    ocr_min_quality_score: float = 0.7 # 학습 데이터 최소 품질 점수 (0.0 ~ 1.0)
    ocr_retrain_threshold: int = 500 # 미학습 데이터 N건 쌓이면 Celery 재학습 트리거
    ocr_max_image_size_mb: float = 10.0 # 업로드 허용 최대 이미지 크기 (MB)

    # ── 외부 데이터 API ─────────────────────────────────
    bok_api_key: str = ""   # 한국은행 OpenAPI 키 (금리·환율)
    dart_api_key: str = ""    # 금융감독원 OpenAPI 키 (기업 공시·재무제표)
    brokerage_encrypt_key: str = "" # 증권사 계좌 암호화 키

    # ── 시장 모니터링 임계값 ─────────────────────────────────
    # 이 % 이상 하락 시 감지 알림 방송
    market_crash_threshold_pct: float = 20.0    # 20% 이상 하락 시 'caution'
    market_extreme_threshold_pct: float = 40.0    # 40% 이상 하락 시 'extreme_crash'

    # ── 몬테카를로 ─────────────────────────────────
    monte_carlo_simulations: int = 10000    # 기본 시물레이션 횟수
    monte_carlo_cache_days: int = 7    # 캐시 저장 기간 (TTL, 일)

    # ── 관리자 ─────────────────────────────────
    admin_secret_header: str = "dev-secret"

    @property
    def origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",")]

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()