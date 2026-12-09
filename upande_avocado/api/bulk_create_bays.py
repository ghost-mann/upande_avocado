"""Ported from Server Script 'avocado.bulk_create_bays' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def bulk_create_bays():
    try:
        data = frappe.request.get_json() or {}
        count = int(data.get("count") or 0)
        cold_room = str(data.get("cold_room") or "").strip()
        prefix = str(data.get("prefix") or "BAY").strip().upper()
        if count <= 0 or count > 500:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "count must be between 1 and 500"}
        elif not cold_room:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "cold_room (Warehouse name) is required"}
        elif not frappe.db.exists("Warehouse", cold_room):
            frappe.response.http_status_code = 404
            frappe.response["message"] = {"error": "Warehouse '" + cold_room + "' not found"}
        else:
            like_pattern = prefix + "-%"
            last = frappe.db.sql(
                "SELECT bay_id FROM `tabBay` WHERE bay_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
                like_pattern,
                as_dict=True
            )
            next_num = 1
            if last:
                try:
                    next_num = int(str(last[0].bay_id).split("-")[-1]) + 1
                except Exception:
                    next_num = 1
            created = []
            for i in range(count):
                seq = next_num + i
                bay_id = prefix + "-" + str(seq).zfill(4)
                doc = frappe.new_doc("Bay")
                doc.bay_id = bay_id
                doc.bay_name = bay_id
                doc.cold_room = cold_room
                doc.serial_no = seq
                doc.status = "Active"
                doc.insert(ignore_permissions=True)
                created.append(bay_id)
            frappe.db.commit()
            frappe.response["message"] = {
                "created": len(created),
                "cold_room": cold_room,
                "first": created[0] if created else None,
                "last": created[-1] if created else None,
                "bay_ids": created
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("bulk_create_bays", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
