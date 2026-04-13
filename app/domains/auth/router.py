# ============================================================
# auth/router.py — 인증 API 엔드포인트
#
# 엔드포인트:
#   POST /api/auth/register       회원가입
#   POST /api/auth/login          로그인
#   POST /api/auth/refresh        Access Token 갱신
#   POST /api/auth/logout         로그아웃
#   GET  /api/auth/me             내 정보 조회
#   PATCH /api/auth/me/password   비밀번호 변경
# ============================================================
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.auth import service
from app.domains.auth.dependencies import get_current_user
from app.domains.auth.models import User
from app.domains.auth.schemas import (
    PasswordChange,
    TokenRefreshRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
)

router = APIRouter()

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, db: AsyncSession = Depends(get_db)):
    """
    회원가입.
    성공 시 201반환 - 200이 아닌 이유: 새 리소스 생성을 명시적으로 표현
    """
    try:
        user = await service.register(db, data)
    except ValueError as e:
        # service에서 발생한 비즈니스 규칙 위반 -> 400으로 변환
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return user # UserResponse.model_validate(user) 자동 수행 (from_attributes=True)

@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),  # Swagger 자물쇠 연동용 (username = 이메일)
    db: AsyncSession = Depends(get_db),
):
    """
    로그인.
    OAuth2PasswordRequestForm 사용: Swagger Authorize 버튼에서 username/password로 직접 로그인 가능.
    username 필드 = 이메일 주소로 사용.
    성공 시 access_token + refresh_token 반환.
    실패 시 401 - 이메일/비밀번호 불일치 구분 없이 동일 메시지
    """
    try:
        return await service.login(db, form_data.username, form_data.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))

@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: TokenRefreshRequest, db: AsyncSession = Depends(get_db)):
    """
    Access Token 갱신.
    Refresh Token을 보내면 새 Access Token + 새 Refresh Token 반환 (Rotation).
    """
    try:
        return await service.refresh(db, data.refresh_token)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: TokenRefreshRequest, db: AsyncSession = Depends(get_db)):
    """
    로그아웃 - Refresh Token 폐기.
    204: 응답 본문 없음 (성공했지만 반환할 데이터 없음)
    """
    await service.logout(db, data.refresh_token)

@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)):
    """
    내 정보 조회
    get_current_user가 JWT 검증 -> DB 조회까지 처리 - 여기서는 반환만
    """
    return user

@router.patch("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: PasswordChange,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
): 
    """비밀번호 변경 - 성공 시 모든 기기 자동 로그아웃"""
    try:
        await service.change_password(db, user, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


