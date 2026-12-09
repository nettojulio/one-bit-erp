# Regras de Negócio, Fluxos e Governança — One Bit ERP

Este documento especifica as regras operacionais, as transições de estado permitidas em cada módulo e a política de controle de acesso implementadas nos serviços (`src/erp/modules/*/service.py`) e nas restrições do banco de dados do **One Bit ERP**.

---

## 1. Autenticação, Autorização e Perfis de Acesso

1. **Autenticação OAuth 2.0 / OIDC Obrigatória:** nenhuma tela operacional ou consulta de dados é exibida sem sessão Google válida (`st.login` / `st.user`), verificando emissor (`https://accounts.google.com`), e-mail verificado, identificador estável (`sub`) e tempo de expiração. Sessões expiradas ou inválidas limpam o estado local e acionam logout imediato.
2. **Dupla Barreira de Autorização (Allowlist + Banco):** para executar qualquer método nos serviços (`AuthorizedService`), o e-mail autenticado precisa constar na lista de contas permitidas do ambiente (`[access].allowed_emails`) e corresponder a um usuário ativo em `erp.users` e, quando registrado em `erp.user_access`, ativo e não demonstrativo.
3. **Perfis Internos (`Administrador` e `Operador`):**
   - **Administrador (`ADMIN`):** acesso completo a todos os módulos operacionais/financeiros e exclusividade no gerenciamento da área **Usuários e Perfis** (cadastro prévio de contas, alteração de perfil, ativação/inativação e consulta da trilha `access_audit`).
   - **Operador (`OPERATOR`):** acesso completo às rotinas de Início, Cadastros, Compras, Vendas, Montagem, Estoque e Financeiro, com bloqueio nos serviços de gestão de usuários e permissões.
4. **Proteção de Contas Críticas e Contas Demonstrativas:**
   - A própria conta logada e os administradores reais autorizados nos Secrets (`admin_emails`) não podem ser desativados ou rebaixados pela interface, evitando perda acidental de governança do ambiente.
   - Contas marcadas como demonstrativas exigem domínio `@example.invalid` e permanecem bloqueadas para login real mesmo que listadas por engano na configuração.

---

## 2. Cadastros Mestres e Integridade Histórica

1. **Validação e Normalização:** nomes, `SKU`, e-mails e telefones têm espaços excedentes removidos; produtos exigem categoria ativa existente, `SKU` único, preço de venda não negativo (`>= 0`) e estoque mínimo inteiro (`>= 0`).
2. **Exclusão Física vs. Inativação Lógica:**
   - Um cadastro só pode ser excluído fisicamente enquanto não possuir nenhum vínculo em compras, vendas, produtos ou posições de estoque.
   - Quando já referenciado por qualquer operação histórica, a tentativa de exclusão é recusada e o registro deve ser **inativado** (`active = false`). Cadastros inativos deixam de ser aceitos em novas compras, vendas, orçamentos ou contagens, mas continuam íntegros nas consultas históricas.
3. **Concorrência Otimista e Auditoria:** toda edição ou exclusão compara o `updated_at` lido pela tela sob bloqueio `FOR UPDATE`, evitando que um usuário sobrescreva alterações simultâneas de outro, e grava os estados anterior e posterior em `erp.catalog_audit`.

---

## 3. Ciclo de Compras

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Registrar pedido de compra
    DRAFT --> RECEIVED : Confirmar recebimento integral
    DRAFT --> CANCELLED : Cancelar rascunho (com justificativa)
    RECEIVED --> CANCELLED : Cancelar compra recebida (titulo aberto + saldo disponivel)
```

- **Composição do Pedido:** exige fornecedor ativo, entre 1 e 100 linhas de itens com produtos e locais ativos, quantidades inteiras positivas (`> 0`), custo unitário positivo (`> 0`) e data de vencimento igual ou posterior à data do pedido (`due_on >= ordered_on`). Não é permitido repetir o mesmo par `(produto, local)` no mesmo pedido.
- **Recebimento Atômico (`DRAFT → RECEIVED`):** a data de recebimento deve estar entre a data do pedido e a data atual (`ordered_on <= received_on <= hoje`). Em transação única, o sistema revalida que fornecedor, produtos e locais seguem ativos, bloqueia as posições de estoque, incrementa o saldo físico, grava movimentos `PURCHASE_IN` e cria um único título `PAYABLE` aberto em `financial_titles`.
- **Cancelamento e Reversão (`CANCELLED`):** exige justificativa entre 3 e 500 caracteres. Se a compra ainda estiver em `DRAFT`, apenas encerra o pedido. Se já estiver `RECEIVED`, o cancelamento só é permitido quando:
  1. O título a pagar vinculado estiver em estado `OPEN` (caso já tenha sido pago, o usuário deve primeiro estornar o pagamento no Financeiro);
  2. Todas as posições `(produto, local)` tiverem **saldo disponível** (`quantity - reserved`) suficiente para devolver as quantidades sem comprometer reservas ativas de montagem nem negativar o estoque. Atendidas as condições, grava movimentos `PURCHASE_REVERSAL` vinculados aos `PURCHASE_IN` originais e cancela o título financeiro.

---

## 4. Ciclo de Vendas e Comprovantes

```mermaid
stateDiagram-v2
    [*] --> QUOTE : Criar orcamento (Componentes ou Montagem)
    QUOTE --> CONFIRMED : Confirmar venda
    QUOTE --> CANCELLED : Cancelar orcamento
    CONFIRMED --> DELIVERED : Registrar entrega ao cliente
    CONFIRMED --> CANCELLED : Cancelar venda confirmada (antes da entrega)
```

- **Modalidades (`COMPONENTS` vs. `ASSEMBLY`):** vendas diretas de componentes exigem taxa de serviço igual a zero (`service_fee = 0.00`); vendas com montagem exigem taxa de serviço estritamente positiva (`service_fee > 0.00`), somada aos componentes no total da venda.
- **Orçamento (`QUOTE`):** congela preços unitários e dados cadastrais nos itens do pedido sem reservar peças, baixar estoque ou criar título financeiro.
- **Confirmação (`QUOTE → CONFIRMED`):** exige `quoted_on <= confirmed_on <= hoje`, cadastros ativos e saldo disponível (`quantity - reserved >= item.quantity`) para todos os itens sob bloqueio transacional:
  - Em **Componentes (`COMPONENTS`)**, reduz imediatamente o saldo físico (`SALE_OUT`) e gera o título `RECEIVABLE`.
  - Em **Montagem (`ASSEMBLY`)**, incrementa o saldo `reserved` nas posições, cria as reservas `ACTIVE`, abre a ordem de montagem (`OPEN`) e gera um **único título `RECEIVABLE`** pelo valor total (peças + serviço).
- **Comprovante Interno (PDF e TXT):** liberado somente para vendas já confirmadas (`confirmed_at IS NOT NULL`). O documento A4 gerado via `ReportLab` utiliza os snapshots históricos da venda, discrimina itens, quantidades, preços unitários, eventual serviço de montagem, situação atual (incluindo motivo de cancelamento, se cancelada) e aviso expresso em todas as páginas de que se trata de comprovante interno sem valor fiscal e sem comprovação de quitação financeira.
- **Entrega (`CONFIRMED → DELIVERED`):** exige `confirmed_on <= delivered_on <= hoje`. Em vendas com montagem, só é permitida após a ordem de montagem estar `COMPLETED` e com `delivered_on >= completed_on`. Vendas já entregues não admitem cancelamento neste recorte.
- **Cancelamento de Venda Confirmada (`CONFIRMED → CANCELLED`):** exige justificativa (3 a 500 caracteres) e título a receber em estado `OPEN` (recebimentos já liquidados exigem estorno financeiro prévio). Reverte o estoque (`SALE_REVERSAL`) ou aciona o cancelamento sincronizado da ordem de montagem, cancelando também o título a receber.

---

## 5. Ciclo Operacional — Montagem de Computadores e Reservas

```mermaid
stateDiagram-v2
    [*] --> OPEN : Venda ASSEMBLY confirmada (reservas ACTIVE)
    OPEN --> IN_PROGRESS : Iniciar montagem em bancada (reservas CONSUMED + baixa ASSEMBLY_OUT)
    OPEN --> CANCELLED : Venda cancelada antes do inicio (reservas RELEASED)
    IN_PROGRESS --> COMPLETED : Concluir com registro de testes
    IN_PROGRESS --> CANCELLED : Venda cancelada com devolucao fisica das pecas (RETURNED + ASSEMBLY_REVERSAL)
    COMPLETED --> CANCELLED : Venda cancelada antes da entrega com devolucao fisica (RETURNED + ASSEMBLY_REVERSAL)
```

- **Separação entre Reserva e Baixa Física:** reservar na confirmação da venda protege as peças para o cliente enquanto o computador aguarda vez na bancada, sem distorcer o saldo físico do depósito antes de a montagem realmente começar.
- **Início da Montagem (`OPEN → IN_PROGRESS`):** exige `opened_on <= started_on <= hoje`, converte as reservas de `ACTIVE` para `CONSUMED`, deduz simultaneamente `quantity` e `reserved` em `stock_positions` e grava as saídas físicas `ASSEMBLY_OUT`.
- **Conclusão Técnica (`IN_PROGRESS → COMPLETED`):** exige `started_on <= completed_on <= hoje` e preenchimento obrigatório do relatório de testes e conferência final (`completion_notes`, entre 3 e 1000 caracteres). Não gera novo título financeiro, pois o serviço já compõe o título único da venda.
- **Cancelamento com Proteção Física:** se a venda for cancelada com a ordem ainda `OPEN`, basta liberar o saldo reservado (`RELEASED`). Se a ordem já estiver `IN_PROGRESS` ou `COMPLETED` (mas a venda ainda não entregue), os componentes já saíram fisicamente para a bancada; por isso, o serviço exige confirmação explícita de restituição integral das peças (`components_returned = True`), devolvendo o saldo às posições via movimentos `ASSEMBLY_REVERSAL` e marcando as reservas como `RETURNED`.

---

## 6. Estoque, Disponibilidade e Inventário Físico

1. **Equação Fundamental de Disponibilidade:** para qualquer produto e local, o sistema mantém a invariante:
   $$\text{Disponível} = \text{Físico } (\texttt{quantity}) - \text{Reservado } (\texttt{reserved}) \ge 0$$
2. **Alerta de Estoque Mínimo:** uma posição de produto ativo em local ativo entra em alerta operacional no painel `Início` e no filtro de `Estoque` sempre que `quantity - reserved < minimum_stock`.
3. **Contagem Física e Ajustes (`InventoryService.count`):**
   - Exige produto e local ativos, quantidade contada inteira não negativa, justificativa obrigatória (3 a 500 caracteres) e número de revisão (`expected_revision`) idêntico ao da posição no momento da gravação. Se ocorrer qualquer compra, venda, reserva ou outra contagem entre a leitura da tela e a confirmação, a revisão muda e o sistema bloqueia a gravação desatualizada.
   - A quantidade contada nunca pode ser menor que o saldo reservado (`counted_quantity >= reserved`), obrigando a tratar eventuais ordens de montagem afetadas antes de reduzir o estoque reservado.
   - Quando `delta = counted_quantity - quantity_before` é diferente de zero, o saldo físico é ajustado e um movimento `INVENTORY_ADJUSTMENT` é gravado; quando `delta = 0`, a conferência fica registrada no histórico de contagens sem gerar movimentação física. Ajustes de estoque nunca geram lançamentos automáticos no caixa.
   - Erros de digitação em uma contagem anterior são corrigidos por uma **nova contagem vinculada** (`corrects_id`), preservando integralmente o registro original.

---

## 7. Financeiro, Fluxo de Caixa e Conciliação

```mermaid
stateDiagram-v2
    [*] --> OPEN : Compra recebida (PAYABLE) ou Venda confirmada (RECEIVABLE)
    OPEN --> SETTLED : Liquidacao integral (gera entrada/saida no caixa)
    SETTLED --> OPEN : Estorno justificado (lanca movimento inverso no caixa)
    OPEN --> CANCELLED : Cancelamento da compra ou venda de origem
```

1. **Separação entre Competência (Título) e Caixa (Liquidação):** títulos em `financial_titles` representam obrigações a pagar ou direitos a receber gerados exclusivamente por compras recebidas ou vendas confirmadas (não existem títulos avulsos desvinculados de operação). O caixa só é sensibilizado pelas liquidações em `settlements`.
2. **Classificação de Vencimento:** títulos `OPEN` são agrupados dinamicamente pela comparação entre `due_on` e a data atual em *Vencidos* (`due_on < hoje`), *Vencem hoje* (`due_on = hoje`) e *A vencer* (`due_on > hoje`).
3. **Liquidação Integral (`OPEN → SETTLED`):** quita o valor total do título em um único lançamento ativo, exigindo meio de pagamento válido e data `settled_on` situada entre a data de confirmação/recebimento da origem (e eventual último estorno) e a data atual.
4. **Estorno Cronológico (`SETTLED → OPEN`):** exige justificativa (3 a 500 caracteres) e data `reversed_on` entre `settled_on` e hoje. Marca a liquidação como `REVERSED`, reabre o título (`OPEN`) e projeta na view `erp.cash_movements` o movimento compensatório na data do estorno, preservando intacto o registro financeiro da data original.
5. **Fluxo de Caixa e Conciliação:**
   - Para qualquer intervalo `[início, fim]`, o Fluxo de Caixa calcula em consulta SQL única o saldo de abertura (soma algébrica dos movimentos anteriores ao início), o total de entradas, o total de saídas e o saldo de fechamento:
     $$\text{Saldo Final} = \text{Saldo Inicial} + \text{Entradas} - \text{Saídas}$$
   - A verificação de conciliação (`FinanceService.reconcile`) audita todos os títulos do banco confirmando três invariantes: valor do título igual ao total da compra/venda de origem; exatamente uma liquidação ativa para títulos `SETTLED` (e zero para `OPEN` ou `CANCELLED`); e soma líquida dos movimentos de caixa do título coerente com seu estado atual.

---

## 8. Concorrência e Idempotência Transacional

Em interfaces reativas como o Streamlit, cliques repetidos ou reexecuções de sessão poderiam submeter a mesma ação mais de uma vez. O One Bit ERP neutraliza esse risco combinando três mecanismos:

- **Chaves UUID por Operação:** cada rascunho de formulário ou ação de transição recebe um UUID exclusivo; tentativas repetidas com a mesma chave e os mesmos parâmetros retornam o registro já processado de forma idempotente, enquanto reutilização da chave com dados divergentes é rejeitada com erro claro.
- **Ordem Determinística de Bloqueio (`Deadlock Prevention`):** posições de estoque são sempre bloqueadas ordenadas por `(product_id, location_id)` (`src/erp/modules/inventory/locking.py`), e operações cruzadas seguem sempre a hierarquia `venda/compra → ordem/título → reservas/liquidação → posições de estoque`.
- **Advisory Locks por Chave:** criações de compras, vendas, contagens, liquidações e cadastros de acesso serializam chamadas concorrentes idênticas com `pg_advisory_xact_lock` dentro da transação.
