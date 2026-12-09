"""Ported from Server Script 'avocado.get_batch_sticker_plan' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def get_batch_sticker_plan():
    try:
        args = frappe.form_dict
        batch_id = (args.get("batch_id") or "").strip()
        if not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "batch_id is required"}
        elif not frappe.db.exists("Harvest Delivery Note", batch_id):
            frappe.response.http_status_code = 404
            frappe.response["message"] = {"error": "Batch not found"}
        else:
            hdn = frappe.db.get_value(
                "Harvest Delivery Note", batch_id,
                ["grn_number", "total_incoming_kg"], as_dict=True,
            )
            grn = (hdn.grn_number or "").strip()
            if not grn:
                frappe.response.http_status_code = 400
                frappe.response["message"] = {"error": "This batch has no GRN yet. Receive the batch first."}
            else:
                crate_count = frappe.db.count("Crate Allocation", {"batch_id_ref": batch_id})
                settings = frappe.db.get_value(
                    "Sticker Calculation Settings", "Sticker Calculation Settings",
                    ["avg_crate_weight_kg", "reject_pct"], as_dict=True,
                ) or {}
                avg_kg = float(settings.get("avg_crate_weight_kg") or 18)
                reject_pct = float(settings.get("reject_pct") or 20)
                sizes = frappe.db.sql(
                    """SELECT label, box_weight_kg, allocation_pct
                       FROM `tabSticker Box Allocation`
                       WHERE parent = 'Sticker Calculation Settings'
                       ORDER BY idx""",
                    as_dict=True,
                )
                actual_kg = float(hdn.total_incoming_kg or 0)
                if actual_kg > 0:
                    incoming_kg = actual_kg
                    source = "actual"
                else:
                    incoming_kg = float(crate_count) * avg_kg
                    source = "estimated"
                export_kg = incoming_kg * (100.0 - reject_pct) / 100.0
                plan = []
                total = 0
                for s in sizes:
                    bw = float(s.box_weight_kg or 0)
                    ap = float(s.allocation_pct or 0)
                    if bw <= 0 or ap <= 0:
                        continue
                    box_kg = export_kg * ap / 100.0
                    count = int(box_kg / bw) + (1 if box_kg % bw > 0 else 0)
                    if count <= 0:
                        continue
                    plan.append({
                        "label": s.label or (str(bw) + "kg Box"),
                        "box_weight_kg": bw, "allocation_pct": ap,
                        "box_kg": box_kg, "count": count,
                    })
                    total += count
                frappe.response["message"] = {
                    "grn": grn, "crate_count": crate_count, "incoming_kg": incoming_kg,
                    "source": source, "reject_pct": reject_pct, "export_kg": export_kg,
                    "plan": plan, "total_stickers": total,
                }
    except Exception as e:
        frappe.log_error("get_batch_sticker_plan", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
