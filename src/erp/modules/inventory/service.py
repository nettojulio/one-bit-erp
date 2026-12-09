"""Contagem física, ajuste e histórico na mesma transação autorizada."""

from erp.core.pagination import paginate

from datetime import date
from erp.modules.inventory.movements import KINDS, ORIGINS, MOVEMENT_QUERY

import hashlib
import json

from erp.core.authorization import AuthorizedService, ServiceError
from erp.core.validation import positive_id, operation_key, today
from erp.modules.inventory.locking import lock_positions
from erp.modules.inventory.rules import count_input


class InventoryService(AuthorizedService):
    def position(self, identity, product_id, location_id):
        with self._authorized(identity) as (connection, _):
            product_id, location_id = positive_id(product_id), positive_id(location_id)
            product, location = self._resources(connection, product_id, location_id)
            row = connection.execute(
                "SELECT * FROM erp.stock_positions WHERE product_id=%s AND location_id=%s",
                (product_id, location_id),
            ).fetchone()
            # Uma posição ainda inexistente tem saldo e revisão zero; leitura não cria posição.
            return dict(product_id=product_id, location_id=location_id, name=product["name"],
                        sku=product["sku"], location_name=location["name"],
                        quantity=row["quantity"] if row else 0, reserved=row["reserved"] if row else 0,
                        revision=row["revision"] if row else 0)

    def count(self, identity, product_id, location_id, counted_quantity, reason,
              expected_revision, request_key, *, corrects_id=None):
        with self._authorized(identity) as (connection, actor):
            product_id, location_id = positive_id(product_id), positive_id(location_id)
            reason = count_input(counted_quantity, reason, expected_revision)
            key = operation_key(request_key)
            if corrects_id is not None:
                corrects_id = positive_id(corrects_id)
            fingerprint = hashlib.sha256(json.dumps(
                [product_id, location_id, counted_quantity, reason, expected_revision, corrects_id],
            ).encode()).hexdigest()
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,601))", (str(key),))
            existing = connection.execute("SELECT * FROM erp.inventory_counts WHERE request_key=%s", (key,)).fetchone()
            if existing:
                if existing["payload_hash"] != fingerprint or existing["created_by"] != actor:
                    raise ServiceError("Esta contagem já foi registrada com outros dados. Inicie nova conferência.")
                return existing
            product, location = self._resources(connection, product_id, location_id)
            position = lock_positions(connection, [dict(product_id=product_id, location_id=location_id)])[(product_id, location_id)]
            if position["revision"] != expected_revision:
                raise ServiceError("O saldo ou as reservas mudaram desde a leitura. Atualize e confira a quantidade novamente.")
            if counted_quantity < position["reserved"]:
                raise ServiceError("A contagem não pode ser inferior ao reservado. Resolva as reservas antes do ajuste.")
            if corrects_id is not None:
                previous = connection.execute(
                    "SELECT id FROM erp.inventory_counts WHERE id=%s AND product_id=%s AND location_id=%s",
                    (corrects_id, product_id, location_id),
                ).fetchone()
                if previous is None:
                    raise ServiceError("A contagem corrigida deve pertencer ao mesmo produto e local.")
            # Mesmo sem diferença, a conferência avança a revisão e invalida leituras concorrentes.
            connection.execute("UPDATE erp.stock_positions SET quantity=%s WHERE product_id=%s AND location_id=%s",
                               (counted_quantity, product_id, location_id))
            row = connection.execute(
                "INSERT INTO erp.inventory_counts(request_key,payload_hash,product_id,location_id,product_name,product_sku,location_name,"
                "quantity_before,reserved_before,counted_quantity,revision_before,reason,corrects_id,business_on,created_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                (key, fingerprint, product_id, location_id, product["name"], product["sku"], location["name"],
                 position["quantity"], position["reserved"], counted_quantity, expected_revision, reason, corrects_id, today(), actor),
            ).fetchone()
            if row["delta"]:
                self._movement(connection, row, actor)
            return row

    def movement_locations(self, identity):
        with self._authorized(identity) as (connection, _):
            return connection.execute("SELECT DISTINCT l.id,l.name FROM erp.stock_movements m "
                                      "JOIN erp.stock_locations l ON l.id=m.location_id ORDER BY l.name,l.id").fetchall()

    def movements(self, identity, search="", location_id=None, origin=None, start=None, end=None,
                  kind=None, *, page=1, page_size=25):
        if origin not in {None,*ORIGINS} or kind not in {None,*KINDS}:
            raise ServiceError("Origem ou operação de estoque inválida.")
        if (start is None) != (end is None) or (start is not None and
                (type(start) is not date or type(end) is not date or start > end)):
            raise ServiceError("Informe um período válido, com início e fim.")
        location_id = positive_id(location_id) if location_id is not None else None
        search = "%"+search.strip()+"%"
        with self._authorized(identity) as (connection, _):
            return paginate(connection,
                "SELECT * FROM ("+MOVEMENT_QUERY+") v WHERE (product_name ILIKE %s OR product_sku ILIKE %s OR current_product_name ILIKE %s OR current_product_sku ILIKE %s) "
                "AND (%s::bigint IS NULL OR location_id=%s) AND (%s::text IS NULL OR origin=%s) "
                "AND (%s::text IS NULL OR kind=%s) AND (%s::date IS NULL OR business_on BETWEEN %s AND %s)",
                (search,search,search,search,location_id,location_id,origin,origin,kind,kind,start,start,end),
                order=(("business_on","DESC"),("created_at","DESC"),("id","DESC")),page=page,page_size=page_size,
                metrics={"inflows":"coalesce(sum(quantity) FILTER (WHERE quantity>0),0)",
                         "outflows":"coalesce(-sum(quantity) FILTER (WHERE quantity<0),0)",
                         "net":"coalesce(sum(quantity),0)"})

    def history_page(self, identity, product_id=None, location_id=None, *, page=1, page_size=25):
        product_id = positive_id(product_id) if product_id is not None else None
        location_id = positive_id(location_id) if location_id is not None else None
        with self._authorized(identity) as (connection, _):
            return paginate(connection,
                "SELECT * FROM erp.inventory_counts WHERE (%s::bigint IS NULL OR product_id=%s) "
                "AND (%s::bigint IS NULL OR location_id=%s)",
                (product_id,product_id,location_id,location_id),order=(("id","DESC"),),page=page,page_size=page_size)

    def stock_locations(self, identity, search=""):
        with self._authorized(identity) as (connection, _):
            return connection.execute(
                "SELECT DISTINCT l.name FROM erp.stock_positions s JOIN erp.products p ON p.id=s.product_id "
                "JOIN erp.stock_locations l ON l.id=s.location_id WHERE p.name ILIKE %s OR p.sku ILIKE %s ORDER BY l.name",
                ("%"+search.strip()+"%","%"+search.strip()+"%"),).fetchall()

    def stock_page(self, identity, search="", location=None, *, page=1, page_size=25, low_only=False):
        with self._authorized(identity) as (connection, _):
            return paginate(connection,
                "SELECT s.*,p.name,p.sku,l.name AS location_name,s.quantity-s.reserved AS available "
                "FROM erp.stock_positions s JOIN erp.products p ON p.id=s.product_id "
                "JOIN erp.stock_locations l ON l.id=s.location_id "
                "WHERE (p.name ILIKE %s OR p.sku ILIKE %s) AND (%s::text IS NULL OR l.name=%s) "
                "AND (NOT %s OR (p.active AND l.active AND s.quantity-s.reserved<p.minimum_stock))",
                ("%"+search.strip()+"%","%"+search.strip()+"%",location,location,low_only),
                order=(("product_id","ASC"),("location_id","ASC")),page=page,page_size=page_size,
                metrics={key:"coalesce(sum("+key+"),0)" for key in ("quantity","reserved","available")})

    def history(self, identity, product_id=None, location_id=None):
        with self._authorized(identity) as (connection, _):
            product_id = positive_id(product_id) if product_id is not None else None
            location_id = positive_id(location_id) if location_id is not None else None
            return connection.execute(
                "SELECT * FROM erp.inventory_counts WHERE (%s::bigint IS NULL OR product_id=%s) "
                "AND (%s::bigint IS NULL OR location_id=%s) ORDER BY id DESC LIMIT 500",
                (product_id, product_id, location_id, location_id),
            ).fetchall()

    @staticmethod
    def _resources(connection, product_id, location_id):
        product = connection.execute("SELECT * FROM erp.products WHERE id=%s FOR SHARE", (product_id,)).fetchone()
        location = connection.execute("SELECT * FROM erp.stock_locations WHERE id=%s FOR SHARE", (location_id,)).fetchone()
        if not product or not location or not product["active"] or not location["active"]:
            raise ServiceError("Selecione produto e local de estoque ativos.")
        return product, location

    @staticmethod
    def _movement(connection, row, actor):
        connection.execute(
            "INSERT INTO erp.stock_movements(product_id,location_id,inventory_count_id,kind,quantity,business_on,created_by) "
            "VALUES (%s,%s,%s,'INVENTORY_ADJUSTMENT',%s,%s,%s)",
            (row["product_id"], row["location_id"], row["id"], row["delta"], row["business_on"], actor),
        )

    def stock(self, identity, search=""):
        with self._authorized(identity) as (connection, _):
            return connection.execute(
                "SELECT s.*,p.name,p.sku,l.name AS location_name,s.quantity-s.reserved AS available "
                "FROM erp.stock_positions s JOIN erp.products p ON p.id=s.product_id "
                "JOIN erp.stock_locations l ON l.id=s.location_id "
                "WHERE p.name ILIKE %s OR p.sku ILIKE %s ORDER BY p.id,l.id LIMIT 500",
                ("%"+search.strip()+"%","%"+search.strip()+"%"),
            ).fetchall()
