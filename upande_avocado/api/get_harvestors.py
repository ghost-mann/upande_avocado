"""Ported from Server Script 'avocado.get_harvestors' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_harvestors():
    try:
        teams = frappe.get_all(
            "Harvest Team",
            fields=["name", "team_number", "block"]
        )
        result = []
        for team in teams:
            members = frappe.get_all(
                "Harvest Team Member",
                filters={"parent": team.name, "parenttype": "Harvest Team"},
                fields=["employee", "employee_name"],
                order_by="idx asc"
            )
            for m in members:
                emp_name = m.employee_name
                if not emp_name and m.employee:
                    emp_name = frappe.db.get_value("Employee", m.employee, "employee_name") or m.employee
                result.append({
                    "employee_code": m.employee or "",
                    "name": emp_name or m.employee or "",
                    "team_number": team.team_number,
                    "team_id": team.name,
                    "block": team.block,
                    "label": str(emp_name or m.employee or "") + " — Team " + str(team.team_number)
                })
        frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("get_harvestors", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
