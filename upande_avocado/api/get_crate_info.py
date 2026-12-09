"""Ported from Server Script 'avocado.get_crate_info' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_crate_info():
    try:
        data = frappe.request.get_json() or {}
        crate_id = str(data.get("crate_id") or "").strip()
        if not crate_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "crate_id is required"}
        else:
            alloc = frappe.db.get_value(
                "Crate Allocation",
                {"crate_id": crate_id},
                ["name", "session_id", "team_id", "harvestor"],
                as_dict=True
            )
            if not alloc:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Crate not found"}
            else:
                batch = frappe.db.get_value(
                    "Harvest Batch",
                    {"session_id": alloc.session_id, "team_id": alloc.team_id},
                    ["name", "batch_id", "delivery_note", "farm_code", "block", "section", "team_id", "grn_number"],
                    as_dict=True
                )
                if not batch:
                    frappe.response.http_status_code = 404
                    frappe.response["message"] = {"error": "No batch found for this crate"}
                else:
                    load = frappe.db.get_value(
                        "Field Loading Record",
                        {"batch_id": batch.name},
                        ["truck", "supervisor"],
                        as_dict=True
                    )
                    truck = ""
                    supervisor_name = ""
                    driver = ""
                    if load:
                        truck = str(load.truck or "")
                        sup_emp = load.supervisor
                        if sup_emp:
                            supervisor_name = frappe.db.get_value("Employee", sup_emp, "employee_name") or sup_emp
                        if truck:
                            vehicle = frappe.db.get_value("Vehicle", truck, ["license_plate", "driver_name"], as_dict=True)
                            if vehicle:
                                driver = str(vehicle.driver_name or "")
                    frappe.response["message"] = {
                        "crate_id": crate_id,
                        "batch_id": batch.name,
                        "batch_display_id": batch.batch_id,
                        "delivery_note": batch.delivery_note,
                        "grn_number": batch.grn_number,
                        "block": batch.block,
                        "section": batch.section,
                        "farm_code": batch.farm_code,
                        "driver": driver,
                        "truck": truck,
                        "supervisor": supervisor_name
                    }
    except Exception as e:
        frappe.log_error("get_crate_info", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
