"""Ported from Server Script 'avocado.get_bays' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_bays():
    try:
        data = frappe.request.get_json() or {}
        room_id = str(data.get("room_id") or "").strip()
        if not room_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "room_id is required"}
        else:
            bays = frappe.get_all(
                "Bay",
                filters={"cold_room": room_id, "status": "Active"},
                fields=["name", "bay_id", "bay_name", "max_pallets"],
                order_by="bay_id asc"
            )
            result = []
            for b in bays:
                count = frappe.db.count("Pallet Record", {"bay": b.name, "status": "In Storage"})
                result.append({
                    "name": b.name,
                    "bay_name": b.bay_name or b.bay_id,
                    "bay_barcode": b.bay_id,
                    "current_pallets": count,
                    "max_pallets": b.max_pallets or 0
                })
            frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("get_bays", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
