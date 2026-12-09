"""Ported from Server Script 'avocado.mint_batch_boxes' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def mint_batch_boxes():
    try:
        data = frappe.request.get_json() or {}
        batch_id = (data.get("batch_id") or "").strip()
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
                frappe.response["message"] = {"error": "This batch has no GRN yet."}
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
                incoming_kg = actual_kg if actual_kg > 0 else float(crate_count) * avg_kg
                export_kg = incoming_kg * (100.0 - reject_pct) / 100.0

                all_ids = []
                breakdown = []
                for s in sizes:
                    bw = float(s.box_weight_kg or 0)
                    ap = float(s.allocation_pct or 0)
                    if bw <= 0 or ap <= 0:
                        continue
                    box_kg = export_kg * ap / 100.0
                    count = int(box_kg / bw) + (1 if box_kg % bw > 0 else 0)
                    if count <= 0:
                        continue
                    if bw == int(bw):
                        prefix = "BOX-" + str(int(bw))
                    else:
                        prefix = "BOX-" + str(bw).replace(".", "_")
                    like_pattern = prefix + "-%"
                    last = frappe.db.sql(
                        "SELECT serial_no FROM `tabBox` WHERE box_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
                        like_pattern, as_dict=True,
                    )
                    next_no = 1
                    if last and last[0].serial_no:
                        next_no = int(last[0].serial_no) + 1
                    ids = []
                    for i in range(count):
                        seq = next_no + i
                        box_id = prefix + "-" + str(seq).zfill(5)
                        doc = frappe.new_doc("Box")
                        doc.box_id = box_id
                        doc.serial_no = seq
                        doc.box_weight_kg = bw
                        doc.status = "Available"
                        doc.harvest_delivery_note = batch_id
                        doc.grn_number = grn
                        doc.insert(ignore_permissions=True)
                        ids.append(box_id)
                    all_ids.extend(ids)
                    breakdown.append({
                        "label": s.label, "box_weight_kg": bw, "count": count,
                        "first": ids[0] if ids else None, "last": ids[-1] if ids else None,
                    })
                frappe.db.commit()
                frappe.response["message"] = {
                    "ok": True, "grn": grn, "total_stickers": len(all_ids),
                    "box_ids": all_ids, "breakdown": breakdown,
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("mint_batch_boxes", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
