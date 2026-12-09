"""Ported from Server Script 'avocado.accept_batch' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def accept_batch():
    try:
        data = frappe.request.get_json() or {}
        batch_id = str(data.get("batch_id") or "").strip()
        received_by = str(data.get("received_by") or "").strip()
        if not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "batch_id is required"}
        else:
            existing_grn = frappe.db.get_value("Goods Receipt Note", {"batch_id": batch_id}, "grn_number")
            if existing_grn:
                frappe.response["message"] = {"grn": existing_grn, "status": "already_accepted"}
            else:
                last_grn = frappe.db.get_value(
                    "Goods Receipt Note", {}, "grn_number", order_by="creation desc"
                )
                next_num = 1
                if last_grn:
                    last_num = int(str(last_grn).split("-")[-1])
                    next_num = last_num + 1
                grn_number = "GRN-" + str(next_num).zfill(4)
                batch = frappe.get_doc("Harvest Batch", batch_id)
                grn_doc = frappe.new_doc("Goods Receipt Note")
                grn_doc.grn_number = grn_number
                grn_doc.batch_id = batch_id
                grn_doc.farm = batch.farm_code
                grn_doc.block = batch.block
                grn_doc.received_by = received_by
                grn_doc.received_at = frappe.utils.now_datetime()
                grn_doc.status = "Active"
                grn_doc.insert(ignore_permissions=True)
                frappe.db.set_value("Harvest Batch", batch_id, {"status": "Received", "grn_number": grn_number})
                frappe.db.commit()
                frappe.response["message"] = {"grn": grn_number, "status": "accepted"}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("accept_batch", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
