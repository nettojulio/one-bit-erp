# One Bit — ERP

Sistema Integrado de Gestão Empresarial (**ERP**) desenvolvido para a **One Bit Atacado e Varejo de Produtos de Informática**, voltado ao comércio de componentes de hardware, periféricos e montagem de computadores sob encomenda.

Projeto prático da disciplina **Sistemas de Informação e Tecnologias** (Período 2026.2) — Bacharelado em Ciência da Computação, **Universidade Federal do Agreste de Pernambuco (UFAPE)**.

- **Autor:** Júlio Antônio de Cerqueira Neto
- **Docente:** Prof. Dr. Assuero Fonseca Ximenes

---

## Tecnologias Utilizadas

- **Linguagem:** Python 3.13+
- **Interface Web:** Streamlit (navegação modular superior, listagens paginadas em SQL e painéis de detalhes contextuais)
- **Banco de Dados:** PostgreSQL (PostgreSQL 18 via Docker no ambiente local e **Supabase** em produção com TLS obrigatório)
- **Acesso a Dados:** `psycopg` v3 com consultas SQL parametrizadas, transações explícitas, migrações versionadas (`0001` a `0008`) e papéis de banco com privilégios restritos
- **Autenticação e Controle de Acesso:** Google OAuth 2.0 / OIDC nativo do Streamlit (`Authlib`), lista de contas autorizadas e governança de perfis (*Administrador* e *Operador*)
- **Emissão de Comprovantes:** `ReportLab` (geração de comprovante interno em PDF A4 e exportação em TXT)
- **Qualidade e Automação:** Suíte de 153 testes automatizados (`unittest` + `AppTest` em bancos PostgreSQL isolados) e workflows GitHub Actions para CI e manutenção periódica do Supabase

---

## Módulos Implementados (1ª VA)

1. **Início (Painel Operacional):** visão consolidada das pendências do dia (pedidos de compra em rascunho, orçamentos abertos, vendas aguardando entrega, fila de montagem, títulos vencidos e itens abaixo do estoque mínimo) com atalhos filtrados.
2. **Cadastros Base:** gerenciamento de Clientes, Fornecedores, Categorias, Locais de Estoque e Produtos, com auditoria completa de alterações (`JSONB`), exclusão restrita a itens sem vínculo e inativação lógica para preservação histórica.
3. **Compras:** registro de pedidos por fornecedor e local de entrada, recebimento integral atômico (atualizando saldo físico e gerando título em Contas a Pagar) e cancelamento justificado com reversão.
4. **Vendas:** orçamentos e pedidos nas modalidades *Venda de Componentes* e *Venda com Montagem de PC*, baixa ou reserva automática de estoque na confirmação, controle de entrega e emissão de comprovante interno em **PDF** ou **TXT**.
5. **Montagem (Operacional):** ordens de montagem abertas automaticamente na confirmação da venda, controle de reserva e consumo físico das peças ao iniciar a bancada, registro obrigatório de testes na conclusão e reversão segura em cancelamentos.
6. **Estoque e Inventário:** separação entre saldo físico, reservado e disponível por produto e localização, alerta de estoque mínimo, extrato de movimentações físicas rastreado até o documento gerador e contagem física de inventário com ajuste auditado.
7. **Financeiro:** Contas a Pagar e Contas a Receber vinculadas às compras e vendas, controle de vencimentos, liquidação integral por meio de pagamento, estorno com preservação cronológica, **Fluxo de Caixa** por período e rotina de conciliação.
8. **Usuários e Perfis:** autenticação obrigatória via Google, distinção entre *Administrador* e *Operador*, controle otimista de revisão e trilha de auditoria de acessos, além da área reservada para o módulo de **BI** da 2ª VA.

---

## Estrutura do Repositório

```text
one-bit-erp/
├── .github/workflows/       # CI automatizado (Python 3.13/3.14) e rotina horária do Supabase
├── .streamlit/              # Configuração visual (config.toml) e exemplos de secrets.toml
├── db/
│   ├── migrations/          # 8 migrações SQL incrementais do schema erp (24 tabelas e 1 view)
│   ├── operations/          # Script técnico separado para probe de monitoramento do banco
│   └── demo/                # Scripts SQL opcionais de limpeza e carga de dados fictícios
├── docs/                    # Documentação técnica da 1ª VA, modelo de dados, regras e implantação
├── scripts/                 # Ferramentas de banco local (Docker), role restrita, seeds e testes
├── src/erp/
│   ├── core/                # Banco, identidade OIDC, autorização, paginação SQL e validações
│   ├── ui/                  # Tema visual, navegação, tabelas paginadas e componentes comuns
│   └── modules/             # Regras, serviços transacionais e telas organizadas por módulo
├── tests/                   # Testes unitários e de integração (serviços, concorrência e AppTest)
├── app.py                   # Entrada principal da aplicação Streamlit
├── docker-compose-dev.yml   # Serviço PostgreSQL 18 local com volume persistente
├── pyproject.toml           # Empacotamento local de src/erp
└── requirements.txt         # Dependências fixadas para desenvolvimento, CI e Streamlit Cloud
```

---

## Como Executar Localmente

### Pré-requisitos

- **Python 3.13+**
- **Docker** com **Docker Compose v2**
- Credenciais de um cliente Web **Google OAuth 2.0** com URI de redirecionamento `http://localhost:8501/oauth2callback`

### 1. Preparar o ambiente Python

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

### 2. Inicializar o PostgreSQL local, aplicar migrações e criar conexão restrita

```bash
python3 scripts/dev_db.py init
python3 scripts/dev_db.py up
python3 scripts/dev_db.py check
python3 scripts/dev_db.py migrate
.venv/bin/python scripts/configure_app.py
```

- `dev_db.py init` cria o arquivo `.env` local (ignorado pelo Git) com senha administrativa gerada automaticamente.
- `dev_db.py migrate` aplica as migrações `0001` a `0008` validando seus checksums SHA-256.
- `configure_app.py` cria o papel restrito `sit_erp_app` (sem privilégios de superusuário) e adiciona `SIT_DATABASE_URL` ao `.env`.

### 3. Configurar o login Google local

Copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha suas credenciais OAuth e os e-mails autorizados:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Edite `.streamlit/secrets.toml` informando `client_id`, `client_secret`, um `cookie_secret` aleatório e seu e-mail Google em `allowed_emails` e `admin_emails` (detalhes em [docs/implantacao-e-operacao.md](docs/implantacao-e-operacao.md)).

### 4. (Opcional) Popular dados fictícios para demonstração

Para carregar uma base pronta com cadastros, compras, vendas, montagens, contagens de estoque e movimentações financeiras conciliadas:

```bash
docker compose -f docker-compose-dev.yml exec -T db \
  psql -X -U sit_admin -d sit_erp -v ON_ERROR_STOP=1 < db/demo/02_populate_local_demo.sql
```

### 5. Iniciar a aplicação

```bash
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

A aplicação ficará disponível em `http://localhost:8501`.

### 6. Executar os testes automatizados

Com o container PostgreSQL local em execução:

```bash
.venv/bin/python scripts/run_tests.py
```

A suíte executa os testes unitários e integrados utilizando bancos temporários isolados (sem alterar os dados do banco `sit_erp`). Para desligar o container local preservando os dados gravados, utilize `python3 scripts/dev_db.py down`.

---

## Documentação do Projeto

- [Documento Técnico da 1ª VA](docs/documento-tecnico.md) — contextualização, escopo, arquitetura, visão do MER/MERE, integração entre módulos e síntese das regras de negócio.
- [Modelo Relacional e Dicionário de Dados](docs/modelo-dados.md) — especificação das 24 tabelas, view de fluxo de caixa, chaves estrangeiras compostas, restrições `CHECK`, triggers e matriz de privilégios SQL.
- [Regras de Negócio, Fluxos e Governança](docs/regras-e-fluxos.md) — máquinas de estado de compras, vendas, montagem, reservas e financeiro, além das políticas de concorrência, idempotência e perfis de acesso.
- [Guia de Execução Local, Implantação e Operação](docs/implantacao-e-operacao.md) — configuração completa para Docker local, Supabase, Google OAuth 2.0, Streamlit Community Cloud, rotina no GitHub Actions e roteiro de avaliação.
- [Especificação Oficial da Disciplina (PDF)](docs/Estrutura%20do%20projeto%20SI%202026-2.pdf) — requisitos e critérios avaliativos de Sistemas de Informação e Tecnologias (UFAPE — 2026.2).
