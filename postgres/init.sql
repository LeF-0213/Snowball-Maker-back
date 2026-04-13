-- ============================================================
-- 스노우볼 메이커 — PostgreSQL init.sql v3
-- 총 테이블: 31개
-- ============================================================

-- 확장 설치
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- ── UUID v7 생성 함수 ─────────────────────────────────────
CREATE OR REPLACE FUNCTION gen_uuid_v7()
RETURNS UUID AS $$
DECLARE
  unix_ts_ms BIGINT;
  hex_ts     TEXT;
  uuid_str   TEXT;
BEGIN
  unix_ts_ms := (EXTRACT(EPOCH FROM clock_timestamp()) * 1000)::BIGINT;
  hex_ts     := lpad(to_hex(unix_ts_ms), 12, '0');
  uuid_str   := hex_ts
             || '7'
             || lpad(to_hex((random() * x'FFF'::int)::int), 3, '0')
             || lpad(to_hex((random() * x'3FFF'::int + x'8000'::int)::int), 4, '0')
             || lpad(to_hex((random() * x'FFFFFFFFFFFF'::bigint)::bigint), 12, '0');
  RETURN CAST(
    substring(uuid_str, 1, 8)  || '-' ||
    substring(uuid_str, 9, 4)  || '-' ||
    substring(uuid_str, 13, 4) || '-' ||
    substring(uuid_str, 17, 4) || '-' ||
    substring(uuid_str, 21, 12)
  AS UUID);
END;
$$ LANGUAGE plpgsql;


-- ============================================================
-- #01  users
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id                UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    email             VARCHAR(255) NOT NULL UNIQUE,
    hashed_password   TEXT        NOT NULL,
    nickname          VARCHAR(100),
    is_active         BOOLEAN     NOT NULL DEFAULT TRUE,
    is_admin          BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #02  refresh_tokens
-- ============================================================
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id          UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id     UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash  TEXT        NOT NULL UNIQUE,
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked     BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens(user_id);

-- ============================================================
-- #03  transactions (가계부)
-- ============================================================
CREATE TABLE IF NOT EXISTS transactions (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount          NUMERIC(15,2) NOT NULL,
    transaction_type VARCHAR(10) NOT NULL CHECK (transaction_type IN ('income','expense')),
    category        VARCHAR(100),
    description     TEXT,
    transaction_date DATE        NOT NULL,
    receipt_image   TEXT,       -- MinIO 경로
    ocr_raw_text    TEXT,       -- OCR 원본 결과
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_transactions_user_date ON transactions(user_id, transaction_date DESC);

-- ============================================================
-- #04  rate_presets (복리계산기 프리셋)
-- ============================================================
CREATE TABLE IF NOT EXISTS rate_presets (
    id                  UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    name                VARCHAR(100) NOT NULL,
    category            VARCHAR(50),
    expected_rate       NUMERIC(6,4),
    risk_level          VARCHAR(20),
    -- (버핏 원칙 1·2·3)
    sharpe_ratio        NUMERIC(8,4),          -- 샤프비율 (원칙 2)
    max_drawdown        NUMERIC(6,4),          -- 최대 낙폭 (원칙 1)
    annual_volatility   NUMERIC(6,4),          -- 연간 변동성 (원칙 2)
    ter_pct             NUMERIC(6,4),          -- 총비용비율 (원칙 2)
    correlation_group   VARCHAR(50),           -- 상관계수 그룹 (원칙 3)
    -- 이 프리셋이 어느 계좌 유형에 적합한지 (복수 가능 → JSONB 배열)
    -- 값: isa_general | isa_mid | isa_simple | pension | irp | cma_rp | cma_mmf | housing_saving | dc | general
    account_fit         JSONB       NOT NULL DEFAULT '[]',
    is_active           BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #05  user_risk_profiles
-- ============================================================
CREATE TABLE IF NOT EXISTS user_risk_profiles (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    risk_score      INTEGER     CHECK (risk_score BETWEEN 1 AND 10),
    profile_type    VARCHAR(50),
    preset_id       UUID        REFERENCES rate_presets(id),
    current_seed    NUMERIC(15,2) DEFAULT 0,   -- 현재 투자 원금
    -- 사용자가 보유 중인 계좌 유형 목록
    -- 값: isa_general | isa_mid | isa_simple | pension | irp | cma_rp | cma_mmf | housing_saving | dc | general
    account_types   JSONB       NOT NULL DEFAULT '[]'
    answers         JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #06  investment_goals
-- ============================================================
CREATE TABLE IF NOT EXISTS investment_goals (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           VARCHAR(200) NOT NULL,
    target_amount   NUMERIC(15,2) NOT NULL,
    current_amount  NUMERIC(15,2) NOT NULL DEFAULT 0,
    target_date     DATE,
    monthly_deposit NUMERIC(15,2),
    expected_rate   NUMERIC(6,4),
    status          VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_investment_goals_user_id ON investment_goals(user_id);

-- ============================================================
-- #07  life_goals
-- ============================================================
CREATE TABLE IF NOT EXISTS life_goals (
    id                      UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id                 UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_type              VARCHAR(50) NOT NULL,
    title                   VARCHAR(200),
    target_date             DATE,
    estimated_cost          NUMERIC(15,2),
    monthly_saving_required NUMERIC(15,2),
    rl_rebalancing_points   JSONB,     -- RL-C1 리밸런싱 포인트
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #08  health_scores (재무 건강 점수)
-- ============================================================
CREATE TABLE IF NOT EXISTS health_scores (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    total_score     INTEGER     CHECK (total_score BETWEEN 0 AND 100),
    savings_score   INTEGER,
    debt_score      INTEGER,
    investment_score INTEGER,
    emergency_score INTEGER,
    calculated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_health_scores_user_id ON health_scores(user_id);

-- ============================================================
-- #09  mission_progress
-- ============================================================
CREATE TABLE IF NOT EXISTS mission_progress (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mission_code    VARCHAR(50) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'in_progress',
    progress_pct    INTEGER     DEFAULT 0,
    completed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, mission_code)
);

-- ============================================================
-- #10  tax_config (절세 설정)
-- ============================================================
CREATE TABLE IF NOT EXISTS tax_config (
    id                  UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id             UUID        NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    annual_income       NUMERIC(15,2),
    -- 연금저축
    pension_savings     NUMERIC(15,2),           -- 연금저축 납입 잔액 (세액공제 한도 600만)
    -- IRP
    irp_balance         NUMERIC(15,2),           -- IRP 납입 잔액 (세액공제 합산 900만)
    -- ISA (유형별 구분)
    isa_type            VARCHAR(20),             -- 'isa_general' | 'isa_mid' | 'isa_simple'
    isa_balance         NUMERIC(15,2),           -- ISA 납입 잔액 (연 2000만 한도)
    isa_open_date       DATE,                    -- ISA 개설일 (5년 의무 보유 만기 계산용)
    -- CMA
    cma_rp_balance      NUMERIC(15,2),           -- CMA RP 잔액 (비상금 운용)
    cma_mmf_balance     NUMERIC(15,2),           -- CMA MMF 잔액
    -- 주택청약종합저축
    housing_saving_balance NUMERIC(15,2),        -- 주택청약 납입 잔액 (소득공제 한도 240만)
    -- 퇴직연금 DC형
    dc_balance          NUMERIC(15,2),           -- DC형 적립 잔액
    -- 비과세 해외펀드
    overseas_fund_balance NUMERIC(15,2),         -- 비과세 해외펀드 잔액
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #11  user_events (추천 이벤트 로그)
-- ============================================================
CREATE TABLE IF NOT EXISTS user_events (
    id          UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id     UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_type  VARCHAR(100) NOT NULL,
    payload     JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_user_events_user_id ON user_events(user_id, created_at DESC);

-- ============================================================
-- #12  recommendation_feedback
-- ============================================================
CREATE TABLE IF NOT EXISTS recommendation_feedback (
    id                  UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id             UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recommendation_type VARCHAR(100) NOT NULL,
    rating              INTEGER     CHECK (rating BETWEEN 1 AND 5),
    comment             TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #13  celery_task_results
-- ============================================================
CREATE TABLE IF NOT EXISTS celery_task_results (
    id          UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    task_id     VARCHAR(255) NOT NULL UNIQUE,
    task_name   VARCHAR(255),
    status      VARCHAR(20),
    result      JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #14  rag_documents (pgvector 1536차원)
-- ============================================================
CREATE TABLE IF NOT EXISTS rag_documents (
    id          UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    title       VARCHAR(500),
    content     TEXT        NOT NULL,
    source      VARCHAR(200),
    doc_type    VARCHAR(50),
    embedding   VECTOR(1536),
    metadata    JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_rag_documents_embedding
    ON rag_documents USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- ============================================================
-- #15  challenges (소셜 챌린지)
-- ============================================================
CREATE TABLE IF NOT EXISTS challenges (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    title           VARCHAR(200) NOT NULL,
    description     TEXT,
    challenge_type  VARCHAR(50),
    target_amount   NUMERIC(15,2),
    duration_days   INTEGER,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #16  character_types
-- ============================================================
CREATE TABLE IF NOT EXISTS character_types (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    code            VARCHAR(50) NOT NULL UNIQUE,
    name            VARCHAR(100) NOT NULL,
    description     TEXT,
    icon_url        TEXT
);

-- ============================================================
-- #17  character_stages
-- ============================================================
CREATE TABLE IF NOT EXISTS character_stages (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    character_type_id UUID      NOT NULL REFERENCES character_types(id),
    stage_number    INTEGER     NOT NULL,
    name            VARCHAR(100),
    required_points INTEGER,
    image_url       TEXT,
    UNIQUE(character_type_id, stage_number)
);

-- ============================================================
-- #18  user_points
-- ============================================================
CREATE TABLE IF NOT EXISTS user_points (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    total_points    INTEGER     NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #19  point_transactions
-- ============================================================
CREATE TABLE IF NOT EXISTS point_transactions (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    points          INTEGER     NOT NULL,
    reason          VARCHAR(200),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_point_transactions_user_id ON point_transactions(user_id);

-- ============================================================
-- #20  user_characters
-- ============================================================
CREATE TABLE IF NOT EXISTS user_characters (
    id                  UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id             UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    character_type_id   UUID        NOT NULL REFERENCES character_types(id),
    current_stage       INTEGER     NOT NULL DEFAULT 1,
    is_active           BOOLEAN     NOT NULL DEFAULT FALSE,
    acquired_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, character_type_id)
);

-- ============================================================
-- #21  character_growth_log
-- ============================================================
CREATE TABLE IF NOT EXISTS character_growth_log (
    id                  UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id             UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    character_type_id   UUID        NOT NULL REFERENCES character_types(id),
    from_stage          INTEGER,
    to_stage            INTEGER,
    trigger_reason      VARCHAR(200),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #22  rl_model_predictions
-- ============================================================
CREATE TABLE IF NOT EXISTS rl_model_predictions (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    model_type      VARCHAR(10) NOT NULL CHECK (model_type IN ('A','B','C')),
    prediction_code VARCHAR(20) NOT NULL,  -- RL-A1, RL-B2 등
    result          JSONB       NOT NULL,
    confidence      NUMERIC(5,4),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_rl_predictions_user_id ON rl_model_predictions(user_id, created_at DESC);

-- ============================================================
-- #23  agent_reliability_log
-- ============================================================
CREATE TABLE IF NOT EXISTS agent_reliability_log (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id         UUID        REFERENCES users(id) ON DELETE SET NULL,
    agent_name      VARCHAR(50) NOT NULL,
    scenario_type   VARCHAR(20),           -- simple / parallel / loop
    llm_call_count  INTEGER     DEFAULT 0,
    accuracy_score  NUMERIC(5,4),
    feedback        VARCHAR(10),           -- positive / negative / null
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #24  crash_scenarios (버핏 원칙 1·4)
-- ============================================================
CREATE TABLE IF NOT EXISTS crash_scenarios (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    name            VARCHAR(200) NOT NULL,   -- '닷컴 버블', '코로나 폭락' 등
    start_date      DATE,
    end_date        DATE,
    peak_to_trough  NUMERIC(6,4) NOT NULL,   -- 최대 낙폭 (소수, 예: -0.49)
    recovery_months INTEGER,                 -- 회복까지 걸린 개월 수
    asset_type      VARCHAR(50),             -- 'global_stock', 'korea_stock' 등
    data_source     VARCHAR(100),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- #25  asset_correlations (버핏 원칙 3)
-- ============================================================
CREATE TABLE IF NOT EXISTS asset_correlations (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    asset_a         VARCHAR(100) NOT NULL,
    asset_b         VARCHAR(100) NOT NULL,
    correlation     NUMERIC(5,4) NOT NULL CHECK (correlation BETWEEN -1 AND 1),
    period          VARCHAR(20),            -- '1y', '3y', '5y'
    calculated_at   DATE        NOT NULL,
    data_source     VARCHAR(100),
    UNIQUE(asset_a, asset_b, period, calculated_at)
);
CREATE INDEX IF NOT EXISTS idx_asset_correlations_assets ON asset_correlations(asset_a, asset_b);

-- ============================================================
-- #26  monte_carlo_cache (버핏 원칙 1)
-- ============================================================
CREATE TABLE IF NOT EXISTS monte_carlo_cache (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    cache_key       VARCHAR(255) NOT NULL UNIQUE,  -- 입력 파라미터 해시
    user_id         UUID        REFERENCES users(id) ON DELETE CASCADE,
    simulation_count INTEGER    NOT NULL,
    result          JSONB       NOT NULL,           -- 퍼센타일 분포 등
    expires_at      TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_monte_carlo_expires ON monte_carlo_cache(expires_at);

-- ============================================================
-- #27  ocr_model_versions
-- ============================================================
-- 위치 근거: ocr_training_data 바로 다음. 두 테이블은 항상 함께 쓰이며,
-- Celery 재학습 태스크가 학습 완료 후 여기에 새 버전을 등록한다.
CREATE TABLE IF NOT EXISTS ocr_model_versions (
    id                  UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    version             VARCHAR(20) NOT NULL UNIQUE,   -- 'v1.0', 'v1.1', ...
    base_model          VARCHAR(100) NOT NULL,          -- paddleocr/ppocr_v4_server_det
    training_data_count INTEGER     NOT NULL DEFAULT 0, -- 학습에 사용된 레코드 수
    accuracy_score      NUMERIC(5,4),                   -- 검증셋 CER (Character Error Rate, 낮을수록 좋음)
    model_path          TEXT,                           -- MinIO 저장 경로
    is_active           BOOLEAN     NOT NULL DEFAULT FALSE, -- 현재 서비스 중인 버전
    trained_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
-- 동시에 is_active=TRUE 인 버전은 1개만 허용
CREATE UNIQUE INDEX IF NOT EXISTS idx_ocr_model_active
    ON ocr_model_versions(is_active) WHERE is_active = TRUE;

-- ============================================================
-- #28  ocr_training_data (TrOCR 파인튜닝용)
-- ============================================================
-- 위치 근거: transactions 다음 레이어, RL/에이전트 로그보다 먼저 정의.
-- 사용자가 영수증을 수정하면 이 테이블에 쌓이고, Celery 배치가 주기적으로
-- is_used_training=FALSE 레코드를 수집해 TrOCR 재학습에 활용한다.
CREATE TABLE IF NOT EXISTS ocr_training_data (
    id              UUID        PRIMARY KEY DEFAULT gen_uuid_v7(),
    transaction_id  UUID        REFERENCES transactions(id) ON DELETE SET NULL,
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    image_path      TEXT        NOT NULL,           -- MinIO 경로
    raw_text        TEXT,                           -- 모델이 읽은 원본 텍스트
    corrected_text  TEXT,                           -- 사용자가 수정한 정답 ★ 핵심
    receipt_type    VARCHAR(50),                    -- 'convenience_store' | 'supermarket' | 'restaurant' | 'online' | 'etc'
    quality_score   NUMERIC(4,3),                   -- 데이터 품질 (0.000~1.000)
    is_used_training BOOLEAN    NOT NULL DEFAULT FALSE,  -- 학습 사용 여부
    model_version_id UUID        REFERENCES ocr_model_versions(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ocr_training_user_id   ON ocr_training_data(user_id);
CREATE INDEX IF NOT EXISTS idx_ocr_training_unused     ON ocr_training_data(is_used_training) WHERE is_used_training = FALSE;
CREATE INDEX IF NOT EXISTS idx_ocr_training_receipt_type ON ocr_training_data(receipt_type);

-- #29 user_brokerage_accounts (선택적 연결)
CREATE TABLE IF NOT EXISTS user_brokerage_accounts (
    id               UUID PRIMARY KEY DEFAULT gen_uuid_v7(),
    user_id          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    brokerage        TEXT NOT NULL,       -- 'kis' | 'miraeasset' | 'nh' | 'samsung' | 'shinhan'
    account_number   TEXT,               -- 암호화 저장
    account_nickname TEXT,               -- "내 ISA 계좌"
    account_type     TEXT,               -- 'isa_general' | 'isa_mid' | 'isa_simple' | 'pension' | 'irp' | 'cma_rp' | 'cma_mmf' | 'housing_saving' | 'dc' | 'general'
    app_key          TEXT,               -- 암호화 저장
    app_secret       TEXT,               -- 암호화 저장
    access_token     TEXT,               -- 암호화 저장 (24h TTL)
    token_expires_at TIMESTAMPTZ,
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    last_synced_at   TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_brokerage_accounts_user_id
    ON user_brokerage_accounts(user_id);

-- #30 brokerage_sync_logs
CREATE TABLE IF NOT EXISTS brokerage_sync_logs (
    id             UUID PRIMARY KEY DEFAULT gen_uuid_v7(),
    account_id     UUID NOT NULL REFERENCES user_brokerage_accounts(id) ON DELETE CASCADE,
    sync_type      TEXT,  -- 'portfolio' | 'transactions'
    status         TEXT,  -- 'success' | 'failed' | 'partial'
    records_synced INT DEFAULT 0,
    error_message  TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- transactions 테이블에 선택적 출처 컬럼 추가
ALTER TABLE transactions
    ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'manual',
    -- 'manual' | 'ocr' | 'brokerage_sync'
    ADD COLUMN IF NOT EXISTS brokerage_account_id UUID
        REFERENCES user_brokerage_accounts(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS external_tx_id TEXT;
    -- 증권사 원본 거래 ID (중복 방지용)

CREATE UNIQUE INDEX IF NOT EXISTS idx_tx_external_unique
    ON transactions(brokerage_account_id, external_tx_id)
    WHERE external_tx_id IS NOT NULL;

-- ============================================================
-- 기본 데이터 시드
-- ============================================================

-- 기본 rate_presets (샤프비율·MDD 포함)
INSERT INTO rate_presets (name, category, expected_rate, risk_level, sharpe_ratio, max_drawdown,
  annual_volatility, ter_pct, correlation_group, account_fit)
  VALUES
      ('국내 주식형',   'stock',  0.0800, 'high',   0.45, -0.50, 0.20, 0.0050, 'korea_equity',
  '["pension","irp","isa_general"]'),
      ('글로벌 ETF',    'etf',    0.0700, 'medium', 0.60, -0.40, 0.15, 0.0020, 'global_equity',
  '["isa_mid","pension","irp"]'),
      ('채권형',        'bond',   0.0350, 'low',    0.80, -0.15, 0.05, 0.0015, 'bond',
  '["irp","dc","general"]'),
      ('예금/적금',     'deposit',0.0380, 'safe',   NULL, -0.01, 0.01, NULL,   'cash',
  '["cma_rp","cma_mmf","housing_saving"]'),
      ('부동산 리츠',   'reits',  0.0600, 'medium', 0.50, -0.45, 0.18, 0.0080, 'real_estate',
  '["isa_mid","isa_general","general"]')

-- 기본 역사적 폭락 시나리오
INSERT INTO crash_scenarios (name, start_date, end_date, peak_to_trough, recovery_months, asset_type, data_source)
VALUES
    ('닷컴 버블 붕괴',    '2000-03-01', '2002-10-01', -0.49, 56, 'global_stock', 'S&P500'),
    ('글로벌 금융위기',   '2007-10-01', '2009-03-01', -0.57, 49, 'global_stock', 'S&P500'),
    ('코로나 폭락',       '2020-02-01', '2020-03-01', -0.34,  5, 'global_stock', 'S&P500'),
    ('한국 IMF 위기',     '1997-10-01', '1998-06-01', -0.75, 36, 'korea_stock',  'KOSPI')
ON CONFLICT DO NOTHING;

-- 기본 OCR 모델 버전 (서비스 시작 전 베이스라인)
INSERT INTO ocr_model_versions (version, base_model, training_data_count, accuracy_score, is_active)
VALUES ('v1.0', 'paddleocr/ppocr_v4_server_det', 0, NULL, TRUE)
ON CONFLICT DO NOTHING;