"""Carrega a fixture SQL HML somente no projeto autorizado; padrão: rollback.

Uso: .venv/bin/python scripts/populate_hml_demo.py [--apply]
Exige as 21 tabelas comerciais vazias. Não limpa nem sobrescreve dados.
Lê a conexão administrativa privada, nunca enviada à aplicação publicada.
"""

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import time
import tomllib

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from erp.core.identity import GoogleIdentity
from erp.modules.catalogs import CatalogRegistry
from erp.modules.finance.service import FinanceService
from erp.modules.inventory.service import InventoryService
from erp.modules.purchases.service import PurchaseService
from erp.modules.sales.service import SaleService
from erp.modules.assembly.service import AssemblyService


ROOT = Path(__file__).resolve().parents[1]
PROJECT_REF = "mgzednbflnkklhxnqond"
EXPECTED = dict(categories=7, customers=7, suppliers=5, stock_locations=4,
                products=13, stock_positions=29, purchases=10, purchase_items=35,
                purchase_events=20, sales=13, sale_items=44, sale_events=30,
                assembly_orders=6, stock_reservations=36, assembly_events=14,
                inventory_counts=5, stock_movements=74, financial_titles=19,
                settlements=6, financial_events=8, catalog_audit=36)


class SharedTransaction:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def transaction(self):
        yield self.connection


def fixture_sql(source):
    """Retorna o bloco transacional do SQL HML; os arquivos locais ficam intactos."""
    return source[source.index("DO $hml_demo$"):source.rindex("COMMIT;")]


def populate(apply=False):
    config = tomllib.loads((ROOT / '.streamlit/provisioning.hml.toml').read_text())
    assert config['target']['project_ref'] == PROJECT_REF, 'Projeto HML inesperado'
    connection_info = conninfo_to_dict(config['admin']['url'])
    assert connection_info['user'] == 'postgres.' + PROJECT_REF, 'Usuário/destino inesperado'
    assert connection_info['dbname'] == 'postgres', 'Database inesperado'
    assert connection_info.get('sslmode') in ('require', 'verify-ca', 'verify-full'), 'TLS obrigatório'
    source = (ROOT / 'db/demo/hml/02_populate_hml_demo.sql').read_text()
    with psycopg.connect(config['admin']['url'], connect_timeout=8, row_factory=dict_row) as conn:
        assert conn.pgconn.ssl_in_use, 'TLS não confirmado'
        conn.execute("SET LOCAL lock_timeout='5s'; SET LOCAL statement_timeout='60s'; "
                     "SET LOCAL TIME ZONE 'America/Fortaleza'")
        users_before = conn.execute('SELECT * FROM erp.users WHERE google_subject<>%s ORDER BY id', ('hml-demo-v1',)).fetchall()
        migrations = conn.execute('SELECT version,checksum FROM sit_internal.schema_migrations ORDER BY version').fetchall()
        assert {r['version'] for r in migrations} == {p.name for p in (ROOT/'db/migrations').glob('*.sql')}, 'Migrações HML incompletas ou inesperadas'
        for row in migrations:
            assert hashlib.sha256((ROOT / 'db/migrations' / row['version']).read_bytes()).hexdigest() == row['checksum'], 'Migração divergente'
        acl_before = conn.execute("SELECT oid,relacl FROM pg_class WHERE relnamespace='erp'::regnamespace ORDER BY oid").fetchall()
        conn.execute(fixture_sql(source), prepare=False)
        counts = {table: conn.execute(sql.SQL('SELECT count(*) AS n FROM erp.{}').format(sql.Identifier(table))).fetchone()['n'] for table in EXPECTED}
        assert counts == EXPECTED, 'Contagens divergem da fixture'
        assert conn.execute('SELECT * FROM erp.users WHERE google_subject<>%s ORDER BY id', ('hml-demo-v1',)).fetchall() == users_before, 'Usuários existentes alterados'
        assert conn.execute("SELECT oid,relacl FROM pg_class WHERE relnamespace='erp'::regnamespace ORDER BY oid").fetchall() == acl_before, 'Estrutura/permissões alteradas'
        sequence_collisions = []
        for table in EXPECTED:
            if table == 'stock_positions':
                continue
            sequence = conn.execute('SELECT pg_get_serial_sequence(%s,%s) AS name', ('erp.' + table, 'id')).fetchone()['name']
            state = conn.execute(sql.SQL('SELECT last_value,is_called FROM {}').format(sql.Identifier(*sequence.split('.')))).fetchone()
            maximum = conn.execute(sql.SQL('SELECT max(id) AS n FROM erp.{}').format(sql.Identifier(table))).fetchone()['n']
            if state['last_value'] + int(state['is_called']) <= maximum:
                sequence_collisions.append(table)
        assert not sequence_collisions, 'Sequência conflitante'
        cash = conn.execute('SELECT count(*) AS movements,sum(signed_amount) AS net FROM erp.cash_movements').fetchone()
        assert str(cash['net']) == '-117120.70'
        if apply:
            conn.commit()
        else:
            conn.rollback()
        report = dict(project_ref=PROJECT_REF, committed=apply, fixture_sha256=hashlib.sha256(source.encode()).hexdigest(),
                      counts=counts, existing_users_preserved=len(users_before),
                      cash=cash, sequence_collisions=sequence_collisions,
                      migrations_verified=len(migrations), structure_and_grants_preserved=True, client_tls=True)
        return report


def verify_application():
    """Valida serviços após a carga, conectando diretamente como aplicação restrita."""
    runtime = tomllib.loads((ROOT / '.streamlit/secrets.hml.toml').read_text())
    url = runtime['database']['url']
    assert conninfo_to_dict(url)['user'] == 'sit_erp_hml_app.' + PROJECT_REF
    with psycopg.connect(url, connect_timeout=8, row_factory=dict_row) as conn:
        assert conn.pgconn.ssl_in_use
        role = conn.execute('SELECT current_user AS name').fetchone()['name']
        assert role == 'sit_erp_hml_app'
        conn.execute("SET LOCAL statement_timeout='10s'")
        database = SharedTransaction(conn)
        identity = GoogleIdentity('hml-demo-v1', 'hml-demo@example.invalid', 'Demonstração HML · dados fictícios', time.time() + 600)
        allowed = [identity.email]
        catalogs = CatalogRegistry(database, allowed)
        searches = 0
        for entity in ('categories', 'customers', 'suppliers', 'stock_locations', 'products'):
            all_rows = catalogs.list(identity, entity)
            for term in ('', 'a', 'Demo', 'zz-inexistente', "' OR 1=1 --"):
                rows = catalogs.list(identity, entity, term)
                assert [row['id'] for row in rows] == [row['id'] for row in all_rows if term.lower() in row['name'].lower()]
                searches += 1
        stock = InventoryService(database, allowed)
        positions = stock.stock(identity)
        assert len(positions) == 29
        for term in ('a', 'DEMO-SSD', 'zz-inexistente', "' OR 1=1 --"):
            rows = stock.stock(identity, term)
            assert {(r['product_id'], r['location_id']) for r in rows} == {(r['product_id'], r['location_id']) for r in positions if term.lower() in r['name'].lower() or term.lower() in r['sku'].lower()}
            searches += 1
        assert len(PurchaseService(database, allowed).list(identity)) == 10
        assert len(SaleService(database, allowed).list(identity)) == 13
        assert len(AssemblyService(database, allowed).list(identity)) == 6
        reconciliation = FinanceService(database, allowed).reconcile(identity)
        assert reconciliation == dict(checked=19, inconsistent=0)
        cash = conn.execute('SELECT count(*) AS movements,sum(signed_amount) AS net FROM erp.cash_movements').fetchone()
        assert str(cash['net']) == '-117120.70'
        conn.rollback()
        return dict(application_role=role, searches_checked=searches,
                    reconciliation=reconciliation, cash=cash, client_tls=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Confirma a carga; sem este parâmetro, faz rollback.')
    parser.add_argument('--verify', action='store_true', help='Somente valida dados existentes pelo login restrito.')
    args = parser.parse_args()
    try:
        print(json.dumps(verify_application() if args.verify else populate(args.apply), ensure_ascii=False, indent=2, default=str))
    except Exception as error:
        # Diagnóstico sem expor DSN/senha/linhas sensíveis de uma exceção SQL.
        raise SystemExit(f'Povoamento HML interrompido ({type(error).__name__}); consulte o estado antes de repetir.') from None
