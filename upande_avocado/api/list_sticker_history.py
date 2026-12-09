"""Ported from Server Script 'avocado.list_sticker_history' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def list_sticker_history():
    try:
        args = frappe.form_dict
        limit = int(args.get("limit") or 100)
        if limit > 300:
            limit = 300
        rows = frappe.db.sql(
            """
            SELECT s.name, s.sticker_type, s.count, s.first_id, s.last_id, s.notes, s.creation,
                   f.file_url, f.file_name
            FROM `tabAvocado Stickers` s
            LEFT JOIN `tabFile` f
              ON f.attached_to_doctype = 'Avocado Stickers' AND f.attached_to_name = s.name
            WHERE s.docstatus IN (0, 1)
            ORDER BY s.creation DESC
            LIMIT %s
            """,
            (limit,),
            as_dict=True,
        )
        frappe.response["message"] = {"rows": rows}
    except Exception as e:
        frappe.log_error("list_sticker_history", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
