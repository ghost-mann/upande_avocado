"""Ported from Server Script 'avocado.get_harvest_kpis' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_harvest_kpis():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        team_id = str(data.get("team_id") or "").strip()
        today = str(frappe.utils.today())

        NOT_COLLECTED = ("Filling", "Full", "Ready for Collection")
        COLLECTED = ("In Transit", "Released", "Received", "Returned")

        total = frappe.db.count("Crate Allocation", {"creation": [">=", today]})

        team_total = 0
        team_not_collected = 0
        team_collected = 0
        if team_id:
            resolved_team = team_id
            if not frappe.db.exists("Crate Allocation", {"team_id": team_id}):
                tn = frappe.db.get_value("Harvest Team", {"team_number": team_id}, "name")
                if tn:
                    resolved_team = tn
            team_total = frappe.db.count(
                "Crate Allocation",
                {"team_id": resolved_team, "creation": [">=", today]}
            )
            team_not_collected = frappe.db.count(
                "Crate Allocation",
                {"team_id": resolved_team, "creation": [">=", today], "status": ["in", NOT_COLLECTED]}
            )
            team_collected = frappe.db.count(
                "Crate Allocation",
                {"team_id": resolved_team, "creation": [">=", today], "status": ["in", COLLECTED]}
            )

        me_total = frappe.db.count(
            "Crate Allocation",
            {"owner": frappe.session.user, "creation": [">=", today]}
        )
        me_not_collected = frappe.db.count(
            "Crate Allocation",
            {"owner": frappe.session.user, "creation": [">=", today], "status": ["in", NOT_COLLECTED]}
        )
        me_collected = frappe.db.count(
            "Crate Allocation",
            {"owner": frappe.session.user, "creation": [">=", today], "status": ["in", COLLECTED]}
        )

        frappe.response["message"] = {
            "total_today": total,
            "team_total_today": team_total,
            "team_not_collected": team_not_collected,
            "team_collected": team_collected,
            "me_total_today": me_total,
            "me_not_collected": me_not_collected,
            "me_collected": me_collected,
            "team_id": team_id,
            "user": frappe.session.user,
            "date": today,
        }
    except Exception as e:
        frappe.log_error("get_harvest_kpis", str(e))
        frappe.response["message"] = {"error": str(e)}
