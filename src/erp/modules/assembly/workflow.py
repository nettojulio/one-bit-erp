"""Operações internas da montagem na mesma transação da venda."""

from erp.core.validation import today
from erp.core.authorization import ServiceError


def locked_assembly(connection,sale_id):
    order = connection.execute("SELECT * FROM erp.assembly_orders WHERE sale_id=%s FOR UPDATE",(sale_id,)).fetchone()
    if not order:
        raise ServiceError("Ordem de montagem não encontrada.")
    return order


def reservations_for(connection,order,items,status):
    rows = connection.execute("SELECT * FROM erp.stock_reservations WHERE assembly_id=%s ORDER BY product_id,location_id FOR UPDATE",
                              (order["id"],)).fetchall()
    expected = {(item["id"],item["product_id"],item["location_id"],item["quantity"]) for item in items}
    actual = {(row["sale_item_id"],row["product_id"],row["location_id"],row["quantity"]) for row in rows}
    if actual != expected or len(rows) != len(items) or any(row["status"] != status for row in rows):
        raise ServiceError("Reservas inconsistentes com a ordem. Contate o responsável.")
    return rows


def record_event(connection,order_id,key,action,actor,business_on,notes=None):
    connection.execute("INSERT INTO erp.assembly_events(assembly_id,operation_key,action,actor_id,business_on,notes) VALUES (%s,%s,%s,%s,%s,%s)",
                       (order_id,key,action,actor,business_on,notes))


def reserve_order(connection,sale,items,actor,business_on,key):
    order = connection.execute("INSERT INTO erp.assembly_orders(sale_id,opened_on,created_by) VALUES (%s,%s,%s) RETURNING *",
                               (sale["id"],business_on,actor)).fetchone()
    for item in items:
        connection.execute("UPDATE erp.stock_positions SET reserved=reserved+%s WHERE product_id=%s AND location_id=%s",
                           (item["quantity"],item["product_id"],item["location_id"]))
        connection.execute("INSERT INTO erp.stock_reservations(assembly_id,sale_id,sale_item_id,product_id,location_id,quantity,created_by,updated_by) "
                           "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                           (order["id"],sale["id"],item["id"],item["product_id"],item["location_id"],item["quantity"],actor,actor))
    record_event(connection,order["id"],key,"OPENED",actor,business_on)


def reverse_order(connection,order,items,actor,reason,key,components_returned):
    pending = order["status"] == "OPEN"
    if not pending and (order["status"] not in {"IN_PROGRESS","COMPLETED"} or components_returned is not True):
        raise ServiceError("Confirme a desmontagem e a restituição integral dos componentes antes de cancelar uma montagem iniciada.")
    reservations_for(connection,order,items,"ACTIVE" if pending else "CONSUMED")
    for item in items:
        if pending:
            result = connection.execute("UPDATE erp.stock_positions SET reserved=reserved-%s WHERE product_id=%s AND location_id=%s AND reserved>=%s",
                                        (item["quantity"],item["product_id"],item["location_id"],item["quantity"]))
            if result.rowcount != 1:
                raise ServiceError("Saldo reservado inconsistente. Contate o responsável.")
        else:
            original = connection.execute("SELECT id FROM erp.stock_movements WHERE sale_item_id=%s AND kind='ASSEMBLY_OUT'",(item["id"],)).fetchone()
            if not original:
                raise ServiceError("Consumo da montagem não encontrado.")
            connection.execute("UPDATE erp.stock_positions SET quantity=quantity+%s WHERE product_id=%s AND location_id=%s",
                               (item["quantity"],item["product_id"],item["location_id"]))
            connection.execute("INSERT INTO erp.stock_movements(product_id,location_id,sale_item_id,kind,quantity,reversal_of,business_on,created_by) "
                               "VALUES (%s,%s,%s,'ASSEMBLY_REVERSAL',%s,%s,%s,%s)",
                               (item["product_id"],item["location_id"],item["id"],item["quantity"],original["id"],today(),actor))
    connection.execute("UPDATE erp.stock_reservations SET status=%s,updated_by=%s,updated_at=now() WHERE assembly_id=%s",
                       ("RELEASED" if pending else "RETURNED",actor,order["id"]))
    connection.execute("UPDATE erp.assembly_orders SET status='CANCELLED',cancelled_by=%s,cancelled_at=now(),cancel_reason=%s,cancel_key=%s WHERE id=%s",
                       (actor,reason,key,order["id"]))
    record_event(connection,order["id"],key,"CANCELLED",actor,today(),reason)
