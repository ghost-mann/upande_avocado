"""Ported from Server Script 'avocado.get_farms' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_farms():
    try:
        # v15 picked custom_location == "Kitale" and read the `farm` field; the v16 Farm
        # has neither, so take Kaitet Ltd.'s farms and its `farm_name` field instead.
        rows = frappe.get_all(
            "Farm",
            filters={"company": "Kaitet Ltd."},
            fields=["name", "farm_name", "abbreviation"],
            order_by="farm_name asc"
        )
        farms = []
        for r in rows:
            farms.append({
                "name": r.name,
                "farm_name": r.farm_name or r.name,
                "farm_code": r.abbreviation or r.name
            })
        frappe.response["message"] = farms
    except Exception as e:
        frappe.log_error("get_farms", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
