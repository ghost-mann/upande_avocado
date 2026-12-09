"""Ported from Server Script 'avocado.get_packing_context' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_packing_context():
    try:
        data = frappe.request.get_json() or {}
        line_id = str(data.get("line_id") or "").strip()
        if not line_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "line_id is required"}
        else:
            line = frappe.db.get_value(
                "Packing Line",
                line_id,
                ["line_name", "current_size", "current_grn", "status", "packed_kg"],
                as_dict=True
            )
            if not line:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Line not found"}
            else:
                sizes = ["16s", "18s", "20s", "24s", "28s", "36s"]
                demand = []
                for size in sizes:
                    res = frappe.db.sql(
                        "SELECT SUM(net_weight_kg) FROM `tabPallet Record` WHERE size=%s AND status='Closed'",
                        size
                    )
                    demand.append({"size": size, "available_kg": round(float(res[0][0] or 0), 2)})
                frappe.response["message"] = {
                    "line_id": line_id,
                    "line_name": line.line_name,
                    "assigned_size": line.current_size,
                    "grn": line.current_grn,
                    "status": line.status,
                    "packed_kg": round(float(line.packed_kg or 0), 2),
                    "size_demand": demand
                }
    except Exception as e:
        frappe.log_error("get_packing_context", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
