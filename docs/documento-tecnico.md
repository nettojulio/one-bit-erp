# Documento Técnico — One Bit ERP (1ª VA)

| Identificação | Detalhe |
| :--- | :--- |
| **Projeto** | One Bit — Sistema Integrado de Gestão Empresarial (ERP) |
| **Empresa Fictícia** | One Bit Atacado e Varejo de Produtos de Informática |
| **Autor** | Júlio Antônio de Cerqueira Neto |
| **Instituição / Curso** | Universidade Federal do Agreste de Pernambuco (UFAPE) — Bacharelado em Ciência da Computação |
| **Disciplina / Período** | Sistemas de Informação e Tecnologias — 2026.2 |
| **Docente** | Prof. Dr. Assuero Fonseca Ximenes |
| **Avaliação** | 1ª VA — Camada Operacional (ERP) e Documentação Técnica |

---

## 1. Descrição do Sistema

### 1.1 Contextualização Organizacional

A **One Bit Atacado e Varejo de Produtos de Informática** representa uma loja especializada na comercialização de hardware, periféricos e montagem de computadores sob encomenda. A operação cotidiana da empresa combina duas frentes que compartilham o mesmo estoque físico:

1. **Venda direta de componentes e periféricos:** atendimento comercial de peças avulsas (processadores, placas-mãe, memórias, SSDs, fontes, gabinetes, monitores e periféricos), saindo diretamente das posições de armazenamento para o cliente.
2. **Montagem de computadores sob encomenda:** projetos em que o cliente adquire um conjunto de componentes junto ao serviço técnico de montagem, organização de cabos e testes de bancada antes da entrega do equipamento pronto.

Sem um sistema integrado, esse tipo de operação sofre com problemas recorrentes: venda no balcão de peças que já estavam separadas para um computador aguardando montagem, divergência de quantidades entre depósitos internos (almoxarifado, vitrine e bancada técnica), confusão entre faturamento comercial e dinheiro efetivamente em caixa, e perda de rastreabilidade quando preços mudam ou cadastros antigos são alterados.

### 1.2 Objetivo do Sistema

O objetivo do **One Bit ERP** é estruturar e integrar, em escala acadêmica reduzida, os processos centrais da loja em uma base relacional única no PostgreSQL. O sistema foi projetado para:

- Registrar cadastros mestres com trilha de auditoria e preservação de integridade referencial;
- Sincronizar automaticamente os efeitos de compras, vendas e ordens de montagem sobre o estoque e o setor financeiro por meio de transações atômicas;
- Controlar o acesso à aplicação via autenticação Google OAuth 2.0 / OIDC, identificando o autor e o carimbo de tempo de cada operação;
- Construir um histórico transacional consistente e sem sobrescrita destrutiva, apto a servir como fonte exclusiva de dados para o módulo de *Business Intelligence* na 2ª VA.

### 1.3 Escopo Funcional da 1ª VA

**Funcionalidades contempladas nesta entrega:**

- **Autenticação e Governança de Acesso:** login obrigatório com conta Google, validação por lista de contas autorizadas e gerenciamento interno de usuários com perfis *Administrador* e *Operador*, incluindo histórico de alterações de permissão.
- **Painel Operacional (`Início`):** resumo consolidado em tempo real das pendências da loja (pedidos de compra em aberto, orçamentos pendentes, entregas aguardando retirada, fila de montagem, títulos vencidos e produtos abaixo do estoque mínimo) com atalhos filtrados.
- **Cadastros Base:** manutenção completa de Clientes, Fornecedores, Categorias, Locais de Estoque e Produtos, com exclusão restrita a registros sem vínculo comercial e inativação lógica para registros já utilizados.
- **Compras:** registro de pedidos de reposição por fornecedor e local de entrada, confirmação de recebimento integral (gerando entrada física no estoque e título em Contas a Pagar na mesma transação) e cancelamento justificado com reversão.
- **Vendas e Comprovantes:** elaboração de orçamentos, confirmação comercial nas modalidades *Componentes* e *Montagem de PC*, registro de entrega e emissão de comprovante interno da venda em **PDF (A4)** ou **TXT**.
- **Operacional (Montagem de PCs):** abertura automática de ordem de montagem com reserva imediata das peças na confirmação da venda, consumo físico ao iniciar o trabalho em bancada, registro obrigatório de testes na conclusão e liberação da entrega.
- **Estoque e Inventário:** acompanhamento de saldo físico, saldo reservado e saldo disponível por produto e local, extrato completo de movimentações físicas vinculado aos documentos de origem e contagem física de inventário com ajuste rastreável e recontagem corretiva.
- **Financeiro:** gestão de Contas a Pagar e Contas a Receber vinculadas às operações comerciais, liquidação integral por meio de pagamento, estorno de liquidação com preservação cronológica, Fluxo de Caixa por período e verificação automática de conciliação.
- **Manutenção Automatizada do Banco:** rotina periódica no GitHub Actions com credencial restrita de leitura para manter o projeto ativo no plano gratuito do Supabase.

**Limites de escopo adotados para o recorte acadêmico:**

- Operação voltada a uma única loja física, moeda em Real (`BRL`), quantidades inteiras de itens e liquidações/recebimentos integrais (sem parcelamento ou baixas parciais nesta etapa);
- Comprovantes emitidos possuem caráter estritamente interno e demonstrativo, sem validade fiscal (NF-e/NFC-e) nem integração bancária ou de meios de pagamento;
- Não há devolução comercial após o status *Entregue* nem validação automática de compatibilidade física entre peças de hardware;
- O módulo analítico (*BI / Dashboard*) encontra-se sinalizado na interface e será desenvolvido na 2ª VA sobre os dados gerados por estes módulos.

---

## 2. Descrição dos Módulos

A navegação principal da aplicação organiza o sistema por áreas funcionais na barra superior, utilizando submenus internos para separar consultas paginadas, formulários de registro e históricos.

| Módulo / Área | Papel na Operação | Principais Tabelas (`erp.*`) | Integração Direta |
| :--- | :--- | :--- | :--- |
| **Início** (`overview`) | Exibir fotografia atual das pendências operacionais e financeiras com atalhos diretos. | Consulta agregada de leitura | Direciona filtros para Compras, Vendas, Montagem, Estoque e Financeiro. |
| **Cadastros** (`customers`, `suppliers`, `categories`, `stock_locations`, `products`) | Manter os dados mestres compartilhados e auditar alterações cadastrais. | `customers`, `suppliers`, `categories`, `stock_locations`, `products`, `catalog_audit` | Fornece entidades ativas validadas por Compras, Vendas e Estoque. |
| **Compras** (`purchases`) | Controlar pedidos a fornecedores e entrada de mercadorias nos locais de estoque. | `purchases`, `purchase_items`, `purchase_events` | Alimenta posições/movimentos em **Estoque** e gera obrigação em **Contas a Pagar**. |
| **Vendas** (`sales`) | Gerenciar orçamentos, confirmação de pedidos, entregas e emissão de comprovantes PDF/TXT. | `sales`, `sale_items`, `sale_events` | Baixa **Estoque** (venda direta) ou cria reservas e ordem em **Montagem**, gerando **Contas a Receber**. |
| **Montagem** (`assembly`) | Executar o fluxo técnico de montagem e testes dos computadores vendidos sob encomenda. | `assembly_orders`, `stock_reservations`, `assembly_events` | Consome reservas em **Estoque** ao iniciar e habilita a entrega em **Vendas** ao concluir. |
| **Estoque** (`inventory`) | Controlar saldos por local, alertas de mínimo, extrato físico e contagens de inventário. | `stock_positions`, `stock_movements`, `inventory_counts` | Recebe reflexos de **Compras**, **Vendas** e **Montagem**, além de ajustes de contagem física. |
| **Financeiro** (`finance`) | Administrar Contas a Pagar, Contas a Receber, liquidações, estornos, caixa e conciliação. | `financial_titles`, `settlements`, `financial_events`, view `cash_movements` | Consolida títulos originados em **Compras** e **Vendas** e apura o **Fluxo de Caixa** realizado. |
| **Usuários e Perfis** (`users`, `core`) | Autenticar via Google, aplicar autorização nos serviços e auditar perfis de acesso. | `users`, `user_access`, `access_audit` | Transversal a todos os módulos: valida sessão e grava autoria em todas as transações. |
| **BI** *(2ª VA)* | Área reservada na navegação para os indicadores e painéis gerenciais da etapa seguinte. | Consumirá as tabelas operacionais do schema `erp` | Conectado exclusivamente aos registros transacionais persistidos pelo ERP. |

### Padrão de Interface e Usabilidade

Para manter a operação fluida mesmo com crescimento da base de dados, todas as listagens principais aplicam filtros diretamente no PostgreSQL e exibem páginas de **25 registros** (`LIMIT / OFFSET`), calculando os totais filtrados na mesma consulta SQL. A seleção de uma linha na tabela abre o painel contextual com os dados completos do documento, seu histórico de eventos e apenas a próxima ação compatível com o estado atual da operação.

---

## 3. Arquitetura do Sistema e Segurança

### 3.1 Organização em Camadas

O sistema foi construído como um **monólito modular em Python e Streamlit**, empacotado sob `src/erp/`. Essa decisão atende diretamente à infraestrutura exigida pela disciplina (deploy unificado no Streamlit Community Cloud vinculado ao GitHub) e evita a complexidade artificial de manter uma API HTTP separada para um sistema departamental acadêmico, preservando ao mesmo tempo a separação interna entre apresentação, regras de negócio e persistência.

```mermaid
flowchart LR
    U["Usuário Autenticado"] --> ST["Interface Streamlit\n(app.py, src/erp/ui, modules/*/ui.py)"]
    G["Google OAuth 2.0 / OIDC"] --> ST
    ST --> SRV["Camada de Serviços e Autorização\n(src/erp/core, modules/*/service.py)"]
    SRV --> PG[("PostgreSQL / Supabase\n(Schema erp + Constraints + Triggers)")]
    PG --> SRV
    SRV --> ST
```

A estrutura de diretórios reflete essa divisão de responsabilidades:

```text
one-bit-erp/
├── .github/workflows/       # Integração contínua (ci.yml) e manutenção horária do Supabase
├── .streamlit/              # Tema visual (config.toml) e modelos de configuração de segredos
├── db/
│   ├── migrations/          # Evolução incremental do schema comercial (0001 a 0008)
│   ├── operations/          # Provisionamento técnico separado (probe de manutenção)
│   └── demo/                # Scripts SQL explícitos de limpeza e carga demonstrativa
├── docs/                    # Documentação técnica, modelo de dados, regras e guia de operação
├── scripts/                 # Utilitários CLI para Docker local, role restrita, testes e seeds
├── src/erp/
│   ├── core/                # Conexão Psycopg, identidade OIDC, autorização, paginação e validação
│   ├── ui/                  # Shell visual, navegação superior, componentes de tabela e formulários
│   └── modules/             # Módulos de negócio (rules.py, service.py e ui.py por domínio)
├── tests/                   # Testes unitários e de integração com PostgreSQL isolado e AppTest
├── app.py                   # Ponto de entrada da aplicação Streamlit
├── docker-compose-dev.yml   # Ambiente PostgreSQL 18 local com volume persistente
├── pyproject.toml           # Metadados e empacotamento de src/erp
└── requirements.txt         # Lista única de dependências com versões fixadas
```

### 3.2 Decisões Técnicas Principais

1. **Fronteira estrita entre Interface e Serviços:** nenhum módulo de interface (`ui.py`) abre conexões ou executa instruções SQL. Toda leitura ou escrita passa pelas classes de serviço derivadas de `AuthorizedService` (`src/erp/core/authorization.py`), o que garante que ocultar um botão na tela nunca seja a única barreira de segurança e permite testar todas as regras fora do navegador.
2. **Persistência com `psycopg` v3 e SQL Explícito:** em vez de abstrair o banco por um ORM pesado, o projeto utiliza consultas parametrizadas com `psycopg` v3 e oito migrações SQL puras (`db/migrations/`). Isso possibilitou declarar invariantes fortes diretamente no PostgreSQL — como chaves estrangeiras compostas entre itens, reservas, contagens e movimentos, colunas calculadas (`GENERATED ALWAYS AS ... STORED`), índices únicos parciais e bloqueios explícitos de linha (`SELECT ... FOR UPDATE` / `FOR SHARE`) e transação (`pg_advisory_xact_lock`).
3. **Migrações Reproduzíveis com Checksum:** a aplicação nunca altera a estrutura do banco durante a renderização de telas. As migrações são aplicadas de forma controlada, registrando o hash SHA-256 de cada arquivo em `sit_internal.schema_migrations` e abortando caso uma migração já aplicada tenha sido adulterada.
4. **Princípio do Menor Privilégio no Banco:**
   - O schema `erp` revoga todos os acessos de `PUBLIC` e não é exposto na Data API pública do Supabase.
   - A aplicação conecta-se com um papel dedicado e restrito (membro de `sit_erp_catalog`), sem privilégios administrativos (`NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`) e com permissões `GRANT` limitadas por tabela e por coluna — por exemplo, a aplicação não possui permissão SQL de `DELETE` sobre compras, vendas, ordens, movimentos de estoque, títulos, liquidações ou tabelas de auditoria.
   - A rotina agendada do GitHub Actions utiliza um segundo papel independente (`sit_erp_monitor`), restrito exclusivamente a `SELECT` em `sit_maintenance.probe` sob transação `READ ONLY` e conexão TLS obrigatória.

---

## 4. Modelo de Dados (MER e MERE)

O banco de dados do sistema é composto por **24 tabelas e 1 visão (`erp.cash_movements`)** no schema `erp`, totalizando **66 chaves estrangeiras**, além de duas estruturas técnicas auxiliares em schemas separados (`sit_internal.schema_migrations` e `sit_maintenance.probe`). O detalhamento físico completo de todas as tabelas, colunas, tipos, restrições e índices encontra-se em [modelo-dados.md](modelo-dados.md).

### 4.1 Modelo Conceitual (MER)

A figura abaixo sintetiza as entidades centrais da operação comercial e financeira:

![MER conceitual do One Bit ERP](diagrams/mer.svg)

O diagrama a seguir apresenta a visão integrada de todo o domínio implementado, incluindo estoque por localização, ordens de montagem, reservas, contagens físicas, financeiro e governança de acesso:

```mermaid
erDiagram
    SUPPLIERS ||--o{ PURCHASES : "fornece"
    PURCHASES ||--|{ PURCHASE_ITEMS : "contem"
    PURCHASES ||--|{ PURCHASE_EVENTS : "registra"
    PURCHASES |o--o| FINANCIAL_TITLES : "gera conta a pagar"

    CATEGORIES ||--o{ PRODUCTS : "classifica"
    PRODUCTS ||--o{ PURCHASE_ITEMS : "adquirido em"
    PRODUCTS ||--o{ SALE_ITEMS : "vendido em"
    PRODUCTS ||--o{ STOCK_POSITIONS : "estocado em"
    STOCK_LOCATIONS ||--o{ STOCK_POSITIONS : "localiza"
    STOCK_LOCATIONS ||--o{ PURCHASE_ITEMS : "destino"
    STOCK_LOCATIONS ||--o{ SALE_ITEMS : "origem"

    CUSTOMERS ||--o{ SALES : "compra"
    SALES ||--|{ SALE_ITEMS : "contem"
    SALES ||--|{ SALE_EVENTS : "registra"
    SALES |o--o| FINANCIAL_TITLES : "gera conta a receber"
    SALES ||--o| ASSEMBLY_ORDERS : "abre ordem (montagem)"

    ASSEMBLY_ORDERS ||--|{ STOCK_RESERVATIONS : "reserva pecas"
    ASSEMBLY_ORDERS ||--|{ ASSEMBLY_EVENTS : "registra etapas"
    SALE_ITEMS ||--o| STOCK_RESERVATIONS : "vincula item"
    STOCK_POSITIONS ||--o{ STOCK_RESERVATIONS : "compromete saldo"

    STOCK_POSITIONS ||--o{ STOCK_MOVEMENTS : "movimenta fisico"
    STOCK_POSITIONS ||--o{ INVENTORY_COUNTS : "auditada por"
    INVENTORY_COUNTS |o--o| STOCK_MOVEMENTS : "gera ajuste"
    INVENTORY_COUNTS |o--o{ INVENTORY_COUNTS : "corrige anterior"

    FINANCIAL_TITLES ||--o{ SETTLEMENTS : "liquidado por"
    SETTLEMENTS ||--|{ FINANCIAL_EVENTS : "registra caixa"

    USERS ||--o{ USER_ACCESS : "gerencia"
    USER_ACCESS ||--o{ ACCESS_AUDIT : "audita perfil"
    USERS ||--o{ CATALOG_AUDIT : "audita cadastro"
```

### 4.2 Especializações no Modelo Estendido (MERE)

Duas entidades do domínio possuem especializações **totais e disjuntas** (toda ocorrência pertence a exatamente um subtipo), mapeadas fisicamente em tabela única com coluna discriminadora validada por `CHECK`:

![MERE: especializações totais e disjuntas](diagrams/mere.svg)

| Supertipo | Subtipos | Implementação Física e Restrições no PostgreSQL |
| :--- | :--- | :--- |
| **Venda** (`erp.sales`) | **Componentes** (`COMPONENTS`) e **Montagem** (`ASSEMBLY`) | Coluna `kind` combinada com `sales_service_fee_check`: exige `service_fee = 0` em vendas diretas de componentes e `service_fee > 0` em vendas com montagem de PC. |
| **Título Financeiro** (`erp.financial_titles`) | **Conta a Pagar** (`PAYABLE`) e **Conta a Receber** (`RECEIVABLE`) | Coluna `kind` combinada com `financial_titles_origin_check`: obriga `PAYABLE` a referenciar apenas `purchase_id` (`sale_id IS NULL`) e `RECEIVABLE` a referenciar apenas `sale_id` (`purchase_id IS NULL`), ambos com `UNIQUE`. |

Clientes (`customers`), fornecedores (`suppliers`) e usuários autenticados (`users`) foram mantidos em tabelas independentes por exercerem papéis, ciclos de vida e regras de acesso distintos no domínio, evitando generalizações artificiais.

### 4.3 Diretrizes Físicas de Integridade e Precisão

- **Precisão Monetária:** todos os valores financeiros utilizam `NUMERIC(14,2)` no PostgreSQL e `decimal.Decimal` no Python, evitando erros de arredondamento de ponto flutuante (`float`). Subtotais de itens (`line_total`) e divergências de inventário (`delta`) são colunas geradas pelo próprio SGBD.
- **Snapshots Históricos nos Documentos:** pedidos de compra, vendas e contagens copiam o nome do parceiro comercial, nome do produto, `SKU`, local e preço/custo unitário vigentes no momento da operação. Alterações futuras no catálogo não distorcem documentos históricos nem comprovantes já emitidos.
- **Temporalidade Dupla:** o modelo separa datas de competência/operação (`DATE`, como `ordered_on`, `received_on`, `quoted_on`, `confirmed_on`, `due_on`, `settled_on`) dos carimbos exatos de gravação (`TIMESTAMPTZ`, como `created_at`, `occurred_at`), apresentados no fuso `America/Fortaleza`.

---

## 5. Integração entre Módulos

Nenhuma área operacional funciona de maneira isolada. Os serviços coordenam alterações que cruzam múltiplos módulos dentro de uma única transação PostgreSQL: se qualquer validação ou restrição falhar no meio do caminho, toda a operação sofre `ROLLBACK`, impedindo estados parciais (como estoque baixado sem título financeiro correspondente).

```mermaid
flowchart TD
    CAD["Cadastros Ativos\n(Clientes, Fornecedores, Produtos, Locais)"]
    CMP["Compras\n(Rascunho -> Recebida)"]
    VEN["Vendas\n(Orçamento -> Confirmada -> Entregue)"]
    MON["Montagem de PC\n(Aberta -> Em Andamento -> Concluída)"]
    EST["Estoque e Inventário\n(Físico, Reservado, Disponível e Movimentos)"]
    FIN["Financeiro\n(Contas a Pagar / Receber e Liquidações)"]
    CX["Fluxo de Caixa e Conciliação\n(View erp.cash_movements)"]

    CAD --> CMP & VEN & EST

    CMP -->|"Recebimento: +Físico (PURCHASE_IN)"| EST
    CMP -->|"Recebimento: Gera título PAYABLE"| FIN

    VEN -->|"Venda Componentes: -Físico (SALE_OUT)"| EST
    VEN -->|"Venda Montagem: +Reservado e abre Ordem"| MON
    MON -->|"Reserva ativa reduz Disponível"| EST
    MON -->|"Início em bancada: -Reservado e -Físico (ASSEMBLY_OUT)"| EST
    MON -->|"Conclusão com testes libera Entrega"| VEN
    VEN -->|"Confirmação: Gera título único RECEIVABLE"| FIN

    FIN -->|"Liquidação / Estorno"| CX
```

### Detalhamento dos Fluxos Transacionais Integrados

1. **Compra → Estoque + Contas a Pagar (`PurchaseService.receive`):**
   - Ao registrar o pedido (`DRAFT`), apenas a intenção comercial é gravada. Quando o recebimento integral é confirmado (`RECEIVED`), o serviço bloqueia o pedido e as posições `(produto, local)`, soma as quantidades recebidas ao saldo físico, registra movimentos `PURCHASE_IN`, gera um título aberto `PAYABLE` em `financial_titles` pelo valor total do pedido e grava o evento `RECEIVED`.
   - O cancelamento de uma compra já recebida exige justificativa, título financeiro ainda em aberto (`OPEN`) e saldo disponível suficiente em estoque para suportar o estorno físico (`PURCHASE_REVERSAL`), cancelando simultaneamente o título a pagar.

2. **Venda de Componentes → Estoque + Contas a Receber + Comprovante (`SaleService.confirm`):**
   - Orçamentos (`QUOTE`) não bloqueiam estoque nem geram cobrança. Na confirmação (`CONFIRMED`), o serviço bloqueia as posições envolvidas, valida se o **saldo disponível** (`quantity - reserved`) cobre todos os itens, deduz o saldo físico (`SALE_OUT`), cria o título `RECEIVABLE` em `financial_titles` e habilita o download do comprovante interno em **PDF** e **TXT**. A etapa posterior de entrega (`DELIVERED`) registra data e autor da retirada sem duplicar baixas ou títulos.

3. **Venda com Montagem → Reserva → Execução Técnica → Entrega (`SaleService` + `AssemblyService`):**
   - Na confirmação de uma venda do tipo `ASSEMBLY`, o sistema gera um **único título a receber** (somando componentes + `service_fee`, sem duplicar cobrança na bancada), abre uma ordem em `assembly_orders` (`OPEN`) e cria registros em `stock_reservations` (`ACTIVE`), incrementando o saldo `reserved` nas posições de estoque. Assim, as peças continuam fisicamente na loja até o técnico iniciar o serviço, mas já ficam indisponíveis para vendas concorrentes no balcão.
   - Quando a montagem é iniciada (`IN_PROGRESS`), as reservas passam a `CONSUMED` e ocorre a baixa física (`ASSEMBLY_OUT`).
   - A conclusão (`COMPLETED`) exige o preenchimento das notas de testes e conferência técnica, destravando o registro de entrega da venda ao cliente.
   - Se a venda for cancelada enquanto a ordem estava aberta, as reservas são apenas liberadas (`RELEASED`); se a montagem já havia iniciado, o sistema exige confirmação de devolução física das peças à posição de estoque, gerando movimentos compensatórios `ASSEMBLY_REVERSAL` (`RETURNED`) e cancelando o título financeiro aberto.

4. **Contagem Física de Inventário → Ajuste de Estoque (`InventoryService.count`):**
   - Permite auditar qualquer par ativo `(produto, local)` mediante justificativa e controle otimista de revisão (`revision`). O banco impede contagens abaixo da quantidade reservada (`counted_quantity >= reserved_before`), protegendo ordens de montagem em andamento. Havendo divergência (`delta <> 0`), um movimento assinado `INVENTORY_ADJUSTMENT` é gravado na mesma transação; conferências sem divergência registram a auditoria sem criar movimento artificial nem afetar o caixa.

5. **Liquidação, Estorno e Fluxo de Caixa (`FinanceService`):**
   - Receber mercadoria ou confirmar venda representa competência/obrigação, não movimentação imediata de caixa. O dinheiro só entra ou sai do caixa quando o título aberto sofre liquidação integral (`settlements`), registrando data, forma de pagamento (`PIX`, `CASH`, `TRANSFER`, `CARD`, `OTHER`) e autor.
   - Caso um pagamento ou recebimento precise ser desfeito, o estorno (`REVERSED`) não apaga o lançamento original: a visão `erp.cash_movements` mantém a movimentação na data em que ocorreu e projeta o lançamento de sinal oposto na data do estorno, reabrindo o título para nova baixa correta. A rotina de conciliação confere se todos os títulos batem com o total de suas compras/vendas de origem, liquidações ativas e impacto líquido no caixa.

---

## 6. Regras de Negócio e Preparação para o BI (2ª VA)

O catálogo pormenorizado de regras e máquinas de estado encontra-se em [regras-e-fluxos.md](regras-e-fluxos.md). O quadro abaixo resume as principais garantias implementadas em dupla camada (serviço Python + restrição física no PostgreSQL):

| Regra de Negócio | Validação na Camada de Serviço | Garantia Física no PostgreSQL |
| :--- | :--- | :--- |
| **Proibição de venda ou baixa acima do disponível** | Bloqueio `FOR UPDATE` das posições em ordem determinística e validação de `quantity - reserved` antes de confirmar. | `CHECK (quantity >= 0)` e `CHECK (reserved >= 0 AND reserved <= quantity)` em `stock_positions`. |
| **Origem financeira exclusiva e sem cobrança duplicada** | Criação atômica do título único junto ao recebimento da compra ou confirmação da venda. | `UNIQUE(purchase_id)`, `UNIQUE(sale_id)` e `CHECK` exclusivo entre `PAYABLE` e `RECEIVABLE`. |
| **Uma única liquidação ativa por título pelo valor exato** | Bloqueio coordenado `origem → título → liquidação` e verificação de ordem cronológica das datas. | FK composta `(title_id, kind, amount)` e índice único parcial `WHERE status = 'ACTIVE'` em `settlements`. |
| **Idempotência contra duplo clique e reexecução do Streamlit** | Conferência de `request_key` / `operation_key` com `payload_hash` e advisory locks transacionais. | Restrições `UNIQUE` em todas as chaves UUID de criação, confirmação, recebimento, entrega, contagem e estorno. |
| **Integridade de movimentos e reversões de estoque** | Geração vinculada ao item de compra, item de venda ou contagem de inventário. | `CHECK` de sinal/origem em `stock_movements`, FKs compostas para a posição e `UNIQUE(reversal_of)`. |
| **Proteção de reservas durante contagens de inventário** | Comparação de `expected_revision` sob lock e recusa de quantidade menor que o reservado. | Trigger `advance_stock_revision` e `CHECK (counted_quantity >= reserved_before)` em `inventory_counts`. |
| **Preservação de histórico cadastral e transacional** | Exclusão permitida só para cadastros sem vínculos; inativação nos demais casos; cancelamento por evento/reversão. | FKs restritivas sem `ON DELETE CASCADE`, snapshots nos itens e ausência de privilégio `DELETE` transacional na role do app. |

### Suporte Analítico para a 2ª VA

Em conformidade com a Seção 9.3 da especificação da disciplina, nenhuma operação sobrescreve registros passados de forma destrutiva. Todas as transições relevantes ficam gravadas em tabelas próprias de eventos (`purchase_events`, `sale_events`, `assembly_events`, `financial_events`), movimentos assinados (`stock_movements`), auditoria (`catalog_audit`, `access_audit`) e snapshots comerciais, permitindo extrair séries temporais confiáveis de faturamento, volume de compras, giro e ajustes de estoque, tempo entre abertura/início/conclusão de montagens, inadimplência e evolução de caixa na 2ª VA.

---

## 7. Verificação, Testes e Referências

A qualidade funcional e a integridade transacional do projeto são verificadas por uma suíte automatizada de **153 testes** (`tests/unit/` e `tests/integration/`), executada por `scripts/run_tests.py` e validada continuamente via GitHub Actions (`.github/workflows/ci.yml`) em Python 3.13 e Python 3.14.

- **Testes unitários:** validam formatação monetária e de datas em padrão brasileiro, normalização de itens, cálculo de taxas de montagem, regras de entrada de inventário/financeiro, geração de comprovante PDF, rotina de manutenção e estados iniciais de autenticação.
- **Testes de integração e interface:** criam bancos PostgreSQL temporários isolados com aplicação completa das oito migrações (`0001` a `0008`) e conexão restrita real, testando fluxos completos ponta a ponta, tentativas de violação de saldo sob concorrência, rollback após falha intermediária, idempotência de requisições repetidas, ciclos dos scripts SQL demonstrativos, geração de PDF, governança de perfis e navegação/formulários via `streamlit.testing.v1.AppTest`. O executor falha explicitamente caso qualquer teste seja ignorado (*skipped*).

### Documentos Complementares

- [Modelo Relacional e Dicionário de Dados](modelo-dados.md) — detalhamento das 24 tabelas, view de caixa, chaves estrangeiras, restrições SQL e índices.
- [Regras de Negócio e Máquinas de Estado](regras-e-fluxos.md) — ciclo de vida detalhado de cada documento, pré-condições de transição e controle de acesso.
- [Guia de Execução Local, Implantação e Operação](implantacao-e-operacao.md) — instruções passo a passo para ambiente Docker, Supabase, Google OAuth, Streamlit Community Cloud e roteiro de avaliação.
- [Especificação Oficial da Disciplina (PDF)](Estrutura%20do%20projeto%20SI%202026-2.pdf) — documento de requisitos da disciplina Sistemas de Informação e Tecnologias (UFAPE — 2026.2).
