"""Ported from Server Script 'avocado.get_pallet_info' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_pallet_info():
    try:
        data = frappe.request.get_json() or {}
        pallet_id = str(data.get("pallet_id") or "").strip()
        if not pallet_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "pallet_id is required"}
        else:
            pallet = frappe.db.get_value(
                "Pallet Record",
                {"pallet_id": pallet_id},
                ["name", "pallet_id", "batch_id", "grn_number", "size", "box_count", "net_weight_kg", "status"],
                as_dict=True
            )
            if not pallet:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Pallet not found"}
            else:
                frappe.response["message"] = pallet
    except Exception as e:
        frappe.log_error("get_pallet_info", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
