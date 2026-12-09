"""Bloqueio comum de posições para todos os casos de uso de estoque."""


def lock_positions(connection,items):
    positions = {}
    for item in sorted(items,key=lambda row:(row["product_id"],row["location_id"])):
        key = (item["product_id"],item["location_id"])
        connection.execute(
            "INSERT INTO erp.stock_positions(product_id,location_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",key,
        )
        positions[key] = connection.execute(
            "SELECT * FROM erp.stock_positions WHERE product_id=%s AND location_id=%s FOR UPDATE",key,
        ).fetchone()
    return positions
