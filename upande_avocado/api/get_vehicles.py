"""Ported from Server Script 'avocado.get_vehicles' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_vehicles():
    try:
        rows = frappe.get_all(
            "Vehicle",
            fields=["name", "license_plate"],
            order_by="license_plate asc"
        )
        vehicles = []
        for r in rows:
            vehicles.append({
                "name": r.name,
                "license_plate": r.license_plate
            })
        frappe.response["message"] = vehicles
    except Exception as e:
        frappe.log_error("get_vehicles", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
