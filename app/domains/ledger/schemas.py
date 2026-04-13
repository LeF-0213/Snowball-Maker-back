# ============================================================
# ledger/schemas.py — 가계부 API 입출력 스키마
#
# 역할:
#   - ORM 모델(models.py)과 API 규격을 분리
#     → DB 컬럼이 바뀌어도 API 응답 형태는 여기서만 제어
#   - 입력 유효성 검사는 여기서 처리 → service.py에서 중복 검증 불필요
#
# Pydantic v2 주의:
#   - Optional 대신 `X | None` 사용
#   - from_attributes=True 가 있어야 ORM 객체 직렬화 가능
# ============================================================
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field

# ── 생성 요청 ────────────────────────────────────────────────
class TransactionCreate(BaseModel):
    amount: Decimal = Field(gt=0)                   # 0 초과만 허용 - 음수・0 입력 시 422
    transaction_type: Literal["income", "expense"]  # 그 외 값 입력 시 422 자동 반환
    category: str | None = Field(default=None, max_length=100)
    description: str | None = None
    transaction_date: date                          # "2024-01-15" 형식 - 과거 날짜 허용

# ── 수정 요청 ────────────────────────────────────────────────
# PUT(전체 교체)이 아닌 PATCH(부분 수정) -> 모든 필드 Optional
# model_dump(exclude_none=True)로 None인 필드는 UPDATE 대상에서 제외
class TransactionUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0)
    transaction_type: Literal["income", "expense"] | None = None
    category: str | None = Field(default=None, max_length=100)
    description: str | None = None
    transaction_date: date | None = None

# ── 응답 ────────────────────────────────────────────────
# receipt_image 포함 - 프론트에서 영수증 이미지 미리보기에 사용
# ocr_raw_text 제외 - 내부 학습 데이터용, 클라이언트에 노출 불필요
class TransactionResponse(BaseModel):
    id: str
    user_id: str
    amount: Decimal
    transaction_type: str
    category: str | None
    description: str | None
    transaction_date: date
    receipt_image: str | None
    created_at: datetime
    updated_at: datetime

    # from_attributes=True: SQLAlchemy ORM 객체를 dict 변환 없이 직접 직렬화
    # 없으면 "Input should be a valid dictionary" 에러
    model_config = {"from_attributes": True}