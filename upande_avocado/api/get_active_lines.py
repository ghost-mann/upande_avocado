"""Ported from Server Script 'avocado.get_active_lines' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_active_lines():
    try:
        lines = frappe.get_all(
            "Packing Line",
            fields=["name", "line_name", "status", "current_size", "current_grn", "packed_kg", "assigned_at", "assigned_by"],
            order_by="line_name asc"
        )
        frappe.response["message"] = lines
    except Exception as e:
        frappe.log_error("get_active_lines", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
