"""Venda de componentes e PCs: estoque, reservas e receber atômicos."""

from erp.core.pagination import paginate

from erp.core.formatting import COMPANY_NAME, format_decimal

from datetime import date
from decimal import Decimal
import hashlib
import json

from erp.core.validation import operation_key,positive_id,today
from erp.core.validation import validate_dates
from erp.modules.sales.rules import normalize_sale_items,normalize_service_fee
from erp.modules.assembly.workflow import locked_assembly,reserve_order,reverse_order
from erp.modules.inventory.locking import lock_positions
from erp.core.authorization import AuthorizedService,ServiceError


SaleError = ServiceError


class SaleService(AuthorizedService):
    def create(self,identity,customer_id,quoted_on,due_on,items,request_key,*,kind="COMPONENTS",service_fee="0.00"):
        with self._authorized(identity) as (connection,actor):
            key = operation_key(request_key)
            customer_id = positive_id(customer_id)
            validate_dates(quoted_on,due_on)
            items = normalize_sale_items(items)
            service_fee = normalize_service_fee(kind,service_fee)
            payload = [customer_id,str(quoted_on),str(due_on),items]
            if kind == "ASSEMBLY":
                payload.extend([kind,service_fee])
            fingerprint = hashlib.sha256(json.dumps(
                payload,sort_keys=True,default=str,
            ).encode()).hexdigest()
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,402))",(str(key),))
            existing = connection.execute("SELECT * FROM erp.sales WHERE request_key=%s FOR UPDATE",(key,)).fetchone()
            if existing:
                if existing["payload_hash"] != fingerprint or existing["created_by"] != actor:
                    raise SaleError("Essa operação já foi registrada com outros dados. Consulte a venda ou inicie outro orçamento.")
                return existing
            customer,products,locations = self._active_resources(connection,customer_id,items)
            total = sum((item["quantity"]*item["unit_price"] for item in items),Decimal("0.00"))
            total += service_fee
            if total >= Decimal("1000000000000"):
                raise SaleError("O total excede o limite monetário da venda.")
            sale = connection.execute(
                "INSERT INTO erp.sales(request_key,payload_hash,customer_id,customer_name,quoted_on,due_on,total,created_by,kind,service_fee) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                (key,fingerprint,customer_id,customer["name"],quoted_on,due_on,total,actor,kind,service_fee),
            ).fetchone()
            for item in items:
                product,location = products[item["product_id"]],locations[item["location_id"]]
                connection.execute(
                    "INSERT INTO erp.sale_items(sale_id,product_id,location_id,product_name,product_sku,location_name,quantity,unit_price) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (sale["id"],product["id"],location["id"],product["name"],product["sku"],location["name"],item["quantity"],item["unit_price"]),
                )
            self._event(connection,sale["id"],key,"CREATED",actor,quoted_on)
            return sale

    def confirm(self,identity,sale_id,confirmed_on,request_key):
        with self._authorized(identity) as (connection,actor):
            key = operation_key(request_key)
            sale,items = self._locked_sale(connection,sale_id)
            if type(confirmed_on) is not date or not sale["quoted_on"] <= confirmed_on <= today():
                raise SaleError("Data de confirmação deve estar entre a data do orçamento e hoje.")
            if sale["status"] in {"CONFIRMED","DELIVERED"}:
                if sale["confirmed_on"] != confirmed_on:
                    raise SaleError("Venda já confirmada com outra data. Histórico preservado.")
                return sale
            if sale["status"] != "QUOTE":
                raise SaleError("Venda cancelada não pode ser confirmada.")
            self._active_resources(connection,sale["customer_id"],items)
            positions = lock_positions(connection,items)
            for item in items:
                position = positions[(item["product_id"],item["location_id"])]
                if position["quantity"]-position["reserved"] < item["quantity"]:
                    raise SaleError("Estoque disponível insuficiente para todos os itens. Nenhuma baixa ou cobrança foi aplicada.")
            if sale["kind"] == "ASSEMBLY":
                reserve_order(connection,sale,items,actor,confirmed_on,key)
            else:
                for item in items:
                    connection.execute(
                        "UPDATE erp.stock_positions SET quantity=quantity-%s WHERE product_id=%s AND location_id=%s",
                        (item["quantity"],item["product_id"],item["location_id"]),
                    )
                    connection.execute(
                        "INSERT INTO erp.stock_movements(product_id,location_id,sale_item_id,kind,quantity,business_on,created_by) "
                        "VALUES (%s,%s,%s,'SALE_OUT',%s,%s,%s)",
                        (item["product_id"],item["location_id"],item["id"],-item["quantity"],confirmed_on,actor),
                    )
            self._create_receivable(connection,sale,actor)
            self._event(connection,sale["id"],key,"CONFIRMED",actor,confirmed_on)
            return connection.execute(
                "UPDATE erp.sales SET status='CONFIRMED',confirmed_by=%s,confirmed_at=now(),confirmed_on=%s,confirmation_key=%s "
                "WHERE id=%s RETURNING *",(actor,confirmed_on,key,sale["id"]),
            ).fetchone()

    def deliver(self,identity,sale_id,delivered_on,request_key):
        with self._authorized(identity) as (connection,actor):
            key = operation_key(request_key)
            sale,_ = self._locked_sale(connection,sale_id)
            if sale["status"] not in {"CONFIRMED","DELIVERED"}:
                raise SaleError("Confirme a venda antes de registrar a entrega.")
            if type(delivered_on) is not date or not sale["confirmed_on"] <= delivered_on <= today():
                raise SaleError("Data de entrega deve estar entre a confirmação e hoje.")
            if sale["status"] == "DELIVERED":
                if sale["delivered_on"] != delivered_on:
                    raise SaleError("Entrega já registrada com outra data. Histórico preservado.")
                return sale
            if sale["kind"] == "ASSEMBLY":
                order = locked_assembly(connection,sale["id"])
                if order["status"] != "COMPLETED" or delivered_on < order["completed_on"]:
                    raise SaleError("Conclua a montagem antes da entrega; a data deve ser igual ou posterior à conclusão.")
            self._event(connection,sale["id"],key,"DELIVERED",actor,delivered_on)
            return connection.execute(
                "UPDATE erp.sales SET status='DELIVERED',delivered_by=%s,delivered_at=now(),delivered_on=%s,delivery_key=%s "
                "WHERE id=%s RETURNING *",(actor,delivered_on,key,sale["id"]),
            ).fetchone()

    def cancel(self,identity,sale_id,reason,request_key,*,components_returned=False):
        with self._authorized(identity) as (connection,actor):
            key = operation_key(request_key)
            if not isinstance(reason,str) or not 3 <= len(reason.strip()) <= 500:
                raise SaleError("Informe justificativa de cancelamento entre 3 e 500 caracteres.")
            reason = reason.strip()
            sale,items = self._locked_sale(connection,sale_id)
            if sale["status"] == "CANCELLED":
                if sale["cancel_reason"] != reason:
                    raise SaleError("Venda já cancelada. Justificativa original preservada.")
                return sale
            if sale["status"] == "DELIVERED":
                raise SaleError("Venda entregue não admite cancelamento neste recorte. Devoluções estão fora do escopo inicial.")
            if sale["status"] == "CONFIRMED":
                order = locked_assembly(connection,sale["id"]) if sale["kind"] == "ASSEMBLY" else None
                title = connection.execute("SELECT * FROM erp.financial_titles WHERE sale_id=%s FOR UPDATE",(sale["id"],)).fetchone()
                if not title or title["status"] != "OPEN":
                    raise SaleError("O título deve estar aberto. Recebimento liquidado exige estorno prévio.")
                lock_positions(connection,items)
                if order:
                    reverse_order(connection,order,items,actor,reason,key,components_returned)
                else:
                    for item in items:
                        original = connection.execute(
                            "SELECT id FROM erp.stock_movements WHERE sale_item_id=%s AND kind='SALE_OUT'",(item["id"],),
                        ).fetchone()
                        if original is None:
                            raise SaleError("Movimento de origem não encontrado. Contate o responsável.")
                        connection.execute(
                            "UPDATE erp.stock_positions SET quantity=quantity+%s WHERE product_id=%s AND location_id=%s",
                            (item["quantity"],item["product_id"],item["location_id"]),
                        )
                        connection.execute(
                            "INSERT INTO erp.stock_movements(product_id,location_id,sale_item_id,kind,quantity,reversal_of,business_on,created_by) "
                            "VALUES (%s,%s,%s,'SALE_REVERSAL',%s,%s,%s,%s)",
                            (item["product_id"],item["location_id"],item["id"],item["quantity"],original["id"],today(),actor),
                        )
                connection.execute("UPDATE erp.financial_titles SET status='CANCELLED',cancelled_at=now(),cancelled_by=%s WHERE id=%s",(actor,title["id"]))
            self._event(connection,sale["id"],key,"CANCELLED",actor,today(),reason)
            return connection.execute(
                "UPDATE erp.sales SET status='CANCELLED',cancelled_at=now(),cancelled_by=%s,cancel_reason=%s,cancel_key=%s "
                "WHERE id=%s RETURNING *",(actor,reason,key,sale["id"]),
            ).fetchone()

    def page(self, identity, search="", status=None, *, page=1, page_size=25):
        if status not in {None, 'QUOTE', 'CONFIRMED', 'DELIVERED', 'CANCELLED'}:
            raise ServiceError("Situação inválida.")
        search = search.strip()
        with self._authorized(identity) as (connection, _):
            return paginate(connection,
                "SELECT * FROM erp.sales WHERE (%s='' OR customer_name ILIKE %s OR id::text=%s) "
                "AND (%s::text IS NULL OR status=%s)",
                (search, "%"+search+"%", search, status, status), order=(("id", "DESC"),),
                page=page, page_size=page_size,
                metrics={'QUOTE': "count(*) FILTER (WHERE status='QUOTE')", 'CONFIRMED': "count(*) FILTER (WHERE status='CONFIRMED')", 'DELIVERED': "count(*) FILTER (WHERE status='DELIVERED')", 'CANCELLED': "count(*) FILTER (WHERE status='CANCELLED')"})

    def list(self,identity):
        with self._authorized(identity) as (connection,_):
            return connection.execute("SELECT * FROM erp.sales ORDER BY id DESC LIMIT 500").fetchall()

    def detail(self,identity,sale_id):
        with self._authorized(identity) as (connection,_):
            sale = connection.execute("SELECT * FROM erp.sales WHERE id=%s",(positive_id(sale_id),)).fetchone()
            if not sale:
                raise SaleError("Venda não encontrada.")
            return dict(
                sale=sale,
                assembly=connection.execute("SELECT * FROM erp.assembly_orders WHERE sale_id=%s",(sale_id,)).fetchone(),
                items=connection.execute("SELECT * FROM erp.sale_items WHERE sale_id=%s ORDER BY product_id,location_id",(sale_id,)).fetchall(),
                events=connection.execute("SELECT * FROM erp.sale_events WHERE sale_id=%s ORDER BY id",(sale_id,)).fetchall(),
                title=connection.execute("SELECT * FROM erp.financial_titles WHERE sale_id=%s",(sale_id,)).fetchone(),
            )

    def receipt_pdf(self, identity, sale_id):
        from erp.modules.sales.receipt import build_receipt_pdf
        return build_receipt_pdf(self.detail(identity,sale_id))

    def receipt(self,identity,sale_id):
        detail = self.detail(identity,sale_id)
        sale = detail["sale"]
        if sale["confirmed_at"] is None:
            raise SaleError("Confirme a venda para emitir o comprovante interno.")
        clean = lambda value:" ".join(str(value).split())
        states = {"CONFIRMED":"CONFIRMADA","DELIVERED":"ENTREGUE","CANCELLED":"CANCELADA"}
        lines = [COMPANY_NAME, "COMPROVANTE INTERNO DE VENDA", "SEM VALOR FISCAL - NAO COMPROVA PAGAMENTO",
                 f"Venda: #{sale['id']}",f"Situacao: {states[sale['status']]}",f"Cliente: {clean(sale['customer_name'])}",
                 f"Confirmada em: {sale['confirmed_on']:%d/%m/%Y}",f"Vencimento: {sale['due_on']:%d/%m/%Y}",""]
        for item in detail["items"]:
            lines.append(f"{item['quantity']} x {clean(item['product_sku'])} - {clean(item['product_name'])} "
                         f"| Unitario R$ {format_decimal(item['unit_price'])} | Total R$ {format_decimal(item['line_total'])}")
        if sale["kind"] == "ASSEMBLY":
            lines.append(f"Servico de montagem: R$ {format_decimal(sale['service_fee'])}")
        lines.extend(["",f"TOTAL: R$ {format_decimal(sale['total'])}"])
        if sale["status"] == "CANCELLED":
            lines.append(f"CANCELADA: {clean(sale['cancel_reason'])}")
        return "\n".join(lines)+"\n"

    @staticmethod
    def _locked_sale(connection,sale_id):
        sale = connection.execute("SELECT * FROM erp.sales WHERE id=%s FOR UPDATE",(positive_id(sale_id),)).fetchone()
        if not sale:
            raise SaleError("Venda não encontrada.")
        items = connection.execute("SELECT * FROM erp.sale_items WHERE sale_id=%s ORDER BY product_id,location_id",(sale_id,)).fetchall()
        if not items:
            raise SaleError("Venda sem itens. Contate o responsável.")
        return sale,items

    @staticmethod
    def _active_resources(connection,customer_id,items):
        customer = connection.execute("SELECT * FROM erp.customers WHERE id=%s FOR SHARE",(customer_id,)).fetchone()
        product_ids = sorted({item["product_id"] for item in items})
        location_ids = sorted({item["location_id"] for item in items})
        products = {row["id"]:row for row in connection.execute("SELECT * FROM erp.products WHERE id=ANY(%s) ORDER BY id FOR SHARE",(product_ids,)).fetchall()}
        locations = {row["id"]:row for row in connection.execute("SELECT * FROM erp.stock_locations WHERE id=ANY(%s) ORDER BY id FOR SHARE",(location_ids,)).fetchall()}
        if (not customer or not customer["active"] or len(products)!=len(product_ids) or len(locations)!=len(location_ids)
                or any(not row["active"] for row in [*products.values(),*locations.values()])):
            raise SaleError("Cliente, produtos e locais devem existir e estar ativos.")
        return customer,products,locations

    @staticmethod
    def _create_receivable(connection,sale,actor):
        connection.execute(
            "INSERT INTO erp.financial_titles(sale_id,kind,amount,due_on,created_by) VALUES (%s,'RECEIVABLE',%s,%s,%s)",
            (sale["id"],sale["total"],sale["due_on"],actor),
        )

    @staticmethod
    def _event(connection,sale_id,key,action,actor,business_on,reason=None):
        connection.execute("INSERT INTO erp.sale_events(sale_id,operation_key,action,actor_id,business_on,reason) VALUES (%s,%s,%s,%s,%s,%s)",
                           (sale_id,key,action,actor,business_on,reason))
