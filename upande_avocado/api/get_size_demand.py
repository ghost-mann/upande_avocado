"""Ported from Server Script 'avocado.get_size_demand' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_size_demand():
    try:
        sizes = ["16s", "18s", "20s", "24s", "28s", "36s"]
        result = []
        for size in sizes:
            total_result = frappe.db.sql(
                "SELECT SUM(net_weight_kg) FROM `tabPallet Record` WHERE size=%s AND status='Closed'",
                size
            )
            available_kg = float(total_result[0][0] or 0)
            assigned_line = frappe.db.get_value(
                "Packing Line",
                {"current_size": size, "status": "Active"},
                "line_name"
            )
            result.append({
                "size": size,
                "available_kg": round(available_kg, 2),
                "assigned_line": assigned_line or None
            })
        frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("get_size_demand", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
