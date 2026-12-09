"""Ported from Server Script 'avocado.bulk_update_methods' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def bulk_update_methods():
    scripts = frappe.get_all('Server Script', filters={'api_method': ['like', 'avocado.%']}, fields=['name', 'api_method'])
    updated = []
    for s in scripts:
        new_method = s.api_method.replace('avocado.', 'upande_avocado.')
        frappe.db.set_value('Server Script', s.name, 'api_method', new_method)
        updated.append({'name': s.name, 'old': s.api_method, 'new': new_method})
    frappe.db.commit()
    frappe.response['message'] = {'count': len(updated), 'updated': updated}
