"""Ported from Server Script 'avocado.get_blocks' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_blocks():
    try:
        data = frappe.request.get_json() or {}
        farm = str(data.get("farm") or "").strip()
        section = str(data.get("section") or "").strip()
        if not farm:
            frappe.response["message"] = {"error": "farm is required"}
        else:
            filters = {"custom_farm": farm, "warehouse_type": "Block"}
            if section:
                filters["parent_warehouse"] = section
            rows = frappe.get_all(
                "Warehouse",
                filters=filters,
                fields=["name", "warehouse_name"],
                order_by="warehouse_name asc"
            )
            blocks = []
            for r in rows:
                blocks.append({
                    "name": r.name,
                    "label": r.warehouse_name
                })
            frappe.response["message"] = blocks
    except Exception as e:
        frappe.log_error("get_blocks", str(e))
        frappe.response["message"] = {"error": str(e)}
