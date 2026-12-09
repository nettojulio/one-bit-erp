# Modelo Relacional e Dicionário de Dados — One Bit ERP

Este documento detalha a implementação física do banco de dados PostgreSQL do **One Bit ERP**, evoluída de forma incremental pelas oito migrações SQL em `db/migrations/` (`0001_catalog.sql` a `0008_access_governance.sql`), complementando a visão conceitual descrita no [Documento Técnico](documento-tecnico.md).

---

## 1. Visão Geral da Estrutura Física

O banco de dados separa estritamente os dados operacionais do negócio das estruturas técnicas de controle:

- **Schema `erp` (24 tabelas, 1 view e 66 chaves estrangeiras):** armazena todos os cadastros, operações comerciais, posições e movimentos de estoque, ordens de montagem, títulos financeiros, liquidações e trilhas de auditoria. O acesso de `PUBLIC` é integralmente revogado (`REVOKE ALL ON SCHEMA erp FROM PUBLIC`).
- **Schema `sit_internal` (`schema_migrations`):** registra versão, hash SHA-256 e carimbo de aplicação de cada migração SQL executada.
- **Schema `sit_maintenance` (`probe`):** tabela técnica isolada de uma única linha (`db/operations/maintenance.sql`), consultada em modo somente leitura pelo papel `sit_erp_monitor` para manter a instância do Supabase ativa sem tocar nos dados comerciais.

### Convenções de Tipos e Chaves

- **Identificadores (`PK` / `FK`):** chaves primárias inteiras de 64 bits geradas pelo próprio banco (`bigint GENERATED ALWAYS AS IDENTITY`), exceto `erp.stock_positions`, identificada pela chave natural composta `(product_id, location_id)`.
- **Idempotência (`UUID`):** chaves de requisição e operação (`request_key`, `operation_key`, `receipt_key`, `confirmation_key`, `delivery_key`, `start_key`, `complete_key`, `cancel_key`, `reversal_key`) usam o tipo nativo `uuid` com restrição `UNIQUE`.
- **Valores Monetários e Quantidades:** colunas financeiras usam `numeric(14,2)` (manipuladas com `decimal.Decimal` no Python); quantidades em itens de pedido usam `integer` (`> 0`) e saldos/movimentos acumulados usam `bigint`.
- **Datas e Horários:** datas de competência comercial/financeira usam `date`; instantes exatos de auditoria usam `timestamptz` (`DEFAULT now()`).

---

## 2. Identidade, Governança de Acesso e Auditoria Cadastral

Implementadas em `0001_catalog.sql`, `0002_catalog_access.sql` e `0008_access_governance.sql`.

```mermaid
erDiagram
    users ||--o{ user_access : "cria / atualiza"
    users ||--o{ access_audit : "executa"
    user_access ||--o{ access_audit : "historico"
    users ||--o{ catalog_audit : "audita cadastros"

    users {
        bigint id PK
        text google_subject UK
        text email UK "lower(email)"
        text name
        boolean active
        timestamptz created_at
    }
    user_access {
        bigint id PK
        text email UK
        text name
        text profile "ADMIN | OPERATOR"
        boolean active
        boolean demonstration
        bigint revision
        bigint created_by FK
        bigint updated_by FK
        timestamptz created_at
        timestamptz updated_at
    }
    access_audit {
        bigint id PK
        bigint actor_id FK
        bigint access_id FK
        jsonb before_data
        jsonb after_data
        timestamptz occurred_at
    }
    catalog_audit {
        bigint id PK
        bigint actor_id FK
        text entity
        bigint record_id
        text action "create | update | delete"
        jsonb before_data
        jsonb after_data
        timestamptz occurred_at
    }
```

| Estrutura | Finalidade e Regras Físicas Principais |
| :--- | :--- |
| `erp.users` | Identidade interna vinculada ao `sub` OIDC do Google (`google_subject UNIQUE`). Não armazena senhas. Índice único funcional em `lower(email)`. Referenciada como autora (`created_by`, `actor_id`, etc.) em todas as tabelas operacionais. |
| `erp.user_access` | Governança de perfis da aplicação (`profile IN ('ADMIN', 'OPERATOR')`), situação (`active`) e controle otimista (`revision`). Permite pré-cadastrar permissões por e-mail antes do primeiro login. Contas fictícias (`demonstration = true`) são restritas por `CHECK` ao domínio `@example.invalid` e bloqueadas na autenticação. |
| `erp.access_audit` | Registro imutável (`SELECT, INSERT` apenas) das alterações em `user_access`, guardando snapshots JSONB `before_data` e `after_data`. |
| `erp.catalog_audit` | Trilha de auditoria das operações `create`, `update` e `delete` nos cinco cadastros base. O campo `record_id` não possui FK propositalmente para preservar o histórico mesmo quando um cadastro recém-criado e sem vínculos comerciais é excluído. |

---

## 3. Cadastros Base

Implementados em `0001_catalog.sql`, todos dotados de trigger `BEFORE UPDATE` (`erp.set_updated_at()`) para controle de concorrência otimista na edição e exclusão.

```mermaid
erDiagram
    categories ||--o{ products : "classifica"
    users ||--o{ categories : "cria"
    users ||--o{ products : "cria"
    users ||--o{ customers : "cria"
    users ||--o{ suppliers : "cria"
    users ||--o{ stock_locations : "cria"

    categories {
        bigint id PK
        text name UK "lower(name)"
        boolean active
        timestamptz created_at
        timestamptz updated_at
        bigint created_by FK
    }
    products {
        bigint id PK
        text sku UK "lower(sku)"
        text name
        bigint category_id FK
        numeric sale_price "numeric(14,2) >= 0"
        integer minimum_stock "integer >= 0"
        boolean active
        timestamptz created_at
        timestamptz updated_at
        bigint created_by FK
    }
    stock_locations {
        bigint id PK
        text name UK "lower(name)"
        boolean active
        timestamptz created_at
        timestamptz updated_at
        bigint created_by FK
    }
    customers {
        bigint id PK
        text name
        text email
        text phone
        boolean active
        timestamptz created_at
        timestamptz updated_at
        bigint created_by FK
    }
    suppliers {
        bigint id PK
        text name
        text email
        text phone
        boolean active
        timestamptz created_at
        timestamptz updated_at
        bigint created_by FK
    }
```

- **Unicidade Insensível a Maiúsculas:** `categories(lower(name))`, `stock_locations(lower(name))` e `products(lower(sku))` utilizam índices únicos funcionais para impedir duplicidades por variação de caixa.
- **Integridade Referencial:** nenhuma FK comercial utiliza `ON DELETE CASCADE`. Assim que um cliente, fornecedor, produto, categoria ou local participa de qualquer operação, o próprio PostgreSQL impede sua remoção física, direcionando o usuário para a inativação (`active = false`).

---

## 4. Compras

Implementadas em `0003_purchases.sql`.

| Tabela | Colunas Principais | Restrições e Garantias Físicas |
| :--- | :--- | :--- |
| `erp.purchases` | `id` (PK), `request_key` (UUID UK), `payload_hash`, `supplier_id` (FK), `supplier_name`, `ordered_on`, `due_on`, `total` (`numeric(14,2)`), `status`, `created_by` (FK), `created_at`, metadados de recebimento (`received_by`, `received_at`, `received_on`, `receipt_key`) e cancelamento (`cancelled_by`, `cancelled_at`, `cancel_reason`, `cancel_key`). | `status IN ('DRAFT', 'RECEIVED', 'CANCELLED')`; `due_on >= ordered_on`; `received_on >= ordered_on`; `total > 0`. Constraints `CHECK` exigem preenchimento conjunto (tudo nulo ou tudo preenchido) dos campos de recebimento e de cancelamento. |
| `erp.purchase_items` | `id` (PK), `purchase_id` (FK), `product_id` (FK), `location_id` (FK), snapshots (`product_name`, `product_sku`, `location_name`), `quantity`, `unit_cost`, `line_total` (`GENERATED ALWAYS AS (quantity::numeric * unit_cost) STORED`). | `quantity > 0`; `unit_cost > 0`; `UNIQUE(purchase_id, product_id, location_id)` evita linhas repetidas do mesmo produto/local no pedido; `UNIQUE(id, product_id, location_id)` sustenta FK composta a partir de `stock_movements`. |
| `erp.purchase_events` | `id` (PK), `purchase_id` (FK), `operation_key` (UUID UK), `action`, `reason`, `actor_id` (FK), `business_on`, `occurred_at`. | `action IN ('CREATED', 'RECEIVED', 'CANCELLED')`; `UNIQUE(purchase_id, action)` impede registrar duas vezes a mesma transição na compra. |

---

## 5. Vendas e Montagem Operacional

Implementadas em `0004_sales.sql` e `0005_assembly.sql`.

```mermaid
erDiagram
    customers ||--o{ sales : "solicita"
    sales ||--|{ sale_items : "itens"
    sales ||--|{ sale_events : "eventos"
    sales ||--o| assembly_orders : "montagem (kind=ASSEMBLY)"
    assembly_orders ||--|{ assembly_events : "etapas"
    assembly_orders ||--|{ stock_reservations : "reservas"
    sale_items ||--o| stock_reservations : "item reservado"
```

| Tabela | Colunas Principais | Restrições e Garantias Físicas |
| :--- | :--- | :--- |
| `erp.sales` | `id` (PK), `request_key` (UUID UK), `payload_hash`, `customer_id` (FK), `customer_name`, `kind`, `service_fee`, `quoted_on`, `due_on`, `total`, `status`, `created_by`, metadados de confirmação (`confirmed_*`, `confirmation_key`), entrega (`delivered_*`, `delivery_key`) e cancelamento (`cancelled_*`, `cancel_reason`, `cancel_key`). | `kind IN ('COMPONENTS', 'ASSEMBLY')`; `CHECK ((kind='COMPONENTS' AND service_fee=0) OR (kind='ASSEMBLY' AND service_fee>0))`; `status IN ('QUOTE', 'CONFIRMED', 'DELIVERED', 'CANCELLED')`; `due_on >= quoted_on`, `confirmed_on >= quoted_on`, `delivered_on >= confirmed_on`; `CHECK` bloqueia status `CANCELLED` caso `delivered_at IS NOT NULL`. |
| `erp.sale_items` | `id` (PK), `sale_id` (FK), `product_id` (FK), `location_id` (FK), snapshots (`product_name`, `product_sku`, `location_name`), `quantity`, `unit_price`, `line_total` (coluna gerada `STORED`). | `quantity > 0`; `unit_price > 0`; `UNIQUE(sale_id, product_id, location_id)`; `UNIQUE(id, sale_id, product_id, location_id, quantity)` garante integridade exata com `stock_reservations`. |
| `erp.sale_events` | `id` (PK), `sale_id` (FK), `operation_key` (UUID UK), `action`, `reason`, `actor_id` (FK), `business_on`, `occurred_at`. | `action IN ('CREATED', 'CONFIRMED', 'DELIVERED', 'CANCELLED')`; `UNIQUE(sale_id, action)`. |
| `erp.assembly_orders` | `id` (PK), `sale_id` (FK UK), `status`, `opened_on`, `created_by`, `created_at`, metadados de início (`started_*`, `start_key`), conclusão (`completed_*`, `completion_notes`, `complete_key`) e cancelamento (`cancelled_*`, `cancel_reason`, `cancel_key`). | `status IN ('OPEN', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')`; `started_on >= opened_on`; `completed_on >= started_on`; exige `length(btrim(completion_notes)) >= 3` para concluir e `length(btrim(cancel_reason)) >= 3` para cancelar. |
| `erp.assembly_events` | `id` (PK), `assembly_id` (FK), `operation_key` (UUID UK), `action`, `notes`, `actor_id` (FK), `business_on`, `occurred_at`. | `action IN ('OPENED', 'STARTED', 'COMPLETED', 'CANCELLED')`; `UNIQUE(assembly_id, action)`. |

---

## 6. Estoque, Reservas e Inventário

Implementados e estendidos em `0003_purchases.sql`, `0004_sales.sql`, `0005_assembly.sql` e `0007_inventory.sql`.

```mermaid
erDiagram
    products ||--o{ stock_positions : "produto"
    stock_locations ||--o{ stock_positions : "local"
    stock_positions ||--o{ stock_movements : "extrato fisico"
    stock_positions ||--o{ stock_reservations : "reservas ativas"
    stock_positions ||--o{ inventory_counts : "contagens"
    inventory_counts |o--o| stock_movements : "ajuste (delta != 0)"
    inventory_counts |o--o{ inventory_counts : "recontagem (corrects_id)"
    stock_movements |o--o| stock_movements : "reversao (reversal_of)"
```

| Tabela | Colunas Principais | Restrições, Chaves Compostas e Triggers |
| :--- | :--- | :--- |
| `erp.stock_positions` | `product_id` (PK, FK), `location_id` (PK, FK), `quantity` (`bigint`), `reserved` (`bigint`), `revision` (`bigint`), `updated_at`. | `CHECK (quantity >= 0)` e `CHECK (reserved >= 0 AND reserved <= quantity)` garantem no SGBD que o saldo disponível (`quantity - reserved`) nunca fique negativo. O trigger `erp.advance_stock_revision()` incrementa `revision` a cada atualização. |
| `erp.stock_reservations` | `id` (PK), `assembly_id`, `sale_id`, `sale_item_id` (UK), `product_id`, `location_id`, `quantity`, `status`, `created_by`, `updated_by`, timestamps. | `status IN ('ACTIVE', 'CONSUMED', 'RELEASED', 'RETURNED')`. Duas FKs compostas blindam a coerência cruzada: `(assembly_id, sale_id) -> assembly_orders(id, sale_id)` e `(sale_item_id, sale_id, product_id, location_id, quantity) -> sale_items(...)`. |
| `erp.inventory_counts` | `id` (PK), `request_key` (UUID UK), `payload_hash`, `product_id`, `location_id`, snapshots, `quantity_before`, `reserved_before`, `counted_quantity`, `delta` (gerada: `counted_quantity - quantity_before`), `revision_before`, `reason`, `corrects_id`, `business_on`, `created_by`, `created_at`. | `CHECK (counted_quantity >= reserved_before)` impede que um ajuste físico invalide peças reservadas; `corrects_id < id` com FK composta `(corrects_id, product_id, location_id)` garante que recontagens corretivas apontem apenas para contagens anteriores da mesma posição. |
| `erp.stock_movements` | `id` (PK), `product_id`, `location_id`, `purchase_item_id` (FK opcional), `sale_item_id` (FK opcional), `inventory_count_id` (FK UK opcional), `kind`, `quantity` (`bigint` com sinal), `reversal_of` (FK UK autoreferenciada), `business_on`, `created_by`, `created_at`. | `stock_movements_origin_sign_check` obriga correspondência estrita entre tipo, origem exclusiva e sinal: `PURCHASE_IN` (`> 0`), `PURCHASE_REVERSAL` (`< 0`, exige `reversal_of`), `SALE_OUT` / `ASSEMBLY_OUT` (`< 0`), `SALE_REVERSAL` / `ASSEMBLY_REVERSAL` (`> 0`, exige `reversal_of`) e `INVENTORY_ADJUSTMENT` (`<> 0`, vinculado por FK composta exata ao `delta` da contagem). |

---

## 7. Financeiro e Fluxo de Caixa

Implementados em `0003_purchases.sql`, `0004_sales.sql` e `0006_finance.sql`.

```mermaid
erDiagram
    purchases |o--o| financial_titles : "PAYABLE"
    sales |o--o| financial_titles : "RECEIVABLE"
    financial_titles ||--o{ settlements : "baixas"
    settlements ||--|{ financial_events : "eventos"
    settlements ||--|{ cash_movements : "projeta view"
```

| Estrutura | Colunas Principais | Restrições e Garantias Físicas |
| :--- | :--- | :--- |
| `erp.financial_titles` | `id` (PK), `purchase_id` (FK UK opcional), `sale_id` (FK UK opcional), `kind`, `amount` (`numeric(14,2)`), `due_on`, `status`, `created_by`, `created_at`, `cancelled_at`, `cancelled_by`. | `status IN ('OPEN', 'SETTLED', 'CANCELLED')`; `amount > 0`; `financial_titles_origin_check` garante origem total e exclusiva (`PAYABLE` com `purchase_id` ou `RECEIVABLE` com `sale_id`); `UNIQUE(id, kind, amount)` sustenta validação composta na liquidação. |
| `erp.settlements` | `id` (PK), `title_id`, `kind`, `amount`, `request_key` (UUID UK), `settled_on`, `method`, `notes`, `created_by`, `created_at`, `status`, metadados de estorno (`reversed_on`, `reversed_by`, `reversed_at`, `reversal_key`, `reversal_reason`). | FK composta `(title_id, kind, amount) -> financial_titles(id, kind, amount)` impede liquidação parcial ou com natureza trocada; `method IN ('PIX', 'CASH', 'TRANSFER', 'CARD', 'OTHER')`; `status IN ('ACTIVE', 'REVERSED')`; `reversed_on >= settled_on`. O índice único parcial `CREATE UNIQUE INDEX settlements_one_active ON erp.settlements(title_id) WHERE status='ACTIVE'` permite histórico de estornos mantendo no máximo uma baixa ativa por título. |
| `erp.financial_events` | `id` (PK), `settlement_id` (FK), `action`, `operation_key` (UUID UK), `business_on`, `actor_id` (FK), `notes`, `occurred_at`. | `action IN ('SETTLED', 'REVERSED')`; `UNIQUE(settlement_id, action)`. |
| `erp.cash_movements` *(View)* | `settlement_id`, `title_id`, `kind`, `amount`, `signed_amount`, `action`, `business_on`, `method`, `notes`, `actor_id`, `occurred_at`. | Visão derivada por `UNION ALL` sobre `erp.settlements`: toda liquidação projeta o movimento original na data `settled_on` (`+amount` em recebimentos, `-amount` em pagamentos) e, quando `status = 'REVERSED'`, projeta também o lançamento inverso na data `reversed_on`, eliminando risco de dessincronização entre títulos e saldo de caixa. |

---

## 8. Matriz de Privilégios SQL (`sit_erp_catalog` e `sit_erp_monitor`)

Diferentemente de aplicações que conectam ao banco com o usuário proprietário (`postgres`), o One Bit ERP restringe as operações permitidas diretamente nos papéis do PostgreSQL:

| Grupo de Estruturas | Permissões Concedidas a `sit_erp_catalog` (Papel da Aplicação) | Operações Bloqueadas no SGBD |
| :--- | :--- | :--- |
| `customers`, `suppliers`, `categories`, `stock_locations`, `products` | `SELECT`, `INSERT`, `DELETE` (bloqueado por FK se houver vínculos) e `UPDATE` apenas nas colunas editáveis de negócio. | Alteração direta de `id`, `created_at` ou `created_by`. |
| `purchases`, `sales`, `assembly_orders`, `financial_titles`, `settlements`, `stock_reservations` | `SELECT`, `INSERT` e `UPDATE` restrito às colunas de transição de estado/cancelamento/estorno. | `DELETE`, `TRUNCATE` e edição de valores totais, cliente/fornecedor ou datas originais. |
| `purchase_items`, `sale_items`, `stock_movements`, `inventory_counts`, `*_events`, `catalog_audit`, `access_audit` | Apenas `SELECT` e `INSERT` (*append-only*). | Qualquer `UPDATE` ou `DELETE` sobre itens registrados, movimentos de estoque e logs de auditoria. |
| `stock_positions` | `SELECT`, `INSERT` e `UPDATE (quantity, reserved)`. | `DELETE` de posições históricas. |
| `cash_movements` (View) | Apenas `SELECT`. | Inserção manual de movimentos de caixa fora das liquidações. |
| `sit_maintenance.probe` *(via `sit_erp_monitor`)* | Apenas `SELECT` em transação somente leitura. | Acesso ao schema comercial `erp` ou qualquer escrita no banco. |
