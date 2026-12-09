"""Ported from Server Script 'avocado.get_quality_parameters' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_quality_parameters():
    try:
        rows = frappe.get_all(
            "Avocado Quality Parameter",
            filters={"enabled": 1},
            fields=["name", "parameter_name", "category", "severity", "description"],
            order_by="category asc, parameter_name asc"
        )
        out = []
        for r in rows:
            out.append({
                "name": r.name,
                "parameter_name": r.parameter_name,
                "category": r.category,
                "severity": r.severity,
                "description": r.description or ""
            })
        frappe.response["message"] = out
    except Exception as e:
        frappe.log_error("get_quality_parameters", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
