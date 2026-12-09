# Guia de Execução Local, Implantação e Operação — One Bit ERP

Este guia reúne os procedimentos para executar e testar o **One Bit ERP** em máquina local, bem como os passos para provisionar o banco no **Supabase**, configurar o **Google OAuth 2.0**, publicar a aplicação no **Streamlit Community Cloud** e manter a rotina automatizada de atividade via **GitHub Actions**.

---

## 1. Ambiente de Desenvolvimento Local

### 1.1 Pré-requisitos

- **Python 3.13+** com módulo `venv`
- **Docker** com **Docker Compose v2** (utilizado para subir o PostgreSQL 18 isolado em `docker-compose-dev.yml`)
- Credenciais OAuth 2.0 de um cliente Web no Google Cloud Console com URI de redirecionamento `http://localhost:8501/oauth2callback`

### 1.2 Passo a Passo de Inicialização

Na raiz do repositório:

```bash
# 1. Criar ambiente virtual e instalar dependências fixadas (inclui pacote local src/erp)
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

# 2. Gerar .env local com senha administrativa aleatória (0600) e subir o PostgreSQL 18
python3 scripts/dev_db.py init
python3 scripts/dev_db.py up
python3 scripts/dev_db.py check

# 3. Aplicar as 8 migrações versionadas (0001 a 0008) com verificação de checksum
python3 scripts/dev_db.py migrate

# 4. Provisionar o papel restrito da aplicação (sit_erp_app) e gravar SIT_DATABASE_URL no .env
.venv/bin/python scripts/configure_app.py
```

> **Observação:** caso a porta `5432` já esteja em uso na máquina, edite `POSTGRES_PORT` no arquivo `.env` gerado pelo passo `init` antes de executar `up` e `configure_app.py`. Para encerrar o container preservando o volume de dados, utilize `python3 scripts/dev_db.py down` (evite `down -v`).

### 1.3 Configurar Autenticação Google Local

Copie o modelo `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` (arquivo ignorado pelo Git) e preencha os dados do cliente OAuth local e os e-mails autorizados:

```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "GERE_UMA_CHAVE_ALEATORIA_FORTE"
client_id = "SEU_CLIENT_ID.apps.googleusercontent.com"
client_secret = "SEU_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[access]
allowed_emails = ["seu-email@gmail.com"]
admin_emails = ["seu-email@gmail.com"]
```

Para gerar rapidamente um `cookie_secret` seguro:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Em desenvolvimento local, `SIT_DATABASE_URL` é lida automaticamente do `.env`, não sendo necessário descomentar `[database]` no `secrets.toml`.

### 1.4 Iniciar a Aplicação

```bash
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Acesse `http://localhost:8501` no navegador e autentique-se com uma conta listada em `allowed_emails`.

### 1.5 Carga Demonstrativa Opcional e Suíte de Testes

Para popular o banco local com uma massa completa de dados fictícios (cadastros ativos e inativos, compras recebidas e canceladas, vendas diretas, ordens de montagem em todas as etapas, contagens de inventário, títulos vencidos/a vencer, liquidações e estornos), utilize os scripts SQL explícitos em `db/demo/` via `psql` ou DataGrip:

```bash
# Opcional: limpar apenas os registros comerciais preservando usuários e estrutura
docker compose -f docker-compose-dev.yml exec -T db \
  psql -X -U sit_admin -d sit_erp -v ON_ERROR_STOP=1 < db/demo/01_clear_local_demo.sql

# Popular dados fictícios consistentes para navegação e demonstração
docker compose -f docker-compose-dev.yml exec -T db \
  psql -X -U sit_admin -d sit_erp -v ON_ERROR_STOP=1 < db/demo/02_populate_local_demo.sql
```

Para executar a suíte completa de **153 testes automatizados** (os testes criam e destroem bancos temporários próprios no container local, sem afetar os dados de `sit_erp`):

```bash
.venv/bin/python scripts/run_tests.py
```

---

## 2. Implantação em Nuvem (Supabase + Streamlit Community Cloud)

### 2.1 Provisionamento do PostgreSQL no Supabase

1. Crie um projeto PostgreSQL no [Supabase](https://supabase.com/dashboard) (preferencialmente na região `sa-east-1` — São Paulo) e utilize a string de conexão do **Session Pooler** com TLS obrigatório (`sslmode=require`), compatível com redes IPv4 do Streamlit Community Cloud e do GitHub Actions.
2. Com a conexão administrativa do projeto, aplique em ordem os oito arquivos de `db/migrations/` (`0001_catalog.sql` até `0008_access_governance.sql`) e o script técnico `db/operations/maintenance.sql`.
3. Crie dois usuários de banco com privilégios mínimos (nunca utilize a senha do superusuário `postgres` na aplicação publicada):
   - **Usuário da aplicação:** `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`, com `GRANT CONNECT` no banco e `GRANT sit_erp_catalog`.
   - **Usuário de monitoramento:** mesmo perfil restrito de login, porém recebendo exclusivamente `GRANT sit_erp_monitor` (acesso restrito a `SELECT` em `sit_maintenance.probe`).
4. Caso deseje carregar a base demonstrativa inicial de avaliação (preservando usuários reais e perfis administrativos), os scripts correspondentes para banco remoto encontram-se em `db/demo/hml/01_clear_hml_demo.sql` e `db/demo/hml/02_populate_hml_demo.sql`.

### 2.2 Configuração do Google OAuth 2.0 de Produção

1. No [Google Cloud Console](https://console.cloud.google.com/), configure a tela de permissão OAuth e crie um cliente **Aplicativo da Web** exclusivo para o ambiente publicado.
2. Em **URIs de redirecionamento autorizados**, cadastre o endereço HTTPS exato da aplicação no Streamlit Community Cloud:
   ```text
   https://<SEU-SUBDOMINIO>.streamlit.app/oauth2callback
   ```
3. Se o aplicativo OAuth estiver em modo *Testing*, inclua na lista de usuários de teste todas as contas que acessarão o sistema (incluindo o e-mail institucional/Google do professor avaliador).

### 2.3 Publicação no Streamlit Community Cloud

1. Conecte o repositório GitHub em [share.streamlit.io](https://share.streamlit.io/), selecionando a branch de entrega, o arquivo principal `app.py` e **Python 3.13**.
2. Em **Advanced settings → Secrets**, preencha a configuração seguindo o modelo `.streamlit/secrets.prod.toml.example`:

```toml
[database]
url = "postgresql://USUARIO_APP_RESTRITO.<PROJECT_REF>:SENHA@HOST_POOLER.supabase.com:5432/postgres?sslmode=require"

[auth]
redirect_uri = "https://<SEU-SUBDOMINIO>.streamlit.app/oauth2callback"
cookie_secret = "SEGREDO_EXCLUSIVO_DE_PRODUCAO"
client_id = "CLIENT_ID_PRODUCAO.apps.googleusercontent.com"
client_secret = "CLIENT_SECRET_PRODUCAO"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[access]
allowed_emails = ["email-autor@gmail.com", "email-docente@ufape.edu.br"]
admin_emails = ["email-autor@gmail.com", "email-docente@ufape.edu.br"]
```

### 2.4 Rotina Automatizada de Manutenção do Supabase (GitHub Actions)

Projetos no plano gratuito do Supabase podem ser pausados automaticamente após dias consecutivos sem atividade. Para evitar indisponibilidade durante o período de avaliação, o repositório inclui o workflow `.github/workflows/supabase-maintenance.yml`, que executa `scripts/maintain_supabase.py` de hora em hora (`cron: '0 * * * *'`):

1. No GitHub, acesse **Settings → Secrets and variables → Actions → New repository secret**.
2. Crie o segredo `SUPABASE_MAINTENANCE_DSN` contendo a URI de conexão (com `sslmode=require`) do **usuário exclusivo de monitoramento** (`sit_erp_monitor`).
3. Na aba **Actions → Supabase maintenance**, acione **Run workflow** uma vez para validar a leitura técnica (`status: "ok"`) e mantenha o agendamento ativo na branch principal. Os logs emitem apenas código de status, número da tentativa e duração, sem expor host ou credenciais.

---

## 3. Roteiro Sugerido para Validação e Demonstração (1ª VA)

O fluxo abaixo percorre todos os módulos exigidos na avaliação e evidencia a integração transacional e a persistência no banco:

1. **Acesso e Governança:** acessar a URL publicada, autenticar-se com Google, verificar a saudação no cabeçalho e inspecionar a tela **Usuários e perfis** (perfis *Administrador* e *Operador* e histórico auditado).
2. **Visão Operacional (`Início`) e Cadastros:** conferir os indicadores de pendências na tela inicial, abrir **Cadastros** para criar ou editar um produto/cliente e demonstrar que registros já vinculados a operações não podem ser apagados fisicamente, apenas inativados.
3. **Compra → Estoque + Contas a Pagar:** em **Compras**, criar um pedido para um fornecedor ativo e confirmar o recebimento; em seguida, abrir **Estoque** (aba *Movimentações*) e **Contas a pagar** para evidenciar a entrada física e o título gerado automaticamente.
4. **Venda Direta e Comprovante PDF:** em **Vendas**, registrar um orçamento de componentes, confirmá-lo (observando a baixa imediata do disponível e a geração do título em **Contas a receber**), registrar a entrega e baixar o **Comprovante PDF**.
5. **Venda com Montagem Sob Encomenda:** registrar e confirmar uma venda do tipo *Montagem* com taxa de serviço; mostrar em **Estoque** o aumento do saldo *Reservado* sem redução imediata do *Físico*; avançar em **Montagem** pelas etapas *Iniciar* (consumindo a reserva) e *Concluir* (registrando os testes técnicos), finalizando a entrega na venda sem duplicidade de cobrança financeira.
6. **Contagem de Inventário:** em **Estoque → Contagem**, registrar uma conferência física justificada com diferença de unidades e verificar o ajuste rastreável no extrato de movimentos.
7. **Financeiro, Estorno e Conciliação:** liquidar um título a pagar e um a receber, consultar o reflexo imediato em **Fluxo de caixa** (resumo, movimentações e aba *Conciliação* com zero inconsistências) e demonstrar um estorno ou cancelamento permitido preservando todo o histórico para a 2ª VA.
