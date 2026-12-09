"""Ported from Server Script 'avocado.get_active_batch' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def get_active_batch():
    try:
        lines = frappe.get_all(
            "Packing Line",
            filters={"status": "Active"},
            fields=["name", "line_name", "current_grn", "current_size", "assigned_at", "assigned_by"],
            order_by="assigned_at desc"
        )
        active_grn = None
        recent_line = None
        for l in lines:
            if l.current_grn:
                active_grn = l.current_grn
                recent_line = l
                break
        if not active_grn:
            frappe.response["message"] = None
        else:
            grn_doc = frappe.db.get_value(
                "Goods Receipt Note",
                {"grn_number": active_grn},
                ["name", "grn_number", "batch_id", "consolidated_delivery_note", "farm", "block", "received_at", "status"],
                as_dict=True
            )
            is_consolidated = bool(grn_doc and grn_doc.consolidated_delivery_note)
            primary_batch = frappe.db.get_value(
                "Harvest Delivery Note",
                {"grn_number": active_grn},
                ["name", "batch_id", "delivery_note", "farm_code", "block", "team_id", "status", "grn_number", "total_incoming_kg", "total_reject_kg", "export_kg"],
                as_dict=True
            )
            if not primary_batch:
                frappe.response["message"] = None
            else:
                assigned = frappe.get_all(
                    "Packing Line",
                    filters={"current_grn": active_grn, "status": "Active"},
                    fields=["name", "line_name", "current_size"]
                )
                all_batches = frappe.get_all(
                    "Harvest Delivery Note",
                    filters={"grn_number": active_grn},
                    fields=["name", "batch_id", "delivery_note", "block", "team_id", "total_incoming_kg", "total_reject_kg", "export_kg"]
                )
                delivered_total = 0.0
                rejects_total = 0.0
                exports_total = 0.0
                batch_summaries = []
                for ab in all_batches:
                    d = float(ab.total_incoming_kg or 0)
                    r = float(ab.total_reject_kg or 0)
                    e = float(ab.export_kg or 0)
                    delivered_total = delivered_total + d
                    rejects_total = rejects_total + r
                    exports_total = exports_total + e
                    batch_summaries.append({
                        "batch_id": ab.name,
                        "batch_display_id": ab.batch_id,
                        "delivery_note": ab.delivery_note,
                        "block": ab.block,
                        "team": ab.team_id,
                        "delivered_kg": round(d, 2),
                        "rejects_kg": round(r, 2),
                        "exports_kg": round(e, 2)
                    })
                cdn_data = None
                aggregate_blocks = {}
                if is_consolidated:
                    cdn = frappe.get_doc("Avocado Consolidated Delivery Note", grn_doc.consolidated_delivery_note)
                    cdn_items = []
                    for it in (cdn.delivery_notes or []):
                        cdn_items.append({
                            "delivery_note": it.delivery_note,
                            "batch_id": it.harvest_delivery_note,
                            "crate_count": int(it.crate_count or 0),
                            "primary_block": it.primary_block
                        })
                    cdn_data = {
                        "name": cdn.name,
                        "total_crates": int(cdn.total_crates or 0),
                        "total_blocks": int(cdn.total_blocks or 0),
                        "total_dns": int(cdn.total_dns or 0),
                        "delivery_notes": cdn_items
                    }
                for ab in all_batches:
                    allocs = frappe.get_all("Crate Allocation", filters={"batch_id_ref": ab.name}, fields=["block_ref"])
                    for a in allocs:
                        bk = a.block_ref or "(unknown)"
                        aggregate_blocks[bk] = aggregate_blocks.get(bk, 0) + 1
                blocks_breakdown = []
                for bk, c in aggregate_blocks.items():
                    blocks_breakdown.append({"block": bk, "crate_count": c})
                blocks_breakdown = sorted(blocks_breakdown, key=lambda r: -r["crate_count"])
                frappe.response["message"] = {
                    "batch_id": primary_batch.name,
                    "batch_display_id": primary_batch.batch_id,
                    "grn": active_grn,
                    "is_consolidated": is_consolidated,
                    "consolidated_delivery_note": grn_doc.consolidated_delivery_note if grn_doc else None,
                    "cdn": cdn_data,
                    "delivery_note": primary_batch.delivery_note,
                    "farm_code": primary_batch.farm_code,
                    "block": primary_batch.block,
                    "team": primary_batch.team_id,
                    "status": primary_batch.status,
                    "batches": batch_summaries,
                    "batch_count": len(all_batches),
                    "blocks_breakdown": blocks_breakdown,
                    "distinct_blocks": len(aggregate_blocks),
                    "delivered_kg": round(delivered_total, 2),
                    "rejects_kg": round(rejects_total, 2),
                    "exports_kg": round(exports_total, 2),
                    "activated_at": str(recent_line.assigned_at) if recent_line and recent_line.assigned_at else "",
                    "activated_by": recent_line.assigned_by if recent_line else "",
                    "assigned_lines": assigned
                }
    except Exception as e:
        frappe.log_error("get_active_batch", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
