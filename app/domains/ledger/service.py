# ============================================================
# ledger/service.py — 가계부 비즈니스 로직
#
# 설계 원칙:
#   1. 모든 쿼리에 user_id 조건 필수
#      → 타 유저 ID로 직접 접근 시 404 반환 (403 아님 — 존재 자체 노출 방지)
#   2. 404 처리는 ValueError로 올리고, router에서 HTTPException으로 변환
#      → service는 HTTP를 모름 (테스트 용이성, 재사용성)
#   3. commit은 get_db() 의존성이 자동 처리 — 여기서 호출하지 않음
#      → flush()만 호출해 INSERT를 DB에 전달하고 id, created_at을 받아옴
# ============================================================
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.ledger.models import Transaction
from app.domains.ledger.schemas import TransactionCreate, TransactionUpdate

async def create_transaction(
    db: AsyncSession, user_id: str, data: TransactionCreate
) -> Transaction:
    tx = Transaction(
        user_id=user_id,
        amount=data.amount,
        transaction_type=data.transaction_type,
        category=data.category,
        description=data.description,
        transaction_date=data.transaction_date,
    )
    db.add(tx)
    # flush: DB에 INSERT를 보내 id, created_at을 받아옴
    # commit은 하지 않음 - get_db()가 요청 완료 후 자동 commit
    await db.flush()
    return tx

async def get_transactions(
    db: AsyncSession,
    user_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
) -> list[Transaction]:
    stmt = (
        select(Transaction)
        .where(Transaction.user_id == user_id)     # 본인 데이터만 - 이 조건 절대 생략 금지
    )

    # 파라미터가 있을 때만 조건 추가 (None이면 전체 조회)
    if start_date:
        stmt = stmt.where(Transaction.transaction_date >= start_date)
    if end_date:
        stmt = stmt.where(Transaction.transaction_date <= end_date)
    if transaction_type:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)

    # idx_transaction_user_date 인덱스 활용 (init.sql: user_id, transaction_date DESC)
    stmt = stmt.order_by(Transaction.transaction_date.desc())

    result = await db.execute(stmt)
    return list(result.scalars().all())

async def get_transaction(
    db: AsyncSession, user_id: str, transaction_id: str
) -> Transaction:
    """
    단건 조회. user_id 조건으로 타 우져 소유 항목 접근 차단.
    없으면 ValueError -> router에서 404 변환.
    403(권한 없음) 대신 404를 쓰느느 이유: 해당 ID의 데이터 존재 여부 자체를 노출하지 않기 위함
    """
    result = await db.execute(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id,
        )
    )
    tx = result.scalar_one_or_none()
    if not tx:
        raise ValueError("거래 내역을 찾을 수 없습니다.")
    return tx

async def update_transaction(
    db: AsyncSession, user_id: str, transaction_id: str, data: TransactionUpdate
) -> None:
    tx = await get_transaction(db, user_id, transaction_id)
    
    # exclude_none=True: 클라이언트가 보내지 않은 필드(None)은 덮어쓰지 않음
    # 예: {"amount": 5000} 만 보내면 transaction_type, category 등은 기존 값 유지
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(tx, field, value)

    # SQLAlchemy가 변경된 필드를 감지(dirty tracking) -> flush 시 UPDATE 쿼리 자동 생성
    await db.flush()
    return tx

async def delete_transaction(
    db: AsyncSession, user_id: str, transaction_id: str
) -> None:
    tx = await get_transaction(db, user_id, transaction_id)
    await db.delete(tx)
    # flush 불필요 - get_db()의 commit 시 DELETE 실행