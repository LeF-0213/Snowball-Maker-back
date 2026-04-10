 # ============================================================
# auth/dependencies.py — FastAPI 의존성 주입
#
# 역할:
#   - Authorization 헤더에서 JWT 추출 → 검증 → User 객체 반환
#   - 다른 모든 도메인 라우터에서 import해서 사용:
#       async def endpoint(user: User = Depends(get_current_user)):
#- Depends(get_current_user) 한 줄이 JWT 추출 → 검증 → DB 조회 → User 반환을 전부 처리
# - 401 vs 403 구분 — 401은 "누구인지 모름", 403은 "누군지 알지만 권한 없음"
# ============================================================
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.auth.models import User
from app.domains.auth.service import decode_access_token

# OAuth2PasswordBearer:
# - 요청의 Authorization 헤더에서 "Bearer <token>" 형식으로 토큰 추출
# - tokenUrl은 Swagger UI에서 자물쇠 버튼 클릭 시 로그인 요청을 보낼 경로
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

async def get_current_user(
    token: str = Depends(oauth2_scheme),    # 헤더에서 토큰 자동 추출
    db: AsyncSession = Depends(get_db),    # DB 세션 자동 주입 
) -> User:
    """
    JWT 검증 후 현재 로그인 사용자 반환.

    사용법 (다른 도메인 라우터에서):
        from app.domains.auth.dependencies import get_current_user

        @router.get("/me")
        async def my_endpoint(user: User = Depends(get_current_user)):
            return user # 검증 완료된 객체
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="인증 정보가 유효하지 않습니다",
        headers={"WWW-Authenticate": "Bearer"}, # OAuth2 표준 - 클라이언트에 재인증 요청
    )

    try:
        user_id = decode_access_token(token) # 서명 검증 + 만료 확인
    except ValueError:
        raise credentials_exception

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise credentials_exception # 탈퇴한 사용자 등

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="비활성화된 계정입니다",
        )

    return user

# ── 관리자 전용 의존성 ─────────────────────────────────────────
async def get_admin_user(user: User = Depends(get_current_user)) -> User:
    """
    관리자 엔드포인트에서 사용.
        async def admin_endpoint(user: User = Depends(get_admin_user)):
    """
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="관리자 권한이 필요합니다.",
        )
    return user