"""Ported from Server Script 'avocado.list_sticker_options' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def list_sticker_options():
    try:
        farms = frappe.db.sql(
            "SELECT name FROM `tabFarm` ORDER BY name LIMIT 200",
            as_dict=True,
        )
        cold_rooms = frappe.db.sql(
            "SELECT name FROM `tabWarehouse` WHERE warehouse_type = 'Cold Room' AND disabled = 0 ORDER BY name LIMIT 200",
            as_dict=True,
        )
        if not cold_rooms:
            cold_rooms = frappe.db.sql(
                "SELECT name FROM `tabWarehouse` WHERE (name LIKE %s OR name LIKE %s) AND disabled = 0 ORDER BY name LIMIT 200",
                ("%Cold Room%", "%cold room%"),
                as_dict=True,
            )
        frappe.response["message"] = {"farms": farms, "cold_rooms": cold_rooms}
    except Exception as e:
        frappe.log_error("list_sticker_options", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
