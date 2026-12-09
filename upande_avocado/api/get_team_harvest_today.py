"""Ported from Server Script 'avocado.get_team_harvest_today' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_team_harvest_today():
    try:
        data = frappe.request.get_json() or {}
        team_id = str(data.get("team_id") or "").strip()
        if not team_id:
            frappe.response["message"] = {"error": "team_id is required"}
        else:
            today = str(frappe.utils.today())
            rows = frappe.get_all(
                "Crate Allocation",
                filters={"team_id": team_id, "creation": [">=", today]},
                fields=["name", "status"]
            )
            total = len(rows)
            filling = len([r for r in rows if r.status == "Filling"])
            full = len([r for r in rows if r.status == "Full"])
            ready = len([r for r in rows if r.status == "Ready for Collection"])
            in_transit = len([r for r in rows if r.status == "In Transit"])
            received = len([r for r in rows if r.status == "Received"])
            frappe.response["message"] = {
                "team_id": team_id,
                "total": total,
                "filling": filling,
                "full": full,
                "ready": ready,
                "in_transit": in_transit,
                "received": received
            }
    except Exception as e:
        frappe.log_error("get_team_harvest_today", str(e))
        frappe.response["message"] = {"error": str(e)}
