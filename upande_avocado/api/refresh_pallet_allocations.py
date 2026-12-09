"""Ported from Server Script 'avocado.refresh_pallet_allocations' (v15 kaitet-group, modified 2026-06-03)."""

import frappe


@frappe.whitelist()
def refresh_pallet_allocations():
    try:
        stock = frappe.db.sql(
            "SELECT name AS pallet, cold_room, size, box_count, net_weight_kg, grn_number "
            "FROM `tabPallet Record` WHERE status = 'In Storage' "
            "ORDER BY cold_room, placed_at",
            as_dict=True
        )
        doc = frappe.get_doc('Pallet Allocation', 'Pallet Allocation')
        existing = {}
        for row in (doc.pallets or []):
            if row.pallet:
                existing[row.pallet] = row
        stock_names = set()
        for s in stock:
            stock_names.add(s.pallet)
            room_label = ''
            if s.cold_room:
                room_label = frappe.db.get_value('Warehouse', s.cold_room, 'warehouse_name') or s.cold_room
            if s.pallet in existing:
                row = existing[s.pallet]
                row.warehouse = room_label
                row.count_size = s.size or ''
                row.cartons = int(s.box_count or 0)
                row.net_weight_kg = float(s.net_weight_kg or 0)
                row.packing_code = s.grn_number or ''
            else:
                new_row = doc.append('pallets', {})
                new_row.pallet = s.pallet
                new_row.warehouse = room_label
                new_row.count_size = s.size or ''
                new_row.cartons = int(s.box_count or 0)
                new_row.net_weight_kg = float(s.net_weight_kg or 0)
                new_row.packing_code = s.grn_number or ''
                new_row.selected = 0
        kept = []
        removed = 0
        for row in (doc.pallets or []):
            if row.pallet in stock_names:
                kept.append(row)
            elif row.custom_consignee:
                kept.append(row)
            else:
                removed = removed + 1
        doc.pallets = kept
        doc.last_synced_at = frappe.utils.now_datetime()
        doc.last_synced_by = frappe.session.user
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        frappe.response['message'] = {
            'ok': True,
            'in_stock': len(stock),
            'in_table': len(doc.pallets),
            'removed': removed
        }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('refresh_pallet_allocations', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
