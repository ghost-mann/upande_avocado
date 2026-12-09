"""Ported from Server Script 'avocado.scan_crate_for_collection' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def scan_crate_for_collection():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_id = str(data.get("crate_id") or "").strip()
        if not crate_id:
            frappe.response["message"] = {"error": "crate_id is required"}
        else:
            # Cycle-aware: find the currently open allocation (uncollected, in a
            # collectable status). If found, return it. If not, check whether
            # there's already a collected allocation — that's a true error.
            open_rows = frappe.db.sql(
                """SELECT name, team_id, harvestor, block_ref, status, batch_id_ref
                   FROM `tabCrate Allocation`
                   WHERE crate_id = %s
                     AND IFNULL(batch_id_ref, '') = ''
                     AND status IN ('Filling', 'Full', 'Ready for Collection')
                   ORDER BY creation DESC
                   LIMIT 1""",
                (crate_id,),
                as_dict=True,
            )
            if open_rows:
                alloc = open_rows[0]
            else:
                # No open allocation — check the latest one to give a useful error
                latest = frappe.db.sql(
                    """SELECT name, status, batch_id_ref
                       FROM `tabCrate Allocation`
                       WHERE crate_id = %s
                       ORDER BY creation DESC
                       LIMIT 1""",
                    (crate_id,),
                    as_dict=True,
                )
                if not latest:
                    frappe.response["message"] = {"error": "Crate '" + crate_id + "' has not been scanned in the field yet"}
                else:
                    lst = latest[0]
                    if lst.batch_id_ref:
                        existing = frappe.db.get_value("Harvest Batch", lst.batch_id_ref, ["batch_id", "delivery_note", "status"], as_dict=True)
                        frappe.response["message"] = {
                            "error": "Crate already on batch " + (existing.batch_id if existing else lst.batch_id_ref) + " (" + str(existing.status if existing else lst.status) + ")",
                            "already_collected": True,
                            "delivery_note": existing.delivery_note if existing else None
                        }
                    else:
                        frappe.response["message"] = {
                            "error": "Crate is '" + str(lst.status) + "' — cannot collect",
                            "current_status": lst.status,
                        }
                alloc = None
            if alloc:
                team_number = ""
                team_leader = ""
                team_leader_name = ""
                farm_code = ""
                if alloc.team_id:
                    t = frappe.db.get_value("Harvest Team", alloc.team_id, ["team_number", "team_leader"], as_dict=True)
                    if t:
                        team_number = t.team_number or ""
                        if t.team_leader:
                            emp = frappe.db.get_value("Employee", t.team_leader, ["name", "employee_name"], as_dict=True)
                            if emp:
                                team_leader = emp.name
                                team_leader_name = emp.employee_name
                if alloc.block_ref:
                    farm_code = frappe.db.get_value("Warehouse", alloc.block_ref, "custom_farm") or ""
                frappe.response["message"] = {
                    "crate_id": crate_id,
                    "team": team_number,
                    "team_id": alloc.team_id,
                    "team_leader": team_leader,
                    "team_leader_name": team_leader_name,
                    "block": alloc.block_ref or "",
                    "farm_code": farm_code,
                    "status": alloc.status
                }
    except Exception as e:
        frappe.log_error("scan_crate_for_collection", str(e))
        frappe.response["message"] = {"error": str(e)}
