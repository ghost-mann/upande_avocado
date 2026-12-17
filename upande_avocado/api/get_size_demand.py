"""Ported from Server Script 'avocado.get_size_demand' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.stock.settings import get_settings


@frappe.whitelist()
def get_size_demand():
    try:
        result = []
        for z in get_settings().sizes:
            size = z["size"]
            total_result = frappe.db.sql(
                "SELECT SUM(net_weight_kg) FROM `tabPallet Record` WHERE size=%s AND status='Closed'",
                size
            )
            available_kg = float(total_result[0][0] or 0)
            assigned_line = frappe.db.get_value(
                "Packing Line",
                {"current_size": ["in", [size, z["label"]]], "status": "Active"},
                "line_name"
            )
            result.append({
                "size": size,
                "label": z["label"],
                "available_kg": round(available_kg, 2),
                "assigned_line": assigned_line or None
            })
        frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("get_size_demand", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
