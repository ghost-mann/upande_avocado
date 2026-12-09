"""Ported from Server Script 'avocado.get_sections' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_sections():
    try:
        data = frappe.request.get_json() or {}
        farm = str(data.get("farm") or "").strip()
        rows = frappe.get_all(
            "Warehouse",
            filters={"custom_farm": farm, "warehouse_type": "Section"} if farm else {"warehouse_type": "Section"},
            fields=["name", "warehouse_name"],
            order_by="warehouse_name asc"
        )
        sections = []
        for r in rows:
            sections.append({
                "name": r.name,
                "label": r.warehouse_name
            })
        frappe.response["message"] = sections
    except Exception as e:
        frappe.log_error("get_sections", str(e))
        frappe.response["message"] = {"error": str(e)}
