-- Governança da aplicação; Google/allowlist continuam como fronteira externa.
CREATE TABLE erp.user_access (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE CHECK (email = lower(trim(email)) AND position('@' in email) > 1),
    name text NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 160),
    profile text NOT NULL CHECK (profile IN ('ADMIN','OPERATOR')),
    active boolean NOT NULL DEFAULT true,
    demonstration boolean NOT NULL DEFAULT false,
    revision bigint NOT NULL DEFAULT 1,
    created_by bigint NOT NULL REFERENCES erp.users(id),
    updated_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (NOT demonstration OR email LIKE '%@example.invalid')
);
CREATE TABLE erp.access_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id bigint NOT NULL REFERENCES erp.users(id),
    access_id bigint NOT NULL REFERENCES erp.user_access(id),
    before_data jsonb,
    after_data jsonb NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX access_audit_access_idx ON erp.access_audit(access_id, occurred_at);
GRANT SELECT, INSERT, UPDATE ON erp.user_access TO sit_erp_catalog;
GRANT SELECT, INSERT ON erp.access_audit TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.user_access_id_seq, erp.access_audit_id_seq TO sit_erp_catalog;
