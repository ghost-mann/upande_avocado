"""Ported from Server Script 'avocado.assign_lines_bulk' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def assign_lines_bulk():
    try:
        data = frappe.request.get_json() or {}
        assignments = data.get("assignments") or []
        grn = str(data.get("grn") or "").strip()
        assigned_by = str(data.get("assigned_by") or "").strip()
        if not assignments:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "assignments is required"}
        else:
            results = []
            ok_count = 0
            fail_count = 0
            now = frappe.utils.now_datetime()
            for a in assignments:
                line_id = str((a or {}).get("line_id") or "").strip()
                size = str((a or {}).get("size") or "").strip()
                row = {"line_id": line_id, "size": size, "ok": False, "error": None}
                if not line_id or not size:
                    row["error"] = "line_id and size required"
                elif not frappe.db.exists("Packing Line", line_id):
                    row["error"] = "Line not found"
                else:
                    update_payload = {
                        "current_size": size,
                        "status": "Active",
                        "assigned_by": assigned_by,
                        "assigned_at": now
                    }
                    if grn:
                        update_payload["current_grn"] = grn
                    frappe.db.set_value("Packing Line", line_id, update_payload)
                    row["ok"] = True
                if row["ok"]:
                    ok_count = ok_count + 1
                else:
                    fail_count = fail_count + 1
                results.append(row)
            frappe.db.commit()
            frappe.response["message"] = {
                "results": results,
                "ok_count": ok_count,
                "fail_count": fail_count,
                "grn": grn
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("assign_lines_bulk", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
