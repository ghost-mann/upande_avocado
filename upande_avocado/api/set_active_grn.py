"""Ported from Server Script 'avocado.set_active_grn' (v15 kaitet-group, modified 2026-05-17)."""

import frappe


@frappe.whitelist()
def set_active_grn():
    try:
        data = frappe.request.get_json() or {}
        grn = str(data.get('grn') or '').strip()
        if grn and not frappe.db.exists('Goods Receipt Note', grn):
            frappe.response.http_status_code = 404
            frappe.response['message'] = {'error': 'GRN ' + grn + ' not found'}
        else:
            now = frappe.utils.now_datetime()
            frappe.db.set_value(
                'Avocado Packhouse Session',
                'Avocado Packhouse Session',
                {
                    'active_grn': grn or '',
                    'set_at': now,
                    'set_by': frappe.session.user
                }
            )
            frappe.db.commit()
            frappe.response['message'] = {'ok': True, 'active_grn': grn or None, 'set_at': str(now), 'set_by': frappe.session.user}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('set_active_grn', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
