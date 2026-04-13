# ============================================================
# core/lifespan.py — FastAPI 앱 시작/종료 이벤트
#
# 역할:
#   - 서버 시작 시 (yield 전): 인프라 연결 확인
#   - 서버 종료 시 (yield 후): 정리 작업 (현재는 없음)
#
# 추후 추가 예정:
#   - Redis 연결 확인
#   - MinIO 버킷 존재 여부 확인
#   - Celery worker 헬스체크
# ============================================================

from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.database import check_db_connection

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ⎯ 시작 시 DB 연결 확인 ⎯
    await check_db_connection() # PostgreSQL + pgvector 연결 확인
    yield
    # ⎯ 종료 시 ⎯