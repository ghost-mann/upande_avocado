"""Ported from Server Script 'avocado.get_loading_plan' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def get_loading_plan():
    try:
        rows = frappe.db.sql(
            "SELECT IFNULL(size,'') AS size, COUNT(*) AS pallets, SUM(box_count) AS boxes, SUM(net_weight_kg) AS weight "
            "FROM `tabPallet Record` WHERE status='In Storage' AND IFNULL(size,'') != '' "
            "GROUP BY size ORDER BY CAST(size AS UNSIGNED), size",
            as_dict=True
        )
        result = []
        total_pallets = 0
        total_boxes = 0
        total_kg = 0.0
        for r in rows:
            pallets = int(r.pallets or 0)
            boxes = int(r.boxes or 0)
            weight = round(float(r.weight or 0), 2)
            total_pallets = total_pallets + pallets
            total_boxes = total_boxes + boxes
            total_kg = total_kg + weight
            result.append({
                "size": r.size,
                "pallets": pallets,
                "boxes": boxes,
                "total_kg": weight
            })
        frappe.response["message"] = {
            "rows": result,
            "totals": {
                "pallets": total_pallets,
                "boxes": total_boxes,
                "total_kg": round(total_kg, 2)
            }
        }
    except Exception as e:
        frappe.log_error("get_loading_plan", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
