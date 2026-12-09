"""Ported from Server Script 'avocado._probe_clearcache' (v15 kaitet-group, modified 2026-09-01)."""

import frappe


@frappe.whitelist()
def probe_clearcache():

    try:
        ok = {}
        try:
            c = frappe.cache()
            ok['cache_obj'] = str(type(c))
        except Exception as e:
            ok['cache_obj'] = 'FAIL: ' + str(e)
        try:
            frappe.cache().delete_value('doctype_map')
            ok['delete_doctype_map'] = 'OK'
        except Exception as e:
            ok['delete_doctype_map'] = 'FAIL: ' + str(e)
        try:
            frappe.cache().delete_keys('has_role:*')
            ok['delete_has_role'] = 'OK'
        except Exception as e:
            ok['delete_has_role'] = 'FAIL: ' + str(e)
        try:
            frappe.cache().delete_key('has_permission:Harvest Delivery Note')
            ok['delete_has_perm'] = 'OK'
        except Exception as e:
            ok['delete_has_perm'] = 'FAIL: ' + str(e)
        frappe.response['message'] = ok
    except Exception as e:
        frappe.response['message'] = {'error': str(e)}
