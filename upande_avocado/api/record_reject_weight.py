"""Ported from Server Script 'avocado.record_reject_weight' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import payload


@frappe.whitelist()
def record_reject_weight():
    try:
      data = payload()
      weight_kg = float(data.get("weight_kg") or 0)
      grn = str(data.get("grn") or "").strip()
      batch_id = str(data.get("batch_id") or "").strip()
      line = str(data.get("line") or "").strip()
      if weight_kg <= 0 or not batch_id:
          frappe.response.http_status_code = 400
          frappe.response["message"] = {"error": "weight_kg > 0 and batch_id are required"}
      elif frappe.db.get_value("Goods Receipt Note", grn or frappe.db.get_value("Harvest Delivery Note", batch_id, "grn_number"), "status") == "Closed":
          frappe.response.http_status_code = 400
          frappe.response["message"] = {"error": (grn or "This GRN") + " is closed — rejects can no longer be added"}
      else:
          emp_code = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
          doc = frappe.new_doc("Weight Record")
          doc.harvest_delivery_note = batch_id
          doc.grn_number = grn
          doc.record_type = "Reject"
          doc.reference_id = "REJ-" + str(frappe.utils.now_datetime()).replace(" ", "-").replace(":", "")
          doc.weight_kg = weight_kg
          doc.line = line
          if emp_code:
              doc.recorded_by = emp_code
          doc.recorded_at = frappe.utils.now_datetime()
          doc.insert(ignore_permissions=True)
          total_result = frappe.db.sql(
              "SELECT SUM(weight_kg) FROM `tabWeight Record` WHERE harvest_delivery_note=%s AND record_type='Reject'",
              batch_id
          )
          total = float(total_result[0][0] or 0)
          frappe.db.set_value("Harvest Delivery Note", batch_id, "total_reject_kg", total)
          frappe.db.commit()
          frappe.response["message"] = {
              "record_id": doc.name,
              "weight_kg": weight_kg,
              "line": line,
              "running_total_kg": round(total, 2)
          }
    except Exception as e:
      frappe.db.rollback()
      frappe.log_error("record_reject_weight", str(e))
      frappe.response.http_status_code = 500
      frappe.response["message"] = {"error": str(e)}
