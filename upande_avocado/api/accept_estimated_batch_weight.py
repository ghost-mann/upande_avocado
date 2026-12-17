"""Ported from Server Script 'avocado.accept_estimated_batch_weight' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import grn_closed

from upande_avocado.api._compat import payload


@frappe.whitelist()
def accept_estimated_batch_weight():
    try:
        data = payload()
        batch_id = str(data.get("batch_id") or "").strip()
        grn_of_batch = grn_closed(data.get("grn"), batch_id)
        if grn_of_batch:
            frappe.response["message"] = {"error": grn_of_batch + " is closed — intake can no longer be weighed"}
            return
        grn = str(data.get("grn") or "").strip()
        if not batch_id:
            frappe.response["message"] = {"error": "batch_id is required"}
        else:
            avg_kg = 18.0
            settings_name = "Sticker Calculation Settings"
            if frappe.db.exists("Sticker Calculation Settings", settings_name):
                sd = frappe.get_doc("Sticker Calculation Settings", settings_name)
                avg_kg = float(sd.get("avg_crate_weight_kg") or 18.0)
            crates = frappe.get_all(
                "Crate Allocation",
                filters={"batch_id_ref": batch_id},
                fields=["crate_id"]
            )
            if not crates:
                frappe.response["message"] = {"error": "No crates allocated to batch '" + batch_id + "'"}
            else:
                already = frappe.get_all(
                    "Weight Record",
                    filters={"harvest_delivery_note": batch_id, "record_type": "Incoming"},
                    fields=["reference_id"]
                )
                already_set = set()
                for w in already:
                    if w.get("reference_id"):
                        already_set.add(w.get("reference_id"))
                emp_code = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
                now = frappe.utils.now_datetime()
                inserted = 0
                for c in crates:
                    cid = c.get("crate_id")
                    if not cid or cid in already_set:
                        continue
                    doc = frappe.new_doc("Weight Record")
                    doc.harvest_delivery_note = batch_id
                    doc.grn_number = grn
                    doc.record_type = "Incoming"
                    doc.reference_id = cid
                    doc.weight_kg = avg_kg
                    if emp_code:
                        doc.recorded_by = emp_code
                    doc.recorded_at = now
                    doc.insert(ignore_permissions=True)
                    inserted = inserted + 1
                total_result = frappe.db.sql(
                    "SELECT SUM(weight_kg) FROM `tabWeight Record` WHERE harvest_delivery_note=%s AND record_type='Incoming'",
                    (batch_id,)
                )
                total = float(total_result[0][0] or 0)
                count_result = frappe.db.sql(
                    "SELECT COUNT(*) FROM `tabWeight Record` WHERE harvest_delivery_note=%s AND record_type='Incoming'",
                    (batch_id,)
                )
                count = int(count_result[0][0] or 0)
                frappe.db.set_value("Harvest Delivery Note", batch_id, "total_incoming_kg", total)
                frappe.db.commit()
                frappe.response["message"] = {
                    "batch_id": batch_id,
                    "avg_crate_weight_kg": avg_kg,
                    "crates_inserted": inserted,
                    "crates_weighed": count,
                    "running_total_kg": round(total, 2),
                    "is_estimated": True
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("accept_estimated_batch_weight", str(e))
        frappe.response["message"] = {"error": str(e)}
