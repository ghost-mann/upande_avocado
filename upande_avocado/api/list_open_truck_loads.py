"""Ported from Server Script 'avocado.list_open_truck_loads' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def list_open_truck_loads():
    try:
        rows = frappe.db.sql('''
            SELECT tl.name, tl.truck, tl.target_crate_count, tl.crate_count, tl.started_by, tl.started_at,
                   v.license_plate
            FROM `tabAvocado Truck Load` tl
            LEFT JOIN `tabVehicle` v ON v.name = tl.truck
            WHERE tl.status = 'Open'
            ORDER BY tl.started_at DESC
        ''', as_dict=True)
        out = []
        for r in rows:
            started_by_name = ''
            if r.started_by:
                started_by_name = frappe.db.get_value('User', r.started_by, 'full_name') or r.started_by
            out.append({
                'name': r.name,
                'truck': r.truck,
                'license_plate': r.license_plate or r.truck,
                'target_crate_count': r.target_crate_count or 0,
                'crate_count': r.crate_count or 0,
                'started_by': r.started_by,
                'started_by_name': started_by_name,
                'started_at': str(r.started_at) if r.started_at else None,
                'is_full': (r.crate_count or 0) >= (r.target_crate_count or 0)
            })
        frappe.response['message'] = out
    except Exception as e:
        frappe.log_error('avocado.list_open_truck_loads', str(e))
        frappe.response['message'] = {'error': str(e)}
