-- Liquidação integral, histórico preservado e caixa derivado dos eventos financeiros.
ALTER TABLE erp.financial_titles ADD UNIQUE(id,kind,amount);
CREATE TABLE erp.settlements (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('PAYABLE','RECEIVABLE')),
    amount numeric(14,2) NOT NULL CHECK (amount>0),
    request_key uuid NOT NULL UNIQUE,
    settled_on date NOT NULL,
    method text NOT NULL CHECK (method IN ('PIX','CASH','TRANSFER','CARD','OTHER')),
    notes text NOT NULL DEFAULT '' CHECK (length(notes)<=500),
    created_by bigint NOT NULL REFERENCES erp.users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','REVERSED')),
    reversed_on date CHECK (reversed_on>=settled_on),
    reversed_by bigint REFERENCES erp.users(id),
    reversed_at timestamptz,
    reversal_key uuid UNIQUE,
    reversal_reason text,
    FOREIGN KEY(title_id,kind,amount) REFERENCES erp.financial_titles(id,kind,amount),
    CHECK ((status='ACTIVE' AND reversed_on IS NULL AND reversed_by IS NULL AND reversed_at IS NULL AND reversal_key IS NULL AND reversal_reason IS NULL)
        OR (status='REVERSED' AND reversed_on IS NOT NULL AND reversed_by IS NOT NULL AND reversed_at IS NOT NULL
            AND reversal_key IS NOT NULL AND reversal_reason IS NOT NULL AND length(btrim(reversal_reason)) BETWEEN 3 AND 500))
);
CREATE UNIQUE INDEX settlements_one_active ON erp.settlements(title_id) WHERE status='ACTIVE';
CREATE INDEX settlements_title_idx ON erp.settlements(title_id,id);
CREATE INDEX settlements_date_idx ON erp.settlements(settled_on);
CREATE INDEX settlements_reversed_date_idx ON erp.settlements(reversed_on) WHERE status='REVERSED';
CREATE TABLE erp.financial_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    settlement_id bigint NOT NULL REFERENCES erp.settlements(id),
    action text NOT NULL CHECK (action IN ('SETTLED','REVERSED')),
    operation_key uuid NOT NULL UNIQUE,
    business_on date NOT NULL,
    actor_id bigint NOT NULL REFERENCES erp.users(id),
    notes text NOT NULL DEFAULT '',
    occurred_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(settlement_id,action)
);
-- A view não usa security_invoker: o papel só tem SELECT, sem escrita no caixa.
-- Não há duas cópias do saldo para sincronizar; cada estorno preserva a data original.
CREATE VIEW erp.cash_movements AS
    SELECT id AS settlement_id,title_id,kind,amount,
        CASE kind WHEN 'RECEIVABLE' THEN amount ELSE -amount END AS signed_amount,
        'SETTLED'::text AS action,settled_on AS business_on,method,notes,created_by AS actor_id,created_at AS occurred_at
    FROM erp.settlements
    UNION ALL
    SELECT id,title_id,kind,amount,
        CASE kind WHEN 'RECEIVABLE' THEN -amount ELSE amount END,
        'REVERSED'::text,reversed_on,method,reversal_reason,reversed_by,reversed_at
    FROM erp.settlements WHERE status='REVERSED';

REVOKE ALL ON erp.settlements,erp.financial_events,erp.cash_movements FROM PUBLIC;
GRANT SELECT,INSERT ON erp.settlements,erp.financial_events TO sit_erp_catalog;
GRANT UPDATE (status,reversed_on,reversed_by,reversed_at,reversal_key,reversal_reason) ON erp.settlements TO sit_erp_catalog;
GRANT SELECT ON erp.cash_movements TO sit_erp_catalog;
GRANT USAGE ON SEQUENCE erp.settlements_id_seq,erp.financial_events_id_seq TO sit_erp_catalog;
