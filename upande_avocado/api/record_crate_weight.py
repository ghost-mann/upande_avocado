"""Ported from Server Script 'avocado.record_crate_weight' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import grn_closed


@frappe.whitelist()
def record_crate_weight():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_id = str(data.get("crate_id") or "").strip()
        weight_kg = float(data.get("weight_kg") or 0)
        grn = str(data.get("grn") or "").strip()
        batch_id = str(data.get("batch_id") or "").strip()
        grn_of_batch = grn_closed(data.get("grn"), batch_id)
        if grn_of_batch:
            frappe.response["message"] = {"error": grn_of_batch + " is closed — intake can no longer be weighed"}
            return
        if not crate_id or weight_kg <= 0 or not batch_id:
            frappe.response["message"] = {"error": "crate_id, weight_kg > 0 and batch_id are required"}
        else:
            # Cycle-aware: find the allocation tied to THIS batch (a crate may have
            # multiple allocations across cycles in a day; we want the one for the
            # GRN being weighed).
            alloc_rows = frappe.db.sql(
                """SELECT name, batch_id_ref
                   FROM `tabCrate Allocation`
                   WHERE crate_id = %s AND batch_id_ref = %s
                   ORDER BY creation DESC
                   LIMIT 1""",
                (crate_id, batch_id),
                as_dict=True,
            )
            if not alloc_rows:
                # Fall back: maybe it just hasn't been linked yet — check open uncollected
                any_alloc = frappe.db.sql(
                    """SELECT name, batch_id_ref
                       FROM `tabCrate Allocation`
                       WHERE crate_id = %s
                       ORDER BY creation DESC
                       LIMIT 1""",
                    (crate_id,),
                    as_dict=True,
                )
                if not any_alloc:
                    frappe.response["message"] = {"error": "Crate '" + crate_id + "' has no allocation — it was never scanned in the field"}
                else:
                    wrong = any_alloc[0]
                    frappe.response["message"] = {
                        "error": "Crate '" + crate_id + "' belongs to a different batch (" + str(wrong.batch_id_ref or "unallocated") + "). Scan a crate from this truck's DN.",
                        "wrong_batch": True,
                        "crate_batch": wrong.batch_id_ref,
                        "current_batch": batch_id
                    }
            else:
                alloc = alloc_rows[0]
                existing = frappe.db.get_value(
                    "Weight Record",
                    {"harvest_delivery_note": batch_id, "record_type": "Incoming", "reference_id": crate_id},
                    ["name", "weight_kg", "recorded_at"],
                    as_dict=True
                )
                if existing:
                    frappe.response["message"] = {
                        "error": "Crate '" + crate_id + "' has already been weighed on this batch (" + str(existing.weight_kg) + " kg at " + str(existing.recorded_at) + ")",
                        "already_weighed": True,
                        "previous_weight": existing.weight_kg,
                        "previous_at": str(existing.recorded_at)
                    }
                else:
                    emp_code = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
                    doc = frappe.new_doc("Weight Record")
                    doc.harvest_delivery_note = batch_id
                    doc.grn_number = grn
                    doc.record_type = "Incoming"
                    doc.reference_id = crate_id
                    doc.weight_kg = weight_kg
                    if emp_code:
                        doc.recorded_by = emp_code
                    doc.recorded_at = frappe.utils.now_datetime()
                    doc.insert(ignore_permissions=True)
                    total_result = frappe.db.sql(
                        "SELECT SUM(weight_kg) FROM `tabWeight Record` WHERE harvest_delivery_note=%s AND record_type='Incoming'",
                        batch_id
                    )
                    total = float(total_result[0][0] or 0)
                    count_result = frappe.db.sql(
                        "SELECT COUNT(*) FROM `tabWeight Record` WHERE harvest_delivery_note=%s AND record_type='Incoming'",
                        batch_id
                    )
                    count = int(count_result[0][0] or 0)
                    frappe.db.set_value("Harvest Delivery Note", batch_id, "total_incoming_kg", total)
                    frappe.db.commit()
                    frappe.response["message"] = {
                        "record_id": doc.name,
                        "crate_id": crate_id,
                        "weight_kg": weight_kg,
                        "running_total_kg": round(total, 2),
                        "crates_weighed": count
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("record_crate_weight", str(e))
        frappe.response["message"] = {"error": str(e)}
