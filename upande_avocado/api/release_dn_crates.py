"""Ported from Server Script 'avocado.release_dn_crates' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def release_dn_crates():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        delivery_note = str(data.get('delivery_note') or '').strip()
        user = frappe.session.user
        role_rows = frappe.db.sql('SELECT role FROM `tabHas Role` WHERE parent = %s', (user,))
        roles = []
        for r in role_rows:
            if r and r[0]:
                roles.append(r[0])
        is_receiver = 'Packhouse Receiver' in roles
        if not is_receiver:
            frappe.response['message'] = {'error': 'Only Packhouse Receivers can release crates'}
        elif not delivery_note:
            frappe.response['message'] = {'error': 'delivery_note is required'}
        else:
            fc = frappe.db.get_value('Field Collection', delivery_note, ['name', 'harvest_delivery_note', 'status'], as_dict=True)
            if not fc:
                frappe.response['message'] = {'error': 'Delivery Note ' + delivery_note + ' not found'}
            elif not fc.harvest_delivery_note:
                frappe.response['message'] = {'error': 'Delivery Note ' + delivery_note + ' has no linked Harvest Delivery Note'}
            else:
                rows = frappe.db.sql('''
                    SELECT name FROM `tabCrate Allocation`
                    WHERE batch_id_ref = %s AND status = 'Received'
                ''', (fc.harvest_delivery_note,), as_dict=True)
                now = frappe.utils.now_datetime()
                count = 0
                for r in rows:
                    frappe.db.set_value('Crate Allocation', r.name, {
                        'status': 'Returned',
                        'released_by': user,
                        'released_at': now
                    })
                    count = count + 1
                frappe.db.commit()
                frappe.response['message'] = {
                    'delivery_note': delivery_note,
                    'released_count': count
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.release_dn_crates', str(e))
        frappe.response['message'] = {'error': str(e)}
