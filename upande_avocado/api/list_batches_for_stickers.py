"""Ported from Server Script 'avocado.list_batches_for_stickers' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def list_batches_for_stickers():
    try:
        args = frappe.form_dict
        q = (args.get("q") or "").strip()
        limit = int(args.get("limit") or 100)
        if limit > 300:
            limit = 300
        conditions = ["grn_number IS NOT NULL", "grn_number != ''"]
        values = []
        if q:
            conditions.append("(name LIKE %s OR grn_number LIKE %s)")
            values.append("%" + q + "%")
            values.append("%" + q + "%")
        where = "WHERE " + " AND ".join(conditions)
        rows = frappe.db.sql(
            "SELECT name AS batch_id, grn_number, status, total_incoming_kg, creation "
            "FROM `tabHarvest Delivery Note` " + where +
            " ORDER BY creation DESC LIMIT %s",
            values + [limit],
            as_dict=True,
        )
        frappe.response["message"] = {"rows": rows}
    except Exception as e:
        frappe.log_error("list_batches_for_stickers", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
