"""Ported from Server Script 'avocado.assign_line_to_size' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def assign_line_to_size():
    try:
        data = frappe.request.get_json() or {}
        line_id = str(data.get("line_id") or "").strip()
        size = str(data.get("size") or "").strip()
        assigned_by = str(data.get("assigned_by") or "").strip()
        grn = str(data.get("grn") or "").strip()
        if not line_id or not size:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "line_id and size are required"}
        else:
            update_payload = {
                "current_size": size,
                "status": "Active",
                "assigned_by": assigned_by,
                "assigned_at": frappe.utils.now_datetime()
            }
            if grn:
                update_payload["current_grn"] = grn
            frappe.db.set_value("Packing Line", line_id, update_payload)
            frappe.db.commit()
            line = frappe.db.get_value(
                "Packing Line",
                line_id,
                ["line_name", "current_size", "current_grn", "status", "assigned_at"],
                as_dict=True
            )
            frappe.response["message"] = {
                "line_id": line_id,
                "line_name": line.line_name,
                "size": size,
                "grn": line.current_grn,
                "status": "Active",
                "assigned_at": str(line.assigned_at)
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("assign_line_to_size", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
