# ============================================================
# ledger/models.py — 가계부 ORM 모델
#
# 테이블:
#   - transactions: 수입/지출 거래 내역
#
# 설계 원칙:
#   - user_id 기준 완전 격리 (서비스 레이어에서 항상 user_id 조건 필수)
#   - receipt_image, ocr_raw_text는 OCR 도메인이 채움 — 여기서는 NULL 허용만 선언
#   - source 컬럼은 init.sql ALTER로 추가됨 ('manual' | 'ocr' | 'brokerage_sync')
#   - brokerage_account_id는 증권사 연동 시 사용 (NULL 허용)
# ============================================================
from datetime import datetime, date
from sqlalchemy import String, Numeric, Date, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, server_default=func.get_uuid_v7()
    )
    # ON DELETE CASCADE: 유저 탈퇴 시 해당 유저의 모든 거래 내역 자동 삭제
    user_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # NUMERIC(15, 2): 최대 999조, 소수점 2자리까지 표현 (원화 기준 충분)
    amount: Mapped[float] = mapped_column(Numeric(15, 2), nullable=False)
    # CHECK 제약은 init.sql에 있음 - ORM에서는 Literal 스키마로 검증
    transaction_type: Mapped[str] = mapped_column(String(10), nullable=False) # "income" | "expense"
    category: Mapped[str | None] = mapped_column(String(100))       # 예: '식비', '교통', '월급'
    description: Mapped[str | None] = mapped_column(Text)          # 자유 메모

    # 실제 거래 발생일 (created_at과 다를 수 있음 - 과거 날짜 소급 입력 허용)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)

    # OCR 도메인이 기록 - ledger 도메인은 읽기만 함
    receipt_image: Mapped[str | None] = mapped_column(Text) # MinIO 저장 경로
    ocr_raw_text: Mapped[str | None] = mapped_column(Text) # OCR 추출 원문 (학습 데이터 원본)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
        # onupdate 없음 - 생성일은 변경 불가
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(), # PATCH 시 자동갱신
        nullable=False,
    )