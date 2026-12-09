"""Ported from Server Script 'avocado.update_truck_load_target' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def update_truck_load_target():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        truck_load = str(data.get('truck_load') or '').strip()
        target = data.get('target_crate_count')
        try:
            target = int(target or 0)
        except Exception:
            target = 0
        user = frappe.session.user
        role_rows = frappe.db.sql('SELECT role FROM `tabHas Role` WHERE parent = %s', (user,))
        roles = []
        for r in role_rows:
            if r and r[0]:
                roles.append(r[0])
        is_clerk = 'Loading Clerk' in roles
        if not is_clerk:
            frappe.response['message'] = {'error': 'Only Loading Clerks can edit the target'}
        elif not truck_load:
            frappe.response['message'] = {'error': 'truck_load is required'}
        elif target < 1:
            frappe.response['message'] = {'error': 'Target crate count must be at least 1'}
        else:
            tl = frappe.db.get_value('Avocado Truck Load', truck_load, ['status', 'crate_count'], as_dict=True)
            if not tl:
                frappe.response['message'] = {'error': 'Truck load not found'}
            elif tl.status != 'Open':
                frappe.response['message'] = {'error': 'Cannot edit a ' + str(tl.status) + ' load'}
            elif target < (tl.crate_count or 0):
                frappe.response['message'] = {'error': 'Target (' + str(target) + ') cannot be lower than already-loaded crates (' + str(tl.crate_count) + ')'}
            else:
                frappe.db.set_value('Avocado Truck Load', truck_load, 'target_crate_count', target)
                frappe.db.commit()
                frappe.response['message'] = {'name': truck_load, 'target_crate_count': target}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.update_truck_load_target', str(e))
        frappe.response['message'] = {'error': str(e)}
