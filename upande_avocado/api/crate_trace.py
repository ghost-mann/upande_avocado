"""Ported from Server Script 'avocado.crate_trace' (v15 kaitet-group, modified 2026-05-18)."""

import frappe


@frappe.whitelist()
def crate_trace():
    try:
        args = frappe.local.form_dict or {}
        target_date = args.get("date")
        if not target_date:
            target_date = str(frappe.utils.nowdate())

        rows = frappe.db.sql("""
            SELECT
                ca.name AS allocation_name,
                ca.crate_id,
                ca.team_id,
                ca.harvestor,
                ca.block_ref,
                ca.batch_id_ref,
                ca.status AS alloc_status,
                ca.allocated_at,
                ca.truck,
                ca.truck_load,
                ca.loaded_by,
                ca.released_by,
                ca.released_at,
                ca.modified AS row_modified,
                ca.creation AS row_created,
                c.farm AS farm,
                c.status AS crate_status,
                ir.received_at AS batch_received_at,
                ir.received_by AS batch_received_by,
                ir.grn_number AS grn,
                ir.crate_count_dn AS batch_received_crates
            FROM `tabCrate Allocation` ca
            LEFT JOIN `tabCrate` c ON c.crate_id = ca.crate_id
            LEFT JOIN `tabIntake Receipt` ir ON ir.batch_id = ca.batch_id_ref
            WHERE DATE(ca.allocated_at) = %s OR DATE(ca.creation) = %s
            ORDER BY ca.batch_id_ref, ca.crate_id, ca.allocated_at
        """, (target_date, target_date), as_dict=True)

        scan_count = {}
        for r in rows:
            scan_count[r.crate_id] = scan_count.get(r.crate_id, 0) + 1

        by_batch = {}
        for r in rows:
            b = r.batch_id_ref or "(no batch)"
            if b not in by_batch:
                by_batch[b] = {"harvested": 0, "collected": 0, "received": 0, "returned": 0,
                               "received_count_recorded": r.batch_received_crates or 0,
                               "grn": r.grn or ""}
            by_batch[b]["harvested"] = by_batch[b]["harvested"] + 1
            if r.truck:
                by_batch[b]["collected"] = by_batch[b]["collected"] + 1
            if r.batch_received_at:
                by_batch[b]["received"] = by_batch[b]["received"] + 1
            if r.released_at:
                by_batch[b]["returned"] = by_batch[b]["returned"] + 1

        out = []
        for r in rows:
            collected_at = str(r.row_modified) if r.truck and r.row_modified else None
            out.append({
                "crate_id": r.crate_id,
                "farm": r.farm,
                "block": r.block_ref,
                "team": r.team_id,
                "harvestor": r.harvestor,
                "batch_id": r.batch_id_ref,
                "harvested_at": str(r.allocated_at) if r.allocated_at else None,
                "collected_at": collected_at,
                "vehicle": r.truck,
                "loaded_by": r.loaded_by,
                "grn": r.grn,
                "received_at": str(r.batch_received_at) if r.batch_received_at else None,
                "received_by": r.batch_received_by,
                "released_at": str(r.released_at) if r.released_at else None,
                "released_by": r.released_by,
                "alloc_status": r.alloc_status,
                "scan_count_today": scan_count.get(r.crate_id, 0),
            })

        batch_summary = []
        for b, s in by_batch.items():
            batch_summary.append({
                "batch_id": b,
                "grn": s["grn"],
                "harvested": s["harvested"],
                "collected": s["collected"],
                "received_count_recorded": s["received_count_recorded"],
                "returned": s["returned"],
                "gap_field_left_behind": s["harvested"] - s["collected"],
                "gap_recorded_vs_collected": (s["received_count_recorded"] or 0) - s["collected"],
            })

        frappe.response["message"] = {
            "date": target_date,
            "batches": batch_summary,
            "rows": out,
        }
    except Exception as e:
        frappe.log_error("crate_trace", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
