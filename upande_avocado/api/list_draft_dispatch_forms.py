"""Ported from Server Script 'avocado.list_draft_dispatch_forms' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def list_draft_dispatch_forms():
    try:
        rows = frappe.db.sql(
            "SELECT name, container_no, status FROM `tabAvocado Dispatch Form` "
            "WHERE docstatus = 0 ORDER BY modified DESC LIMIT 50",
            as_dict=True
        )
        out = []
        for r in rows:
            label = r.name
            extras = []
            if r.container_no:
                extras.append(str(r.container_no))
            # if r.destination:
            #     extras.append(str(r.destination))
            if extras:
                label = label + ' — ' + ' · '.join(extras)
            out.append({
                'name': r.name,
                'label': label,
                'status': r.status or 'Draft'
            })
        frappe.response['message'] = {'forms': out}
    except Exception as e:
        frappe.log_error('list_draft_dispatch_forms', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
