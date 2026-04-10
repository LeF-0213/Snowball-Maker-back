# ============================================================
# main.py — FastAPI 애플리케이션 진입점
#
# 역할:
#   1. FastAPI 앱 인스턴스 생성
#   2. CORS 미들웨어 설정 (프론트 React와 통신 허용)
#   3. 각 도메인 라우터 등록 (도메인 완성 시 주석 해제)
#   4. 서버 시작/종료 이벤트 처리 (DB 연결 확인)
#
# 라우터 추가 방법:
#   해당 도메인 router.py 완성 후 아래 주석 해제 1줄 + include_router 1줄
# ============================================================
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import check_db_connection

# ── 서버 시작/종료 이벤트 ─────────────────────────────────────
# lifespan: 앱이 시작할 때(yield 전)와 종료할 때(yield 후) 실행할 코드 정의
# 구 방식(@app.on_event)은 deprecated -> lifespan 사용 권장 (FastAPI 0.93+)
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ⎯ 시작 시 DB 연결 확인 ⎯
    await check_db_connection() # PostgreSQL + pgvector 연결 확인
    yield
    # ⎯ 종료 시 ⎯
    
# ── FastAPI 앱 인스턴스 생성 ────────────────────────────────────
app = FastAPI(
    title="스노우볼 메이커 API",
    description="복리 자산 형성 실전 재무 코치 - 멀티에이전트 + RL + 버핏 원칙",
    version="0.1.0",
    # docs_url: Swagger UI 경로. 운영 환경에서는 None으로 비활성화 권장
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    lifespan=lifespan,
)

# ⎯ CORS 미들웨어 설정 ⎯
# settings.arrowed_origins = ["http://localhost:5173", "http://localhost:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,     # 쿠키・인증 헤더 포함 요청 허용
    allow_methods=["*"],        # 모든 HTTP 메서드(GET, POST, PUT, DELETE, ...) 허용
    allow_headers=["*"],        # 모든 헤더(Content-Type, Authorization, ...) 허용
)

# ⎯ health 체크 ⎯
# 서버가 정상 동작하는지 확인하는 엔드포인트
# docker-compose healthcheck 또는 배포 후 첫 확인에 사용
@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "ok", "version": "0.1.0"}

# ============================================================
# 도메인 라우터
# 순서: 의존성 낮은 것부터 (auth가 모든 도메인의 기반)
# ============================================================

# ── 2단계: 인증 ───────────────────────────────────────────────
from app.domains.auth.router import router as auth_router
app.include_router(auth_router, prefix="/api/auth", tags=["Auth"])