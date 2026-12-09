"""Compra, estoque e título a pagar na mesma transação autorizada."""

from erp.core.pagination import paginate

from datetime import date
from decimal import Decimal
import hashlib
import json

from erp.core.validation import operation_key,positive_id,today
from erp.core.validation import validate_dates
from erp.modules.purchases.rules import normalize_items
from erp.core.authorization import AuthorizedService, ServiceError
from erp.modules.inventory.locking import lock_positions


PurchaseError = ServiceError


class PurchaseService(AuthorizedService):
    def create(self, identity, supplier_id, ordered_on, due_on, items, request_key):
        with self._authorized(identity) as (connection, actor):
            key = operation_key(request_key)
            supplier_id = positive_id(supplier_id)
            validate_dates(ordered_on,due_on)
            items = normalize_items(items)
            fingerprint = hashlib.sha256(json.dumps(
                [supplier_id,str(ordered_on),str(due_on),items], sort_keys=True, default=str,
            ).encode()).hexdigest()
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,401))", (str(key),))
            existing = connection.execute("SELECT * FROM erp.purchases WHERE request_key=%s FOR UPDATE", (key,)).fetchone()
            if existing:
                if existing["payload_hash"] != fingerprint or existing["created_by"] != actor:
                    raise PurchaseError("Essa operação já foi registrada com outros dados. Consulte a compra ou inicie um novo rascunho.")
                return existing
            supplier, products, locations = self._active_resources(connection,supplier_id,items)
            total = sum((item["quantity"]*item["unit_cost"] for item in items),Decimal("0.00"))
            purchase = connection.execute(
                "INSERT INTO erp.purchases(request_key,payload_hash,supplier_id,supplier_name,ordered_on,due_on,total,created_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                (key,fingerprint,supplier_id,supplier["name"],ordered_on,due_on,total,actor),
            ).fetchone()
            for item in items:
                product = products[item["product_id"]]
                location = locations[item["location_id"]]
                connection.execute(
                    "INSERT INTO erp.purchase_items(purchase_id,product_id,location_id,product_name,product_sku,location_name,quantity,unit_cost) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (purchase["id"],product["id"],location["id"],product["name"],product["sku"],location["name"],item["quantity"],item["unit_cost"]),
                )
            self._event(connection,purchase["id"],key,"CREATED",actor,ordered_on)
            return purchase

    def receive(self, identity, purchase_id, received_on, request_key):
        with self._authorized(identity) as (connection, actor):
            key = operation_key(request_key)
            purchase, items = self._locked_purchase(connection,purchase_id)
            if type(received_on) is not date or not purchase["ordered_on"] <= received_on <= today():
                raise PurchaseError("Data de recebimento deve estar entre a data do pedido e hoje.")
            if purchase["status"] == "RECEIVED":
                if purchase["received_on"] != received_on:
                    raise PurchaseError("Compra já recebida com outra data. O histórico foi preservado.")
                return purchase
            if purchase["status"] != "DRAFT":
                raise PurchaseError("Compra cancelada não pode ser recebida.")
            self._active_resources(connection,purchase["supplier_id"],items)
            lock_positions(connection,items)
            for item in items:
                connection.execute(
                    "UPDATE erp.stock_positions SET quantity=quantity+%s WHERE product_id=%s AND location_id=%s",
                    (item["quantity"],item["product_id"],item["location_id"]),
                )
                connection.execute(
                    "INSERT INTO erp.stock_movements(product_id,location_id,purchase_item_id,kind,quantity,business_on,created_by) "
                    "VALUES (%s,%s,%s,'PURCHASE_IN',%s,%s,%s)",
                    (item["product_id"],item["location_id"],item["id"],item["quantity"],received_on,actor),
                )
            self._create_payable(connection,purchase,actor)
            self._event(connection,purchase["id"],key,"RECEIVED",actor,received_on)
            return connection.execute(
                "UPDATE erp.purchases SET status='RECEIVED',received_by=%s,received_at=now(),received_on=%s,receipt_key=%s WHERE id=%s RETURNING *",
                (actor,received_on,key,purchase["id"]),
            ).fetchone()

    def cancel(self, identity, purchase_id, reason, request_key):
        with self._authorized(identity) as (connection, actor):
            key = operation_key(request_key)
            if not isinstance(reason,str) or not 3 <= len(reason.strip()) <= 500:
                raise PurchaseError("Informe uma justificativa de cancelamento entre 3 e 500 caracteres.")
            reason = reason.strip()
            purchase, items = self._locked_purchase(connection,purchase_id)
            if purchase["status"] == "CANCELLED":
                if purchase["cancel_reason"] != reason:
                    raise PurchaseError("Compra já cancelada. A justificativa original foi preservada.")
                return purchase
            if purchase["status"] == "RECEIVED":
                title = connection.execute("SELECT * FROM erp.financial_titles WHERE purchase_id=%s FOR UPDATE", (purchase["id"],)).fetchone()
                if not title or title["status"] != "OPEN":
                    raise PurchaseError("O título deve estar aberto para cancelar. Título liquidado exige estorno prévio.")
                positions = lock_positions(connection,items)
                for item in items:
                    position = positions[(item["product_id"],item["location_id"])]
                    if position["quantity"]-position["reserved"] < item["quantity"]:
                        raise PurchaseError("Estoque disponível insuficiente para reverter esta compra. Nenhum efeito foi aplicado.")
                for item in items:
                    original = connection.execute(
                        "SELECT id FROM erp.stock_movements WHERE purchase_item_id=%s AND kind='PURCHASE_IN'", (item["id"],),
                    ).fetchone()
                    if original is None:
                        raise PurchaseError("Movimento de origem não encontrado. Contate o responsável.")
                    connection.execute(
                        "UPDATE erp.stock_positions SET quantity=quantity-%s WHERE product_id=%s AND location_id=%s",
                        (item["quantity"],item["product_id"],item["location_id"]),
                    )
                    connection.execute(
                        "INSERT INTO erp.stock_movements(product_id,location_id,purchase_item_id,kind,quantity,reversal_of,business_on,created_by) "
                        "VALUES (%s,%s,%s,'PURCHASE_REVERSAL',%s,%s,%s,%s)",
                        (item["product_id"],item["location_id"],item["id"],-item["quantity"],original["id"],today(),actor),
                    )
                connection.execute(
                    "UPDATE erp.financial_titles SET status='CANCELLED',cancelled_at=now(),cancelled_by=%s WHERE id=%s", (actor,title["id"]),
                )
            self._event(connection,purchase["id"],key,"CANCELLED",actor,today(),reason)
            return connection.execute(
                "UPDATE erp.purchases SET status='CANCELLED',cancelled_at=now(),cancelled_by=%s,cancel_reason=%s,cancel_key=%s WHERE id=%s RETURNING *",
                (actor,reason,key,purchase["id"]),
            ).fetchone()

    def page(self, identity, search="", status=None, *, page=1, page_size=25):
        if status not in {None, 'DRAFT', 'RECEIVED', 'CANCELLED'}:
            raise ServiceError("Situação inválida.")
        search = search.strip()
        with self._authorized(identity) as (connection, _):
            return paginate(connection,
                "SELECT * FROM erp.purchases WHERE (%s='' OR supplier_name ILIKE %s OR id::text=%s) "
                "AND (%s::text IS NULL OR status=%s)",
                (search, "%"+search+"%", search, status, status), order=(("id", "DESC"),),
                page=page, page_size=page_size,
                metrics={'DRAFT': "count(*) FILTER (WHERE status='DRAFT')", 'RECEIVED': "count(*) FILTER (WHERE status='RECEIVED')", 'CANCELLED': "count(*) FILTER (WHERE status='CANCELLED')"})

    def list(self, identity):
        with self._authorized(identity) as (connection, _):
            return connection.execute("SELECT * FROM erp.purchases ORDER BY id DESC LIMIT 500").fetchall()

    def detail(self, identity, purchase_id):
        with self._authorized(identity) as (connection, _):
            purchase = connection.execute("SELECT * FROM erp.purchases WHERE id=%s", (positive_id(purchase_id),)).fetchone()
            if purchase is None:
                raise PurchaseError("Compra não encontrada.")
            return {
                "purchase": purchase,
                "items": connection.execute("SELECT * FROM erp.purchase_items WHERE purchase_id=%s ORDER BY product_id,location_id", (purchase_id,)).fetchall(),
                "events": connection.execute("SELECT * FROM erp.purchase_events WHERE purchase_id=%s ORDER BY id", (purchase_id,)).fetchall(),
                "title": connection.execute("SELECT * FROM erp.financial_titles WHERE purchase_id=%s", (purchase_id,)).fetchone(),
            }

    @staticmethod
    def _locked_purchase(connection,purchase_id):
        purchase = connection.execute("SELECT * FROM erp.purchases WHERE id=%s FOR UPDATE", (positive_id(purchase_id),)).fetchone()
        if not purchase:
            raise PurchaseError("Compra não encontrada.")
        items = connection.execute("SELECT * FROM erp.purchase_items WHERE purchase_id=%s ORDER BY product_id,location_id", (purchase_id,)).fetchall()
        if not items:
            raise PurchaseError("Compra sem itens. Contate o responsável.")
        return purchase, items

    @staticmethod
    def _active_resources(connection,supplier_id,items):
        supplier = connection.execute("SELECT * FROM erp.suppliers WHERE id=%s FOR SHARE", (supplier_id,)).fetchone()
        product_ids = sorted({item["product_id"] for item in items})
        location_ids = sorted({item["location_id"] for item in items})
        products = {row["id"]: row for row in connection.execute(
            "SELECT * FROM erp.products WHERE id=ANY(%s) ORDER BY id FOR SHARE", (product_ids,),
        ).fetchall()}
        locations = {row["id"]: row for row in connection.execute(
            "SELECT * FROM erp.stock_locations WHERE id=ANY(%s) ORDER BY id FOR SHARE", (location_ids,),
        ).fetchall()}
        if (not supplier or not supplier["active"] or len(products) != len(product_ids)
                or len(locations) != len(location_ids) or any(not row["active"] for row in [*products.values(),*locations.values()])):
            raise PurchaseError("Fornecedor, produtos e locais de estoque devem existir e estar ativos.")
        return supplier,products,locations

    @staticmethod
    def _create_payable(connection,purchase,actor):
        connection.execute(
            "INSERT INTO erp.financial_titles(purchase_id,amount,due_on,created_by) VALUES (%s,%s,%s,%s)",
            (purchase["id"],purchase["total"],purchase["due_on"],actor),
        )

    @staticmethod
    def _event(connection,purchase_id,key,action,actor,business_on,reason=None):
        connection.execute(
            "INSERT INTO erp.purchase_events(purchase_id,operation_key,action,actor_id,business_on,reason) VALUES (%s,%s,%s,%s,%s,%s)",
            (purchase_id,key,action,actor,business_on,reason),
        )
