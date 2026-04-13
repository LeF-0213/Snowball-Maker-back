# ============================================================
# ledger/router.py — 가계부 API 엔드포인트
#
# 엔드포인트:
#   POST   /api/ledger                    거래 생성          → 201
#   GET    /api/ledger                    거래 목록 조회     → 200
#   GET    /api/ledger/{transaction_id}   거래 단건 조회     → 200
#   PATCH  /api/ledger/{transaction_id}   거래 수정          → 200
#   DELETE /api/ledger/{transaction_id}   거래 삭제          → 204
#
# 인증:
#   모든 엔드포인트에 Depends(get_current_user) → JWT 없거나 만료 시 자동 401
#   get_current_user는 auth/dependencies.py — ledger 도메인의 유일한 외부 import 허용 대상
#
# 에러 처리 원칙:
#   service의 ValueError → router에서 HTTPException 변환
#   service는 HTTP 상태코드를 모르게 유지 (테스트 용이성)
# ============================================================
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.auth.dependencies import get_current_user
from app.domains.auth.models import User
from app.domains.ledger import service
from app.domains.ledger.schemas import TransactionCreate, TransactionUpdate, TransactionResponse

router = APIRouter()

@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    data: TransactionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    거래 내역 생성.
    201 반환 이유: 200(OK)과 달리 새 리소스 생성을 명시적으로 표현.
    """
    return await service.create_transaction(db, user.id, data)

@router.get("", response_model=list[TransactionCreate])
async def get_transactions(
    # Query 파라미터 예시: /api/ledger?start_date=2024-01-01&end_date=2024-01-31&transaction_type=expense
    start_date: date | None = Query(default=None, description="조회 시작일 (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description='조회 종료일 (YYYY-MM-DD)'),
    transaction_type: str | None = Query(
        default=None,
        pattern="^(income|expense)$", # 라우터 레벨 1차 검증
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """거래 목록 조회, 필터 없으면 전체 반환 (최신순)"""
    return await service.get_transactions(db, user.id, start_date, end_date, transaction_type)

@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await service.get_transaction(db, user.id, transaction_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

@router.patch("/{transaction_id}", response_model=TransactionResponse)
async def update_transaction(
    transaction_id: str,
    data: TransactionUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
): 
    """
    부분 수정 (PATCH).
    보낸 필드만 변경, 나머지는 기존 값 유지
    전체 교체가 필요하면 PUT으로 별도 구현 (현재 미지원).
    """
    try:
        return await service.update_transaction(db, user.id, transaction_id, data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    거래 삭제.
    204 반환 이유: 삭제 성공 시 반활할 데이터 없음을 명시.
    소프트 딜리트(is_deleted 플래그) 미사용 - 완전 삭제.
    """
    try:
        await service.delete_transaction(db, user.id, transaction_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


