"""Ported from Server Script 'avocado.list_export_stock' (v15 kaitet-group, modified 2026-05-15)."""

import frappe


@frappe.whitelist()
def list_export_stock():
    try:
        rows = frappe.db.sql(
            "SELECT p.name AS pallet, p.size, p.net_weight_kg, p.grn_number, p.cold_room, p.placed_at, p.carton_type, p.box_count, "
            "(SELECT pa.consignee FROM `tabPallet Allocation Item` pai "
            "JOIN `tabPallet Allocation` pa ON pa.name = pai.parent "
            "WHERE pai.pallet = p.name AND IFNULL(pa.status,'') != 'Cancelled' "
            "ORDER BY pa.allocated_at DESC LIMIT 1) AS consignee, "
            "(SELECT pa.status FROM `tabPallet Allocation Item` pai "
            "JOIN `tabPallet Allocation` pa ON pa.name = pai.parent "
            "WHERE pai.pallet = p.name AND IFNULL(pa.status,'') != 'Cancelled' "
            "ORDER BY pa.allocated_at DESC LIMIT 1) AS allocation_status "
            "FROM `tabPallet Record` p "
            "WHERE p.status = 'In Storage' "
            "ORDER BY p.cold_room, p.placed_at",
            as_dict=True
        )
        now = frappe.utils.now_datetime()
        rooms_idx = {}
        rooms = []
        grand_pallets = 0
        grand_kg = 0.0
        grand_allocated = 0
        for r in rows:
            room_key = r.cold_room or ''
            if room_key not in rooms_idx:
                room_label = ''
                if r.cold_room:
                    room_label = frappe.db.get_value('Warehouse', r.cold_room, 'warehouse_name') or r.cold_room
                rooms_idx[room_key] = len(rooms)
                rooms.append({
                    'cold_room': r.cold_room or '',
                    'cold_room_name': room_label,
                    'pallets': [],
                    'pallet_count': 0,
                    'total_kg': 0.0,
                    'allocated_count': 0
                })
            idx = rooms_idx[room_key]
            room = rooms[idx]
            weight = float(r.net_weight_kg or 0)
            age_hours = 0
            if r.placed_at:
                try:
                    delta = now - frappe.utils.get_datetime(r.placed_at)
                    age_hours = round(delta.total_seconds() / 3600.0, 1)
                except Exception:
                    age_hours = 0
            consignee_name = ''
            if r.consignee:
                consignee_name = frappe.db.get_value('Customer', r.consignee, 'customer_name') or r.consignee
            room['pallets'].append({
                'pallet': r.pallet,
                'size': r.size or '',
                'weight_kg': round(weight, 2),
                'grn': r.grn_number or '',
                'carton_type': r.carton_type or '',
                'box_count': int(r.box_count or 0),
                'placed_at': str(r.placed_at) if r.placed_at else '',
                'age_hours': age_hours,
                'consignee': r.consignee or '',
                'consignee_name': consignee_name,
                'allocation_status': r.allocation_status or ''
            })
            room['pallet_count'] = room['pallet_count'] + 1
            room['total_kg'] = round(room['total_kg'] + weight, 2)
            if r.consignee:
                room['allocated_count'] = room['allocated_count'] + 1
                grand_allocated = grand_allocated + 1
            grand_pallets = grand_pallets + 1
            grand_kg = grand_kg + weight
        frappe.response['message'] = {
            'rooms': rooms,
            'totals': {
                'pallets': grand_pallets,
                'total_kg': round(grand_kg, 2),
                'allocated': grand_allocated,
                'unallocated': grand_pallets - grand_allocated
            }
        }
    except Exception as e:
        frappe.log_error('list_export_stock', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
