"""Ported from Server Script 'avocado.update_crate_block' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def update_crate_block():
    try:
        data = frappe.request.get_json() or {}
        crate_id = str(data.get('crate_id') or '').strip()
        new_block = str(data.get('new_block') or '').strip()
        if not crate_id or not new_block:
            frappe.response.http_status_code = 400
            frappe.response['message'] = {'error': 'crate_id and new_block are required'}
        else:
            role_rows = frappe.db.sql('SELECT role FROM `tabHas Role` WHERE parent = %s', (frappe.session.user,))
            roles = []
            for r in role_rows:
                if r and r[0]:
                    roles.append(r[0])
            allowed = ('Farm Manager Lokitela' in roles) or ('System Manager' in roles) or (frappe.session.user == 'Administrator')
            if not allowed:
                frappe.response.http_status_code = 403
                frappe.response['message'] = {'error': 'Permission denied — requires Farm Manager Lokitela role'}
            else:
                doc_name = frappe.db.get_value('Crate Allocation', {'crate_id': crate_id}, 'name')
                if not doc_name:
                    frappe.response.http_status_code = 404
                    frappe.response['message'] = {'error': 'Crate ' + crate_id + ' not found'}
                else:
                    old_block = frappe.db.get_value('Crate Allocation', doc_name, 'block_ref')
                    frappe.db.set_value('Crate Allocation', doc_name, 'block_ref', new_block)
                    frappe.db.commit()
                    frappe.response['message'] = {
                        'ok': True,
                        'crate_id': crate_id,
                        'old_block': old_block or '',
                        'new_block': new_block,
                        'changed_by': frappe.session.user
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('update_crate_block', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
