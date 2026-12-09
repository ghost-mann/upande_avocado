"""Ported from Server Script 'avocado.get_inbound_vehicles' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import get_all_if_exists


@frappe.whitelist()
def get_inbound_vehicles():
    try:
        loads = get_all_if_exists(
            "Field Loading Record",
            filters={"status": "In Transit"},
            fields=["name", "truck", "delivery_note", "batch_id", "departed_at", "crate_count"],
            order_by="departed_at desc"
        )
        seen = {}
        result = []
        for l in loads:
            if not l.truck:
                continue
            if l.truck in seen:
                continue
            seen[l.truck] = True
            v = frappe.db.get_value(
                "Vehicle",
                l.truck,
                ["name", "license_plate"],
                as_dict=True
            )
            if not v:
                continue
            transit_minutes = 0
            if l.departed_at:
                now = frappe.utils.now_datetime()
                diff = now - l.departed_at
                transit_minutes = int(diff.total_seconds() / 60)
            result.append({
                "name": v.name,
                "license_plate": v.license_plate,
                "delivery_note": l.delivery_note,
                "batch_id": l.batch_id,
                "crate_count": l.crate_count,
                "transit_minutes": transit_minutes
            })
        frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("get_inbound_vehicles", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
