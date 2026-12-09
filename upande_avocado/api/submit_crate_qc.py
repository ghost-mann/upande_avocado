"""Ported from Server Script 'avocado.submit_crate_qc' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def submit_crate_qc():
    try:
        data = frappe.request.get_json() or {}
        crate_id = str(data.get("crate_id") or "").strip()
        batch_id = str(data.get("batch_id") or "").strip()
        inspector = str(data.get("inspector") or "").strip()
        fruits_ok = int(data.get("fruits_ok") or 0)
        issue_log = frappe.parse_json(data.get("issue_log") or "[]")
        if not crate_id or not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "crate_id and batch_id are required"}
        else:
            fruits_with_issues = len(issue_log)
            fruits_checked = fruits_ok + fruits_with_issues
            defect_rate = 0.0
            if fruits_checked > 0:
                defect_rate = round((fruits_with_issues / fruits_checked) * 100, 1)
            batch = frappe.get_doc("Harvest Batch", batch_id)
            load = frappe.db.get_value(
                "Field Loading Record",
                {"batch_id": batch_id},
                ["delivery_note", "truck", "supervisor"],
                as_dict=True
            )
            truck = ""
            supervisor_name = ""
            driver = ""
            delivery_note = ""
            if load:
                delivery_note = str(load.delivery_note or "")
                truck = str(load.truck or "")
                sup_emp = load.supervisor
                if sup_emp:
                    supervisor_name = frappe.db.get_value("Employee", sup_emp, "employee_name") or sup_emp
                if truck:
                    vehicle = frappe.db.get_value("Vehicle", truck, "driver_name")
                    if vehicle:
                        driver = str(vehicle)
            doc = frappe.new_doc("QC Inspection")
            doc.batch_id = batch_id
            doc.crate_id = crate_id
            doc.inspector = inspector
            doc.grn_number = batch.grn_number
            doc.delivery_note = delivery_note
            doc.block = batch.block
            doc.section = batch.section
            doc.driver = driver
            doc.truck = truck
            doc.supervisor = supervisor_name
            doc.fruits_ok = fruits_ok
            doc.fruits_with_issues = fruits_with_issues
            doc.fruits_checked = fruits_checked
            doc.defect_rate = defect_rate
            doc.submitted_at = frappe.utils.now_datetime()
            for idx, row in enumerate(issue_log):
                doc.append("issue_log", {
                    "fruit_seq": idx + 1,
                    "issue_type": str(row.get("issue_type") or ""),
                    "notes": str(row.get("notes") or "")
                })
            doc.insert(ignore_permissions=True)
            frappe.db.commit()
            frappe.response["message"] = {
                "inspection_id": doc.name,
                "crate_id": crate_id,
                "batch_id": batch_id,
                "fruits_checked": fruits_checked,
                "fruits_ok": fruits_ok,
                "fruits_with_issues": fruits_with_issues,
                "defect_rate": defect_rate
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("submit_crate_qc", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
