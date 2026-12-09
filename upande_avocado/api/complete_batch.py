"""Ported from Server Script 'avocado.complete_batch' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def complete_batch():
    try:
        data = frappe.request.get_json() or {}
        batch_id = str(data.get("batch_id") or "").strip()
        if not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "batch_id is required"}
        else:
            batch = frappe.db.get_value(
                "Harvest Batch",
                batch_id,
                ["name", "batch_id", "grn_number", "status"],
                as_dict=True
            )
            if not batch:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Batch not found"}
            elif batch.status == "Closed":
                frappe.response.http_status_code = 409
                frappe.response["message"] = {"error": "Batch is already Closed"}
            else:
                frappe.db.set_value("Harvest Batch", batch_id, "status", "Closed")
                idled_lines = []
                if batch.grn_number:
                    lines = frappe.get_all(
                        "Packing Line",
                        filters={"current_grn": batch.grn_number, "status": "Active"},
                        pluck="name"
                    )
                    for ln in lines:
                        frappe.db.set_value(
                            "Packing Line",
                            ln,
                            {"status": "Idle", "current_grn": "", "current_size": ""}
                        )
                        idled_lines.append(ln)
                frappe.db.commit()
                frappe.response["message"] = {
                    "batch_id": batch.name,
                    "batch_display_id": batch.batch_id,
                    "grn": batch.grn_number,
                    "status": "Closed",
                    "idled_lines": idled_lines
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("complete_batch", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
