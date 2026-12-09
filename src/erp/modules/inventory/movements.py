"""Rótulos do extrato físico, compartilhados entre consulta e interface."""
KINDS = {
    'PURCHASE_IN':'Recebimento de compra', 'PURCHASE_REVERSAL':'Cancelamento de compra',
    'SALE_OUT':'Saída por venda', 'SALE_REVERSAL':'Cancelamento de venda',
    'ASSEMBLY_OUT':'Consumo na montagem', 'ASSEMBLY_REVERSAL':'Restituição da montagem',
    'INVENTORY_ADJUSTMENT':'Ajuste de inventário',
}
ORIGINS = {'PURCHASE':'Compra','SALE':'Venda','ASSEMBLY':'Montagem','INVENTORY':'Inventário'}

MOVEMENT_QUERY = """
SELECT m.*, p.name AS current_product_name,p.sku AS current_product_sku, coalesce(pi.product_name,si.product_name,ic.product_name,p.name) AS product_name,
       coalesce(pi.product_sku,si.product_sku,ic.product_sku,p.sku) AS product_sku,
       coalesce(pi.location_name,si.location_name,ic.location_name,l.name) AS location_name,
       pi.purchase_id,si.sale_id,a.id AS assembly_id,u.name AS author_name,ic.reason,
       ic.quantity_before,ic.counted_quantity,ic.reserved_before,ic.corrects_id,
       CASE WHEN m.inventory_count_id IS NOT NULL THEN 'INVENTORY'
            WHEN m.kind IN ('ASSEMBLY_OUT','ASSEMBLY_REVERSAL') THEN 'ASSEMBLY'
            WHEN m.purchase_item_id IS NOT NULL THEN 'PURCHASE' ELSE 'SALE' END AS origin
FROM erp.stock_movements m
JOIN erp.products p ON p.id=m.product_id JOIN erp.stock_locations l ON l.id=m.location_id
JOIN erp.users u ON u.id=m.created_by
LEFT JOIN erp.purchase_items pi ON pi.id=m.purchase_item_id
LEFT JOIN erp.sale_items si ON si.id=m.sale_item_id
LEFT JOIN erp.assembly_orders a ON a.sale_id=si.sale_id
LEFT JOIN erp.inventory_counts ic ON ic.id=m.inventory_count_id
"""
