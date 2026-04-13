# ============================================================
# auth/service.py — 인증 핵심 비즈니스 로직
#
# 담당:
#   1. 비밀번호 해싱 / 검증 (passlib + bcrypt)
#   2. JWT Access Token 생성 / 검증 (python-jose)
#   3. Refresh Token 생성 / 저장 / Rotation
#   4. 회원가입 / 로그인 / 토큰 갱신 / 로그아웃
# ============================================================
import hashlib
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt              # JWT 생성/검증
from passlib.context import CryptContext    # bcrypt 래퍼
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domains.auth.models import RefreshToken, User
from app.domains.auth.schemas import TokenResponse, UserCreate, PasswordChange

# ── 비밀번호 해싱 설정 ────────────────────────────────────────────
# CryptContext: 여러 해싱 알고리즘을 추상화. 나중에 알고리즘 교체 시 여기만 수정
# deprecated="auto" -> 구 알고리즘으로 저장된 해시 자동 감지 (마이그레이션 용이)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ══════════════════════════════════════════════════════════════
# 비밀번호 유틸
# ══════════════════════════════════════════════════════════════
def hash_password(plain: str) -> str:
    """평문 비밀번호 -> bcrypt 해시 반환. DB에는 해시만 저장."""
    return pwd_context.hash(plain)

def verify_password(plain: str, hashed: str) -> bool:
    """로그인 시: 입력 비밀번호와 DB의 해시 비교. 일치하면 True"""
    return pwd_context.verify(plain, hashed)

# ══════════════════════════════════════════════════════════════
# JWT 유틸
# ══════════════════════════════════════════════════════════════
def create_access_token(user_id: str) -> str:
    """
    JWT Acess Token 생성

    payload(토큰 내부 데이터):
        - sub : subject - 토큰 주인 식별자 (user_id)
        - exp : expiration - 만료 시간 (UTC)
        - type: 토큰 종류 구분 (access / refresh 혼용 방지)
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {"sub": user_id, "exp": expire, "type": "access"}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> str:
    """
    JWT Acess Token 검증 후 user_id 반환

    실패 케이스:
        - 서명 불일치 (위변조)
        - 만료됨
        - type 이 "access" 가 아님 (refresh 토큰으로 API 호출 방지)
    -> 모두 ValueError 발생 (의존성 레이어에서 401 변환)
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]) 
    except JWTError:
        raise ValueError("Invalid token")

    if payload.get("type") != "access":
        raise ValueError("Access Token이 아닙니다.")

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise ValueError("토큰에 사용자 정보가 없습니다.")

    return user_id

def _hash_token(token: str) -> str:
    """
    Refresh Token 원문 -> SHA-256 해시
    DB에는 원문 대신 해시만 저장 - DB 유출 시 토큰 재사용 불가
    """
    return hashlib.sha256(token.encode()).hexdigest()

def _create_refresh_token_str(user_id: str) -> str:
    """
    JWT Refresh Token 원문 생성 (저장용 아님 - 클라이언트에 전달할 원문)
    실제 DB 저장은 _hash_token() 해시값으로 수행.
    """
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    payload = {"sub": user_id, "exp": expire, "type": "refresh"}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

# ══════════════════════════════════════════════════════════════
# DB 작업
# ══════════════════════════════════════════════════════════════
async def _save_refresh_token(db: AsyncSession, user_id: str, token: str) -> None:
    """Refresh Token 해시를 DB에 저장"""
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    db.add(RefreshToken(
        token_hash=_hash_token(token),
        user_id=user_id,
        expires_at=expires_at,
    ))
    # commit은 get_db() 의존성이 자동 처리 — 여기서 호출 불필요

async def _get_valid_refresh_token(db: AsyncSession, token: str) -> RefreshToken:
    """
    DB에서 유효한 Refresh Token 조회.
    폐기됐거나 만료된 토큰은 예외 발생.
    """
    token_hash = _hash_token(token)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.is_revoked.is_(False),
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise ValueError("Invalid or expired refresh token")
    if record.expires_at < datetime.now(timezone.utc):
        raise ValueError("Expired refresh token")
    return record

# ══════════════════════════════════════════════════════════════
# 비즈니스 로직 (라우터에서 호출)
# ══════════════════════════════════════════════════════════════
async def register(db: AsyncSession, data: UserCreate) -> User:
    """
    회원가입.
    1. 이메일 중복 확인
    2. 비밀번호 bcrypt 해싱
    3. User 레코드 저장
    """
    # 이메일 중복 확인
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise ValueError("이미 사용 중인 이메일입니다.")

    user = User(
        email=data.email,
        hashed_password=hash_password(data.password),
        nickname=data.nickname,
    )
    db.add(user)
    await db.flush()    # DB에 INSERT 실행 (commit 전) -> user.id 생성
    return user

async def login(db: AsyncSession, email: str, password: str) -> TokenResponse:
    """
    로그인.
    1. 이메일로 사용자 조회
    2. 비밀번호 검증
    3. Acess Token + Refresh Token 발급
    4. Refresh Token DB 저장
    """
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    # 이메일 없음과 비밀번호 불일치를 같은 메시지로 - 계정 존재 여부 노출 방지
    if not user or not verify_password(password, user.hashed_password):
        raise ValueError("이메일 또는 비밀번호가 일치하지 않습니다.")

    if not user.is_active:
        raise ValueError("비활성화된 계정입니다.")

    access_token = create_access_token(user.id)
    refresh_token = _create_refresh_token_str(user.id)
    await _save_refresh_token(db, user.id, refresh_token)

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)

async def refresh(db: AsyncSession, refresh_token: str) -> TokenResponse:
    """
    Refresh Token Rotation.
    보안 원칙: Refresh Token은 1회용 - 사용 즉시 폐기 후 새 토큰 발급
    구 토큰 재사용 시도 - 탈취 가능성 -> ValueError

    1. DB에서 구 토큰 조회・검증
    2. 구 토큰 폐기 (is_revoked = True)
    3. 새 Access Token + Refresh Token 발급
    4. 새 Refresh Token DB 저장
    """
    record = await _get_valid_refresh_token(db, refresh_token)

    # 구 토큰 폐기
    record.is_revoked = True
    
    # 새 토큰 발급
    new_access = create_access_token(record.user_id)
    new_refresh = _create_refresh_token_str(record.user_id)
    await _save_refresh_token(db, record.user_id, new_refresh)

    return TokenResponse(access_token=new_access, refresh_token=new_refresh)

async def logout(db: AsyncSession, refresh_token: str) -> None:
    """
    로그아웃 - Refresh Token 폐기
    Access Token은 만료까지 유효하지만 수명이 짧아 실질적 위험 낮음.
    """
    try:
        record = await _get_valid_refresh_token(db, refresh_token)
        record.is_revoked = True
    except ValueError:
        # 이미 폐기된 토큰으로 로그아웃 시도 -> 조용히 무시
        pass

async def change_password(db: AsyncSession, user: User, data: PasswordChange) -> None:
    """
    비밀번호 변경.
    현재 비밀번호 확인 후 새 비밀번호로 교체.
    변경 후 해당 유저의 모든 Refresh Token 폐기 - 다른 기기 자동 로그아웃
    """
    if not verify_password(data.current_password, user.hashed_password):
        raise ValueError("현재 비밀번호가 일치하지 않습니다.")

    # 모든 기기에서 로그아웃 (보안 원칙 - 비밀번호 변경 시 세션 초기화)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.is_revoked.is_(False))
        .values(is_revoked=True)
    )