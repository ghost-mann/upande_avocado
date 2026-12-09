"""Ported from Server Script 'avocado.get_session_info' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_session_info():
    try:
        user = frappe.session.user
        full_name = frappe.db.get_value('User', user, 'full_name') or user
        role_rows = frappe.db.sql('SELECT role FROM `tabHas Role` WHERE parent = %s', (user,))
        roles = []
        for r in role_rows:
            if r and r[0]:
                roles.append(r[0])
        is_clerk = 'Loading Clerk' in roles
        is_receiver = 'Packhouse Receiver' in roles
        frappe.response['message'] = {
            'user': user,
            'full_name': full_name,
            'roles': roles,
            'is_loading_clerk': is_clerk,
            'is_packhouse_receiver': is_receiver
        }
    except Exception as e:
        frappe.log_error('avocado.get_session_info', str(e))
        frappe.response['message'] = {'error': str(e)}
