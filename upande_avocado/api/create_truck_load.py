"""Ported from Server Script 'avocado.create_truck_load' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def create_truck_load():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        truck = str(data.get('truck') or '').strip()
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
            frappe.response['message'] = {'error': 'Only Loading Clerks can create a truck load'}
        elif not truck:
            frappe.response['message'] = {'error': 'Truck is required'}
        elif target < 1:
            frappe.response['message'] = {'error': 'Target crate count must be at least 1'}
        else:
            existing = frappe.db.get_value('Avocado Truck Load', {'truck': truck, 'status': 'Open'}, 'name')
            if existing:
                frappe.response['message'] = {'error': 'Truck ' + str(truck) + ' already has an open load: ' + str(existing)}
            else:
                now = frappe.utils.now_datetime()
                tl = frappe.new_doc('Avocado Truck Load')
                tl.truck = truck
                tl.target_crate_count = target
                tl.crate_count = 0
                tl.status = 'Open'
                tl.started_by = user
                tl.started_at = now
                tl.insert(ignore_permissions=True)
                frappe.db.commit()
                plate = frappe.db.get_value('Vehicle', truck, 'license_plate') or truck
                full_name = frappe.db.get_value('User', user, 'full_name') or user
                frappe.response['message'] = {
                    'name': tl.name,
                    'truck': truck,
                    'license_plate': plate,
                    'target_crate_count': target,
                    'crate_count': 0,
                    'status': 'Open',
                    'started_by': user,
                    'started_by_name': full_name,
                    'started_at': str(now),
                    'is_full': False
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.create_truck_load', str(e))
        frappe.response['message'] = {'error': str(e)}
