# ============================================================
# core/router.py — 전체 도메인 라우터 등록
#
# 등록 순서 원칙:
#   - auth 최우선 (다른 모든 도메인이 get_current_user를 의존)
#   - 이후 도메인 간 의존성 없으므로 기능 완성 순서대로 추가
#
# prefix 규칙:
#   - /api/{도메인명} 통일
#   - 버전 관리 필요 시: /api/v1/{도메인명} (현재 미적용)
# ============================================================
from fastapi import FastAPI

def register_routers(app: FastAPI) -> None:
    # ── 2단계: 인증 ───────────────────────────────────────────────
    from app.domains.auth.router import router as auth_router
    app.include_router(auth_router, prefix="/api/auth", tags=["Auth"])

    # ── 3단계: 가계부 ─────────────────────────────────────────────
    from app.domains.ledger.router import router as ledger_router
    app.include_router(ledger_router, prefix="/api/ledger", tags=["Ledger"])

    # ── 6단계: 복리 계산기 ────────────────────────────────────────
    # from app.domains.calculator.router import router as calculator_router
    # app.include_router(calculator_router, prefix="/api/calculator", tags=["Calculator"])

    # ── 6단계: 절세 계산기 ────────────────────────────────────────
    # from app.domains.tax.router import router as tax_router
    # app.include_router(tax_router, prefix="/api/tax", tags=["Tax"])

    # ── 8단계: OCR ────────────────────────────────────────────────
    # from app.domains.ocr.router import router as ocr_router
    # app.include_router(ocr_router, prefix="/api/ocr", tags=["OCR"])

    # ── 9단계: AI 코치 ────────────────────────────────────────────
    # from app.domains.ai_coach.router import router as ai_coach_router
    # app.include_router(ai_coach_router, prefix="/api/ai-coach", tags=["AI Coach"])

    # ── 이후 단계 ─────────────────────────────────────────────────
    # from app.domains.goals.router import router as goals_router
    # app.include_router(goals_router, prefix="/api/goals", tags=["Goals"])

    # from app.domains.health.router import router as health_router
    # app.include_router(health_router, prefix="/api/health", tags=["Health"])

    # from app.domains.risk.router import router as risk_router
    # app.include_router(risk_router, prefix="/api/risk", tags=["Risk"])

    # from app.domains.market.router import router as market_router
    # app.include_router(market_router, prefix="/api/market", tags=["Market"])

    # from app.domains.dividends.router import router as dividends_router
    # app.include_router(dividends_router, prefix="/api/dividends", tags=["Dividends"])

    # from app.domains.social.router import router as social_router
    # app.include_router(social_router, prefix="/api/social", tags=["Social"])

    # from app.domains.character.router import router as character_router
    # app.include_router(character_router, prefix="/api/character", tags=["Character"])

    # from app.domains.rl.router import router as rl_router
    # app.include_router(rl_router, prefix="/api/rl", tags=["RL"])

    # from app.domains.brokerage.router import router as brokerage_router
    # app.include_router(brokerage_router, prefix="/api/brokerage", tags=["Brokerage"])

    # from app.domains.admin.router import router as admin_router
    # app.include_router(admin_router, prefix="/api/admin", tags=["Admin"])