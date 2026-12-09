"""Ordens de montagem: consumo de reservas, conclusão e histórico."""

from erp.core.pagination import paginate

from datetime import date

from erp.core.validation import operation_key,positive_id,today
from erp.modules.inventory.locking import lock_positions
from erp.core.authorization import AuthorizedService,ServiceError
from erp.modules.assembly.workflow import locked_assembly,reservations_for,record_event
from erp.modules.sales.service import SaleService


class AssemblyService(AuthorizedService):
    def start(self,identity,order_id,started_on,request_key):
        with self._authorized(identity) as (connection,actor):
            key = operation_key(request_key)
            sale,items,order = self._locked_order(connection,order_id)
            if type(started_on) is not date or not order["opened_on"] <= started_on <= today():
                raise ServiceError("Data de início deve estar entre a abertura e hoje.")
            if order["status"] in {"IN_PROGRESS","COMPLETED"}:
                if order["started_on"] != started_on:
                    raise ServiceError("Montagem já iniciada com outra data. Histórico preservado.")
                return order
            if order["status"] != "OPEN" or sale["status"] != "CONFIRMED":
                raise ServiceError("Somente montagem aberta de venda confirmada pode ser iniciada.")
            reservations_for(connection,order,items,"ACTIVE")
            positions = lock_positions(connection,items)
            for item in items:
                position = positions[(item["product_id"],item["location_id"])]
                if position["reserved"] < item["quantity"] or position["quantity"] < item["quantity"]:
                    raise ServiceError("Saldo reservado inconsistente. Nenhum consumo aplicado.")
            for item in items:
                connection.execute("UPDATE erp.stock_positions SET quantity=quantity-%s,reserved=reserved-%s WHERE product_id=%s AND location_id=%s",
                                   (item["quantity"],item["quantity"],item["product_id"],item["location_id"]))
                connection.execute("INSERT INTO erp.stock_movements(product_id,location_id,sale_item_id,kind,quantity,business_on,created_by) "
                                   "VALUES (%s,%s,%s,'ASSEMBLY_OUT',%s,%s,%s)",
                                   (item["product_id"],item["location_id"],item["id"],-item["quantity"],started_on,actor))
            connection.execute("UPDATE erp.stock_reservations SET status='CONSUMED',updated_by=%s,updated_at=now() WHERE assembly_id=%s",(actor,order["id"]))
            self._event(connection,order["id"],key,"STARTED",actor,started_on)
            return connection.execute("UPDATE erp.assembly_orders SET status='IN_PROGRESS',started_on=%s,started_by=%s,started_at=now(),start_key=%s WHERE id=%s RETURNING *",
                                      (started_on,actor,key,order["id"])).fetchone()

    def complete(self,identity,order_id,completed_on,notes,request_key):
        with self._authorized(identity) as (connection,actor):
            key = operation_key(request_key)
            sale,items,order = self._locked_order(connection,order_id)
            if not isinstance(notes,str) or not 3 <= len(notes.strip()) <= 1000:
                raise ServiceError("Registre os testes e a conferência final entre 3 e 1000 caracteres.")
            notes = notes.strip()
            if (type(completed_on) is not date or order["started_on"] is None
                    or not order["started_on"] <= completed_on <= today()):
                raise ServiceError("Data de conclusão deve estar entre o início e hoje.")
            if order["status"] == "COMPLETED":
                if order["completed_on"] != completed_on or order["completion_notes"] != notes:
                    raise ServiceError("Conclusão já registrada com outros dados. Histórico preservado.")
                return order
            if order["status"] != "IN_PROGRESS" or sale["status"] != "CONFIRMED":
                raise ServiceError("Inicie a montagem antes de concluir; venda deve estar confirmada.")
            reservations_for(connection,order,items,"CONSUMED")
            self._event(connection,order["id"],key,"COMPLETED",actor,completed_on,notes)
            return connection.execute("UPDATE erp.assembly_orders SET status='COMPLETED',completed_on=%s,completed_by=%s,completed_at=now(),completion_notes=%s,complete_key=%s "
                                      "WHERE id=%s RETURNING *",(completed_on,actor,notes,key,order["id"])).fetchone()

    def page(self, identity, search="", status=None, *, page=1, page_size=25):
        if status not in {None,"OPEN","IN_PROGRESS","COMPLETED","CANCELLED"}:
            raise ServiceError("Etapa inválida.")
        search = search.strip()
        with self._authorized(identity) as (connection, _):
            return paginate(connection,
                "SELECT a.*,s.customer_name,s.status AS sale_status,s.service_fee FROM erp.assembly_orders a "
                "JOIN erp.sales s ON s.id=a.sale_id WHERE (%s='' OR s.customer_name ILIKE %s OR a.id::text=%s OR a.sale_id::text=%s) "
                "AND (%s::text IS NULL OR a.status=%s)",
                (search,"%"+search+"%",search,search,status,status),order=(("id","DESC"),),page=page,page_size=page_size,
                metrics={state:"count(*) FILTER (WHERE status='"+state+"')" for state in ("OPEN","IN_PROGRESS","COMPLETED")})

    def list(self,identity):
        with self._authorized(identity) as (connection,_):
            return connection.execute("SELECT a.*,s.customer_name,s.status AS sale_status,s.service_fee FROM erp.assembly_orders a "
                                      "JOIN erp.sales s ON s.id=a.sale_id ORDER BY a.id DESC LIMIT 500").fetchall()

    def detail(self,identity,order_id):
        with self._authorized(identity) as (connection,_):
            order = connection.execute("SELECT a.*,s.customer_name,s.status AS sale_status,s.service_fee FROM erp.assembly_orders a "
                                       "JOIN erp.sales s ON s.id=a.sale_id WHERE a.id=%s",(positive_id(order_id),)).fetchone()
            if not order:
                raise ServiceError("Ordem de montagem não encontrada.")
            return dict(order=order,items=connection.execute(
                "SELECT r.*,i.product_name,i.product_sku,i.location_name FROM erp.stock_reservations r "
                "JOIN erp.sale_items i ON i.id=r.sale_item_id WHERE r.assembly_id=%s ORDER BY r.product_id,r.location_id",(order_id,)).fetchall(),
                events=connection.execute("SELECT * FROM erp.assembly_events WHERE assembly_id=%s ORDER BY id",(order_id,)).fetchall())

    @staticmethod
    def _locked_order(connection,order_id):
        # Sempre venda → ordem → reservas → posições; a venda serializa início e cancelamento.
        row = connection.execute("SELECT sale_id FROM erp.assembly_orders WHERE id=%s",(positive_id(order_id),)).fetchone()
        if not row:
            raise ServiceError("Ordem de montagem não encontrada.")
        sale,items = SaleService._locked_sale(connection,row["sale_id"])
        order = locked_assembly(connection,sale["id"])
        if sale["kind"] != "ASSEMBLY":
            raise ServiceError("Venda não corresponde a uma montagem.")
        return sale,items,order

    _event = staticmethod(record_event)
