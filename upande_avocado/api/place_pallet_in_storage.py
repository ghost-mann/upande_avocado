"""Ported from Server Script 'avocado.place_pallet_in_storage' (v15 kaitet-group, modified 2026-05-14)."""

import frappe

from upande_avocado.api._compat import payload

from upande_avocado.stock.packing import move_pallet


@frappe.whitelist()
def place_pallet_in_storage():
    try:
        data = payload()
        pallet_id = str(data.get("pallet_id") or "").strip()
        cold_room = str(data.get("cold_room") or "").strip()
        placed_by = str(data.get("placed_by") or "").strip()
        if not pallet_id or not cold_room:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "pallet_id and cold_room are required"}
        else:
            pallet = frappe.db.get_value("Pallet Record", {"pallet_id": pallet_id}, "name")
            if not pallet:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Pallet '" + pallet_id + "' not found in registry"}
            elif not frappe.db.exists("Warehouse", cold_room):
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Cold room '" + cold_room + "' not found (must be a Warehouse)"}
            else:
                frappe.db.set_value(
                    "Pallet Record",
                    pallet,
                    {
                        "cold_room": cold_room,
                        "status": "In Storage",
                        "placed_at": frappe.utils.now_datetime()
                    }
                )
                stock_entry = move_pallet(pallet, cold_room)
                frappe.db.commit()
                frappe.response["message"] = {
                    "pallet_id": pallet_id,
                    "cold_room": cold_room,
                    "status": "In Storage",
                    "stock_entry": stock_entry
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("place_pallet_in_storage", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
