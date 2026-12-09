"""Ported from Server Script 'avocado.get_sticker_settings' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_sticker_settings():
    try:
        avg_kg = 18.0
        reject_pct = 20.0
        name = "Sticker Calculation Settings"
        if frappe.db.exists("Sticker Calculation Settings", name):
            d = frappe.get_doc("Sticker Calculation Settings", name)
            avg_kg = float(d.get("avg_crate_weight_kg") or 18.0)
            reject_pct = float(d.get("reject_pct") or 20.0)
        else:
            rows = frappe.get_all(
                "Sticker Calculation Settings",
                fields=["name", "avg_crate_weight_kg", "reject_pct"],
                limit=1
            )
            if rows:
                r = rows[0]
                avg_kg = float(r.get("avg_crate_weight_kg") or 18.0)
                reject_pct = float(r.get("reject_pct") or 20.0)
        frappe.response["message"] = {
            "avg_crate_weight_kg": avg_kg,
            "reject_pct": reject_pct
        }
    except Exception as e:
        frappe.log_error("get_sticker_settings", str(e))
        frappe.response["message"] = {"error": str(e), "avg_crate_weight_kg": 18.0, "reject_pct": 20.0}
