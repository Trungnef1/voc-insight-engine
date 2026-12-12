-- SongNhat Voice of Customer Insight Engine (AI-12)
-- RFP Compliance Migration: SEC 02 (Revocation), SEC 06 / NFR 07 (Deletion Ledger & Retention),
-- DAT 05 (Groupings), NFR 05 (Token Usage Ledger)

CREATE TABLE IF NOT EXISTS revoked_tokens (
    token_hash TEXT PRIMARY KEY,
    username TEXT NOT NULL DEFAULT '',
    revoked_by TEXT NOT NULL DEFAULT 'self',
    reason TEXT NOT NULL DEFAULT 'user_logout',
    revoked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS revoked_users (
    username TEXT PRIMARY KEY,
    revoked_before BIGINT NOT NULL,
    revoked_by TEXT NOT NULL DEFAULT 'admin',
    reason TEXT NOT NULL DEFAULT 'access_revoked',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS deletion_ledger (
    id BIGSERIAL PRIMARY KEY,
    record_id TEXT NOT NULL,
    deleted_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT 'erasure_request',
    deleted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reapplied_on_restore BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_deletion_ledger_record ON deletion_ledger(record_id);

CREATE TABLE IF NOT EXISTS token_usage_ledger (
    id BIGSERIAL PRIMARY KEY,
    operation TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    model_version TEXT NOT NULL DEFAULT '',
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    pass_count INTEGER NOT NULL DEFAULT 1,
    estimated_cost_vnd DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS case_groupings (
    group_id TEXT PRIMARY KEY,
    member_record_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    grouping_method TEXT NOT NULL DEFAULT 'supplied_case_key',
    policy_version TEXT NOT NULL DEFAULT 'group-v1.0.0',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE items ADD COLUMN IF NOT EXISTS retention_expires_at TIMESTAMPTZ;
