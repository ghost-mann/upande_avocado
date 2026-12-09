"""Ported from Server Script 'avocado.release_grn_crates' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def release_grn_crates():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        grn = str(data.get('grn') or '').strip()
        user = frappe.session.user
        role_rows = frappe.db.sql('SELECT role FROM `tabHas Role` WHERE parent = %s', (user,))
        roles = []
        for r in role_rows:
            if r and r[0]:
                roles.append(r[0])
        is_receiver = 'Packhouse Receiver' in roles
        if not is_receiver:
            frappe.response['message'] = {'error': 'Only Packhouse Receivers can release crates'}
        elif not grn:
            frappe.response['message'] = {'error': 'grn is required'}
        else:
            grn_doc = frappe.db.get_value('Goods Receipt Note', grn,
                ['name', 'harvest_delivery_note', 'consolidated_delivery_note'], as_dict=True)
            if not grn_doc:
                frappe.response['message'] = {'error': 'GRN ' + grn + ' not found'}
            else:
                hdns = []
                if grn_doc.harvest_delivery_note:
                    hdns.append(grn_doc.harvest_delivery_note)
                if grn_doc.consolidated_delivery_note:
                    cdn_rows = frappe.db.sql('''
                        SELECT harvest_delivery_note FROM `tabAvocado Consolidated DN Item`
                        WHERE parent = %s AND IFNULL(harvest_delivery_note, '') != ''
                    ''', (grn_doc.consolidated_delivery_note,), as_dict=True)
                    for r in cdn_rows:
                        if r.harvest_delivery_note and r.harvest_delivery_note not in hdns:
                            hdns.append(r.harvest_delivery_note)
                if not hdns:
                    frappe.response['message'] = {'error': 'No Harvest Delivery Notes found for GRN ' + grn}
                else:
                    now = frappe.utils.now_datetime()
                    total = 0
                    for hdn in hdns:
                        rows = frappe.db.sql('''
                            SELECT name FROM `tabCrate Allocation`
                            WHERE batch_id_ref = %s AND status = 'Received'
                        ''', (hdn,), as_dict=True)
                        for r in rows:
                            frappe.db.set_value('Crate Allocation', r.name, {
                                'status': 'Returned',
                                'released_by': user,
                                'released_at': now
                            })
                            total = total + 1
                    frappe.db.commit()
                    frappe.response['message'] = {
                        'grn': grn,
                        'released_count': total,
                        'dn_count': len(hdns)
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.release_grn_crates', str(e))
        frappe.response['message'] = {'error': str(e)}
