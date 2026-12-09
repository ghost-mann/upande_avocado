"""Ported from Server Script 'avocado.get_harvesting_state' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import get_all_if_exists


@frappe.whitelist()
def get_harvesting_state():
    try:
        data = frappe.request.get_json() or {}
        block = str(data.get("block") or "").strip()
        if not block:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "block is required"}
        else:
            today = str(frappe.utils.today())
            crates = frappe.get_all(
                "Crate Allocation",
                filters={"block_ref": block, "creation": [">=", today]},
                fields=["crate_id", "harvestor", "status", "allocated_at"],
                order_by="allocated_at asc"
            )
            total = len(crates)
            filling = len([c for c in crates if c.status == "Filling"])
            full = len([c for c in crates if c.status == "Full"])
            in_transit = len([c for c in crates if c.status == "In Transit"])
            emp_names = {}
            for c in crates:
                if c.harvestor and c.harvestor not in emp_names:
                    resolved = frappe.db.get_value("Employee", c.harvestor, "employee_name")
                    emp_names[c.harvestor] = resolved or c.harvestor
            by_harvestor_map = {}
            for c in crates:
                h = c.harvestor or "unknown"
                if h not in by_harvestor_map:
                    by_harvestor_map[h] = {"total": 0, "filling": 0, "full": 0, "in_transit": 0}
                by_harvestor_map[h]["total"] = by_harvestor_map[h]["total"] + 1
                if c.status == "Filling":
                    by_harvestor_map[h]["filling"] = by_harvestor_map[h]["filling"] + 1
                elif c.status == "Full":
                    by_harvestor_map[h]["full"] = by_harvestor_map[h]["full"] + 1
                elif c.status == "In Transit":
                    by_harvestor_map[h]["in_transit"] = by_harvestor_map[h]["in_transit"] + 1
            by_harvestor = []
            for emp_code, counts in by_harvestor_map.items():
                by_harvestor.append({
                    "employee_code": emp_code,
                    "name": emp_names.get(emp_code, emp_code),
                    "total": counts["total"],
                    "filling": counts["filling"],
                    "full": counts["full"],
                    "in_transit": counts["in_transit"]
                })
            by_harvestor_sorted = sorted(by_harvestor, key=lambda r: (-r["total"], r["name"]))
            not_collected = []
            for c in crates:
                if c.status in ("Filling", "Full"):
                    not_collected.append({
                        "crate_id": c.crate_id,
                        "harvestor": c.harvestor or "",
                        "harvestor_name": emp_names.get(c.harvestor, c.harvestor or ""),
                        "status": c.status,
                        "allocated_at": str(c.allocated_at) if c.allocated_at else None
                    })
            batches = get_all_if_exists(
                "Harvest Batch",
                filters={"block": block, "creation": [">=", today]},
                fields=["name", "batch_id", "delivery_note", "status", "team_id", "creation"],
                order_by="creation desc"
            )
            batch_list = []
            for b in batches:
                batch_list.append({
                    "batch_id": b.batch_id,
                    "delivery_note": b.delivery_note,
                    "status": b.status,
                    "team_id": b.team_id,
                    "creation": str(b.creation)
                })
            frappe.response["message"] = {
                "totals": {
                    "total": total,
                    "filling": filling,
                    "full": full,
                    "in_transit": in_transit,
                    "batches": len(batches),
                    "not_collected": len(not_collected)
                },
                "by_harvestor": by_harvestor_sorted,
                "batches": batch_list,
                "not_collected": not_collected
            }
    except Exception as e:
        frappe.log_error("get_harvesting_state", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
