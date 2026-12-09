"""Ported from Server Script 'avocado.fetch_pallets_for_allocation' (v15 kaitet-group, modified 2026-06-03)."""

import frappe


@frappe.whitelist()
def fetch_pallets_for_allocation():
    try:
        rows = frappe.db.sql(
            "SELECT p.name AS pallet, p.cold_room, p.size, p.box_count, p.carton_type, p.net_weight_kg, p.grn_number, p.placed_at "
            "FROM `tabPallet Record` p "
            "WHERE p.status = 'In Storage' "
            "AND NOT EXISTS ( "
            "  SELECT 1 FROM `tabPallet Allocation Item` pai "
            "  JOIN `tabPallet Allocation` pa ON pa.name = pai.parent "
            "  WHERE pai.pallet = p.name "
            "    AND IFNULL(pa.status,'') != 'Cancelled' "
            "    AND ( IFNULL(pai.selected,0) = 1 OR IFNULL(pa.status,'') IN ('Confirmed','Dispatched') ) "
            ") "
            "ORDER BY p.cold_room, p.placed_at",
            as_dict=True
        )
        out = []
        for r in rows:
            warehouse_label = ''
            if r.cold_room:
                warehouse_label = frappe.db.get_value('Warehouse', r.cold_room, 'warehouse_name') or r.cold_room
            box_count = int(r.box_count or 0)
            if box_count == 0 and r.net_weight_kg:
                ct = str(r.carton_type or '').lower()
                kg = float(r.net_weight_kg or 0)
                if '10' in ct and kg > 0:
                    box_count = int(round(kg / 10.0))
                elif kg > 0:
                    box_count = int(round(kg / 4.0))
            out.append({
                'pallet': r.pallet,
                'warehouse': warehouse_label,
                'count_size': r.size or '',
                'box_count': box_count,
                'net_weight_kg': float(r.net_weight_kg or 0),
                'packing_code': r.grn_number or ''
            })
        frappe.response['message'] = {'pallets': out, 'count': len(out)}
    except Exception as e:
        frappe.log_error('fetch_pallets_for_allocation', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
