"""Ported from Server Script 'avocado.get_mass_balance' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_mass_balance():
    try:
        data = frappe.request.get_json() or {}
        grn = str(data.get("grn") or "").strip()
        if not grn:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "grn is required"}
        else:
            batch = frappe.db.get_value(
                "Harvest Batch",
                {"grn_number": grn},
                ["name", "total_incoming_kg", "total_reject_kg", "export_kg"],
                as_dict=True
            )
            if not batch:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "No batch found for this GRN"}
            else:
                delivered = float(batch.total_incoming_kg or 0)
                rejects = float(batch.total_reject_kg or 0)
                exports = float(batch.export_kg or 0)
                variance = delivered - (exports + rejects)
                balanced = abs(variance) < 10
                frappe.response["message"] = {
                    "grn": grn,
                    "batch_id": batch.name,
                    "delivered_kg": round(delivered, 2),
                    "exports_kg": round(exports, 2),
                    "rejects_kg": round(rejects, 2),
                    "variance_kg": round(variance, 2),
                    "balanced": balanced,
                    "formula": "Delivered - (Exports + Rejects) = Variance"
                }
    except Exception as e:
        frappe.log_error("get_mass_balance", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
