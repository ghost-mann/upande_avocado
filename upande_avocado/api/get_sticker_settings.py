"""Ported from Server Script 'avocado.get_sticker_settings' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.stock.settings import get_settings


@frappe.whitelist()
def get_sticker_settings():
    try:
        s = get_settings()
        avg_kg = s.avg_crate_weight_kg
        reject_pct = s.reject_pct
        frappe.response["message"] = {
            "avg_crate_weight_kg": avg_kg,
            "reject_pct": reject_pct
        }
    except Exception as e:
        frappe.log_error("get_sticker_settings", str(e))
        frappe.response["message"] = {"error": str(e), "avg_crate_weight_kg": 18.0, "reject_pct": 20.0}
