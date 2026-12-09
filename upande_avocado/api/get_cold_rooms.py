"""Ported from Server Script 'avocado.get_cold_rooms' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_cold_rooms():
    try:
        warehouses = frappe.get_all(
            "Warehouse",
            filters={"warehouse_type": "Cold Room", "disabled": 0},
            fields=["name", "warehouse_name"],
            order_by="warehouse_name asc"
        )
        result = []
        for w in warehouses:
            count = frappe.db.count("Pallet Record", {"cold_room": w.name, "status": "In Storage"})
            result.append({
                "name": w.name,
                "room_name": w.warehouse_name or w.name,
                "current_pallets": count,
                "max_pallets": 0,
                "capacity_pct": 0
            })
        frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("get_cold_rooms", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
