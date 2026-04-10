# ============================================================
# auth/schemas.py — 인증 API 입출력 스키마
#
# Pydantic v2 모델: FastAPI가 요청/응답 JSON을 자동 검증·직렬화
# DB ORM 모델(models.py)과 분리 — API 규격 변경이 DB에 영향 없게
# ============================================================
from pydantic import BaseModel, EmailStr, Field, field_validator

# ── 회원가입 요청 스키마 ────────────────────────────────
class UserCreate(BaseModel):
    email: EmailStr                     # pydantic이 이메일 형식 자동 검증
    password: str = Field(min_length=8) # 최소 8자 강제
    nickname: str | None = Field(default=None, max_length=50)

    @field_validator("password")
    @classmethod
    def password_complexity(cls, v: str) -> str:
        """숫자 + 영문 최소 1자씩 포함 강제"""
        if not any(c.isdigit() for c in v):
            raise ValueError("비밀번호에 숫자가 포함되어야 한다.")
        if not any(c.isalpha() for c in v):
            raise ValueError("비밀번호에 영문이 포함되어야 한다.")
        return v

# ── 로그인 요청 스키마 ────────────────────────────────
class UserLogin(BaseModel):
    email: EmailStr
    password: str

# ── 비밀번호 변경 요청 ───────────────────────────────
class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)

# ── 사용자 정보 응답 ───────────────────────────────
# 클라이언트에게 돌려줄 때 hashed_password는 절대 포함 금지
class UserResponse(BaseModel):
    id: str
    email: str
    nickname: str | None
    is_active: bool
    is_admin: bool

    # Pydantic v2에서 ORM 모델(SQLAlchemy 객체)를 직접 받아 변환 허용
    model_config = {"from_attributes": True}

# ── 토큰 응답 (로그인・토큰 갱신 공통) ────────────────────────────────────────────
class TokenResponse(BaseModel):
    access_token: str           # 짧은 수명 (기본 30분) - Authorization 헤더에 사용
    refresh_token: str          # 긴 수명 (기본 30일) - HttpOnly 쿠기 또는 별도 저장 권장
    token_type: str = "bearer"

# ── Refresh Token 갱신 요청 ─────────────────────────────────────
class TokenRefreshRequest(BaseModel):
    refresh_token: str