"""Ported from Server Script 'avocado.remove_crate_from_truck_load' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def remove_crate_from_truck_load():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_id = str(data.get('crate_id') or '').strip()
        truck_load = str(data.get('truck_load') or '').strip()
        if not crate_id or not truck_load:
            frappe.response['message'] = {'error': 'crate_id and truck_load are required'}
        else:
            tl = frappe.db.get_value('Avocado Truck Load', truck_load, ['status', 'crate_count'], as_dict=True)
            if not tl:
                frappe.response['message'] = {'error': 'Truck load not found'}
            elif tl.status != 'Open':
                frappe.response['message'] = {'error': 'This truck load is ' + str(tl.status)}
            else:
                rows = frappe.db.sql('''
                    SELECT name FROM `tabCrate Allocation`
                    WHERE crate_id = %s AND truck_load = %s
                    ORDER BY creation DESC LIMIT 1
                ''', (crate_id, truck_load), as_dict=True)
                if not rows:
                    frappe.response['message'] = {'error': crate_id + ' is not on this truck load'}
                else:
                    frappe.db.set_value('Crate Allocation', rows[0].name, {
                        'truck_load': None,
                        'truck': None
                    })
                    cur = tl.crate_count or 0
                    new_count = cur - 1 if cur > 0 else 0
                    frappe.db.set_value('Avocado Truck Load', truck_load, 'crate_count', new_count)
                    frappe.db.commit()
                    frappe.response['message'] = {'crate_id': crate_id, 'crate_count': new_count}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.remove_crate_from_truck_load', str(e))
        frappe.response['message'] = {'error': str(e)}
