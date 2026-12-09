"""Ported from Server Script 'avocado.record_box_weight' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def record_box_weight():
    try:
        data = frappe.request.get_json() or {}
        box_id = str(data.get("box_id") or "").strip()
        weight_kg = float(data.get("weight_kg") or 0)
        batch_id = str(data.get("batch_id") or "").strip()
        grn = str(data.get("grn") or "").strip()
        if not box_id or weight_kg <= 0 or not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "box_id, weight_kg > 0 and batch_id are required"}
        else:
            emp_code = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
            doc = frappe.new_doc("Weight Record")
            doc.batch_id = batch_id
            doc.grn_number = grn
            doc.record_type = "Incoming"
            doc.reference_id = box_id
            doc.weight_kg = weight_kg
            if emp_code:
                doc.recorded_by = emp_code
            doc.recorded_at = frappe.utils.now_datetime()
            doc.insert(ignore_permissions=True)
            total_result = frappe.db.sql(
                "SELECT SUM(weight_kg) FROM `tabWeight Record` WHERE batch_id=%s AND record_type='Incoming'",
                batch_id
            )
            total = float(total_result[0][0] or 0)
            frappe.db.set_value("Harvest Batch", batch_id, "total_incoming_kg", total)
            frappe.db.commit()
            frappe.response["message"] = {
                "record_id": doc.name,
                "box_id": box_id,
                "weight_kg": weight_kg,
                "running_total_kg": round(total, 2)
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("record_box_weight", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
