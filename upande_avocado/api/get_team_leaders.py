"""Ported from Server Script 'avocado.get_team_leaders' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_team_leaders():
    try:
        teams = frappe.get_all(
            "Harvest Team",
            fields=["team_leader", "team_number", "block", "section"]
        )
        leaders = []
        for t in teams:
            emp = frappe.db.get_value("Employee", t.team_leader, ["employee_name", "name"], as_dict=True)
            if emp:
                leaders.append({
                    "employee_code": emp.name,
                    "name": emp.employee_name,
                    "team_number": t.team_number,
                    "block": t.block,
                    "label": emp.employee_name + " — " + str(t.team_number)
                })
        frappe.response["message"] = leaders
    except Exception as e:
        frappe.log_error("get_team_leaders", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
