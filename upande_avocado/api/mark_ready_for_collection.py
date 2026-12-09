"""Ported from Server Script 'avocado.mark_ready_for_collection' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def mark_ready_for_collection():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        block = str(data.get("block") or "").strip()
        team_number = str(data.get("team_id") or "").strip()
        if not block or not team_number:
            frappe.response["message"] = {"error": "block and team_id are required", "got_block": block, "got_team": team_number}
        else:
            today = str(frappe.utils.today())
            team_doc = frappe.db.get_value("Harvest Team", {"team_number": team_number}, "name")
            filters = {
                "block_ref": block,
                "status": ["in", ["Filling", "Full"]],
                "creation": [">=", today],
            }
            if team_doc:
                filters["team_id"] = team_doc
            crates = frappe.get_all("Crate Allocation", filters=filters, pluck="name")
            for c in crates:
                frappe.db.set_value("Crate Allocation", c, "status", "Ready for Collection")
            # Diagnostic counts so the client can tell when 0 crates were affected
            # (most common cause: block_ref or team_id mismatch).
            all_today = frappe.db.count("Crate Allocation", {"creation": [">=", today], "status": ["in", ["Filling", "Full"]]})
            block_today = frappe.db.count("Crate Allocation", {"creation": [">=", today], "status": ["in", ["Filling", "Full"]], "block_ref": block})
            frappe.db.commit()
            frappe.response["message"] = {
                "team_id": team_doc,
                "team_number": team_number,
                "resolved_team": team_doc,
                "block": block,
                "crate_count": len(crates),
                "crates_marked": crates,
                "diag_all_filling_today": all_today,
                "diag_block_filling_today": block_today,
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("mark_ready_for_collection", str(e))
        frappe.response["message"] = {"error": str(e)}
