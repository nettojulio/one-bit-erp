"""Ensaio dos serviços no HML com login restrito e rollback obrigatório.

Não executa OAuth/UI nem confirma operações comerciais. Preserva registros existentes;
sequências identity podem avançar normalmente mesmo após rollback.
Uso: .venv/bin/python scripts/validate_hml_flows.py
"""
from pathlib import Path
from contextlib import contextmanager
from datetime import timedelta
import tomllib,time,json,uuid
import psycopg
from psycopg.rows import dict_row
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from erp.core.errors import ServiceError
from erp.core.identity import GoogleIdentity
from erp.core.validation import today
from erp.modules.catalogs import CatalogRegistry
from erp.modules.purchases.service import PurchaseService
from erp.modules.sales.service import SaleService
from erp.modules.assembly.service import AssemblyService
from erp.modules.inventory.service import InventoryService
from erp.modules.finance.service import FinanceService

class RollbackDatabase:
    def __init__(self,conn):self.conn=conn
    @contextmanager
    def transaction(self):
        with self.conn.transaction():
            yield self.conn

def run_validation():
    ROOT=Path(__file__).resolve().parents[1]
    url=tomllib.loads((ROOT/'.streamlit/secrets.hml.toml').read_text())['database']['url']
    assert conninfo_to_dict(url)['user']=='sit_erp_hml_app.mgzednbflnkklhxnqond'
    checks=[]
    def fingerprint(conn):
        tables=conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='erp' ORDER BY tablename").fetchall()
        return {r['tablename']:conn.execute(sql.SQL("SELECT md5(coalesce(string_agg(to_jsonb(t)::text,'|' ORDER BY to_jsonb(t)::text),'')) AS hash FROM erp.{} t").format(sql.Identifier(r['tablename']))).fetchone()['hash'] for r in tables}
    def rejected(operation):
        try:operation()
        except ServiceError:return
        raise AssertionError('A operação deveria ser recusada')
    identity=GoogleIdentity('hml-flow-rollback','hml-flow@example.invalid','Ensaio HML com rollback',time.time()+600)
    key=lambda:uuid.uuid4();day=today();suffix=uuid.uuid4().hex[:10]
    with psycopg.connect(url,connect_timeout=8,row_factory=dict_row) as conn:
        assert conn.pgconn.ssl_in_use
        role=conn.execute("SELECT current_user AS role,rolsuper,rolcreatedb,rolcreaterole,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()
        assert role['role']=='sit_erp_hml_app' and not any(v for k,v in role.items() if k!='role')
        before=fingerprint(conn)
        conn.execute("SET LOCAL statement_timeout='10s'; SET LOCAL lock_timeout='3s'")
        database=RollbackDatabase(conn);allowed=[identity.email]
        catalogs=CatalogRegistry(database,allowed);purchases=PurchaseService(database,allowed);sales=SaleService(database,allowed)
        assembly=AssemblyService(database,allowed);inventory=InventoryService(database,allowed);finance=FinanceService(database,allowed)
        baseline=finance.reconcile(identity)
        baseline_cash=finance.cashflow(identity,day,day)['closing']
        category=catalogs.save(identity,'categories',dict(name='HML '+suffix,active=True))
        product=catalogs.save(identity,'products',dict(name='HML Peça '+suffix,sku='HML-'+suffix,category_id=category['id'],sale_price='30.00',minimum_stock=1,active=True))
        location=catalogs.save(identity,'stock_locations',dict(name='HML Local '+suffix,active=True))
        supplier=catalogs.save(identity,'suppliers',dict(name='HML Fornecedor '+suffix,email='',phone='',active=True))
        customer=catalogs.save(identity,'customers',dict(name='HML Cliente '+suffix,email='',phone='',active=True))
        purchase=purchases.create(identity,supplier['id'],day,day+timedelta(days=10),[dict(product_id=product['id'],location_id=location['id'],quantity=10,unit_cost='20.00')],key())
        receipt=key();purchases.receive(identity,purchase['id'],day,receipt);purchases.receive(identity,purchase['id'],day,receipt)
        finance.settle(identity,purchases.detail(identity,purchase['id'])['title']['id'],day,'TRANSFER',key())
        checks.append('compra, recebimento idempotente e pagamento')
        item=dict(product_id=product['id'],location_id=location['id'],quantity=2,unit_price='30.00')
        direct=sales.create(identity,customer['id'],day,day+timedelta(days=3),[item],key())
        confirmation=key();sales.confirm(identity,direct['id'],day,confirmation);sales.confirm(identity,direct['id'],day,confirmation);sales.deliver(identity,direct['id'],day,key())
        direct_title=sales.detail(identity,direct['id'])['title']['id']
        settlement_key=key();settlement=finance.settle(identity,direct_title,day,'PIX',settlement_key)
        assert finance.settle(identity,direct_title,day,'PIX',settlement_key)['id']==settlement['id']
        checks.append('venda direta, confirmação idempotente, entrega e recebimento idempotente')
        pc=sales.create(identity,customer['id'],day,day+timedelta(days=3),[item],key(),kind='ASSEMBLY',service_fee='10.00')
        sales.confirm(identity,pc['id'],day,key());order=sales.detail(identity,pc['id'])['assembly']['id']
        reserved=inventory.position(identity,product['id'],location['id'])
        assert reserved['quantity']==8 and reserved['reserved']==2
        rejected(lambda:inventory.count(identity,product['id'],location['id'],1,'Teste de proteção de reservas',reserved['revision'],key()))
        checks.append('reserva impede inventário abaixo do reservado')
        assembly.start(identity,order,day,key());assembly.complete(identity,order,day,'Teste funcional de homologação com rollback',key())
        sales.deliver(identity,pc['id'],day,key());finance.settle(identity,sales.detail(identity,pc['id'])['title']['id'],day,'CARD',key())
        checks.append('montagem com reserva, consumo, conclusão, entrega e recebimento')
        position=inventory.position(identity,product['id'],location['id'])
        assert position['quantity']==6 and position['reserved']==0
        count_key=key();count=inventory.count(identity,product['id'],location['id'],7,'Conferência HML com rollback',position['revision'],count_key)
        assert inventory.count(identity,product['id'],location['id'],7,'Conferência HML com rollback',position['revision'],count_key)['id']==count['id']
        checks.append('inventário ajusta saldo e repetição não duplica ajuste')
        oversized=sales.create(identity,customer['id'],day,day+timedelta(days=3),[dict(item,quantity=100)],key())
        rejected(lambda:sales.confirm(identity,oversized['id'],day,key()))
        assert sales.detail(identity,oversized['id'])['title'] is None
        checks.append('estoque insuficiente recusa confirmação sem criar título')
        canceled_sale=sales.create(identity,customer['id'],day,day+timedelta(days=3),[dict(item,quantity=1)],key())
        sales.confirm(identity,canceled_sale['id'],day,key())
        sales.cancel(identity,canceled_sale['id'],'Cancelamento de ensaio HML',key())
        assert inventory.position(identity,product['id'],location['id'])['quantity']==7
        canceled_purchase=purchases.create(identity,supplier['id'],day,day+timedelta(days=10),[dict(product_id=product['id'],location_id=location['id'],quantity=3,unit_cost='20.00')],key())
        purchases.receive(identity,canceled_purchase['id'],day,key())
        purchases.cancel(identity,canceled_purchase['id'],'Cancelamento de ensaio HML',key())
        assert inventory.position(identity,product['id'],location['id'])['quantity']==7
        checks.append('cancelamentos de venda confirmada e compra recebida restituem/revertem estoque')
        finance.reverse(identity,settlement['id'],day,'Estorno de ensaio HML',key())
        finance.settle(identity,direct_title,day,'PIX',key())
        checks.append('estorno e nova liquidação recompõem o caixa')
        reconciliation=finance.reconcile(identity)
        assert reconciliation==dict(checked=baseline['checked']+5,inconsistent=0)
        cash=finance.cashflow(identity,day,day)
        assert cash['closing']-baseline_cash==-70
        checks.append('conciliação sem inconsistências e delta de caixa -70,00')
        conn.rollback()
        assert fingerprint(conn)==before
        checks.append('rollback externo preserva todos os registros anteriores')
        result=dict(reviewed_on=day.isoformat(),scope='Serviços reais em HML com login restrito; não é teste manual de UI',application_role=role['role'],checks=checks,financial_titles_checked=reconciliation['checked'],inconsistent=0,cash_delta='-70.00',committed=False,existing_rows_preserved=True,client_tls=True)
        return result


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Salvar nova evidência em arquivo que ainda não exista; por padrão, somente stdout.')
    args=parser.parse_args()
    try:
        if args.output and args.output.exists():
            raise ValueError('O arquivo de evidência já existe.')
        result=run_validation()
        report=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
        if args.output:
            with args.output.open('x',encoding='utf-8') as output:
                output.write(report)
        print(report,end='')
    except Exception as error:
        raise SystemExit(f'Validação HML interrompida ({type(error).__name__}); consulte o estado antes de repetir.') from None
