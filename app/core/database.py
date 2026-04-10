from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text
from app.core.config import settings

# ── 비동기 엔진 ───────────────────────────────────────────
engine: AsyncEngine = create_async_engine(
    settings.database_url,
    echo=settings.debug,    # SQL 로그, 운영에서는 False
    pool_size=10,           # 기본 커넥션 수
    max_overflow=20,        # 최대 추가 커넥션 수
    pool_pre_ping=True,     # 연결 유효성 확인 (끊긴 커넥션 자동 재연결)
    pool_recycle=3600,      # 3600초(1시간)마다 커넥션 재생성 (DB 타임아웃 방지)
)

# ── 세션 팩토리 ────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,     # commit 후 객체 expired 방지
    autoflush=False,            # 명시적으로 flush 사용
)

# ── ORM Base ─────────────────────────────────────────────
class Base(DeclarativeBase):
    """
    모든 ORM 모델이 상속받는 Base 클래스.

    각 도메인의 models.py에서:
        from app.core.database import Base
        class User(Base):
            __tablename__ = "users"
            ...
    """
    pass

# ── FastAPI Dependency ─────────────────────────────────────────────
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    라우터 Depends로 사용:
        from app.core.database import get_db
        async def endpoint(db: AsyncSession = Depends(get_db)):

    특징
        - commit은 자동 처리 (성공 시)
        - 예외 발생 시 자동 rollback
        - 함수 종료 시 세션 자동 닫힘
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise

# ── DB 연결 확인 (서버 시작 시 호출 가능) ────────────────
async def check_db_connection() -> bool:
    """PostgreSQL + pgvector 확장 설치 여부 확인"""
    try:
        async with AsyncSessionLocal() as session:
            # 기본 연결 확인
            await session.execute(text("SELECT 1"))

            # pgvector 확장 확인
            result = await session.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            )
            if not result.fetchone():
                print("pgvector 확장이 설치되지 않았습니다. init.sql 실행 필요")
                return False
        
        print("DB 연결 확인 완료 (PostgreSQL + pgvector)")
        return True

    except Exception as e:
        print(f"DB 연결 확인 실패: {e}")
        return False