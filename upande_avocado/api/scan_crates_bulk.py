"""Ported from Server Script 'avocado.scan_crates_bulk' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def scan_crates_bulk():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_ids = data.get("crate_ids") or []
        team_number = str(data.get("team_id") or "").strip()
        block = str(data.get("block") or "").strip()
        if not crate_ids or not team_number:
            frappe.response["message"] = {"error": "crate_ids and team_id are required"}
        else:
            team_doc = frappe.db.get_value("Harvest Team", {"team_number": team_number}, "name")
            if not team_doc:
                frappe.response["message"] = {"error": "Team " + team_number + " not found"}
            else:
                results = []
                ok_count = 0
                fail_count = 0
                seen = {}
                for raw in crate_ids:
                    crate_id = str(raw or "").strip()
                    row = {"crate_id": crate_id, "ok": False, "error": None}
                    if not crate_id:
                        row["error"] = "Empty crate id"
                    elif crate_id in seen:
                        row["error"] = "Duplicate in this batch"
                    else:
                        seen[crate_id] = True
                        crate = frappe.db.get_value("Crate", crate_id, ["name", "status"], as_dict=True)
                        if not crate:
                            row["error"] = "Not in registry"
                        elif crate.status and crate.status != "Active":
                            row["error"] = "Crate is " + str(crate.status)
                        else:
                            # Cycle-aware: only block if there's an OPEN allocation right now.
                            # Same-day reuse is permitted; previous cycle's row stays as history.
                            in_use = frappe.db.get_value(
                                "Crate Allocation",
                                {"crate_id": crate_id, "status": ["in", ["Filling", "Full", "Ready for Collection", "Released", "In Transit"]]},
                                "name"
                            )
                            if in_use:
                                row["error"] = "In use elsewhere"
                            else:
                                doc = frappe.new_doc("Crate Allocation")
                                doc.crate_id = crate_id
                                doc.team_id = team_doc
                                doc.status = "Filling"
                                doc.allocated_at = frappe.utils.now_datetime()
                                if block:
                                    doc.block_ref = block
                                doc.insert(ignore_permissions=True)
                                row["ok"] = True
                                row["allocation"] = doc.name
                    if row["ok"]:
                        ok_count = ok_count + 1
                    else:
                        fail_count = fail_count + 1
                    results.append(row)
                frappe.db.commit()
                frappe.response["message"] = {
                    "results": results,
                    "ok_count": ok_count,
                    "fail_count": fail_count,
                    "team_id": team_doc
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("scan_crates_bulk", str(e))
        frappe.response["message"] = {"error": str(e)}
