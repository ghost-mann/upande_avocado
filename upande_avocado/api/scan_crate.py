"""Ported from Server Script 'avocado.scan_crate' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def scan_crate():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_id = str(data.get("crate_id") or "").strip()
        team_number = str(data.get("team_id") or "").strip()
        block = str(data.get("block") or "").strip()
        if not crate_id or not team_number:
            frappe.response["message"] = {"error": "crate_id and team_id are required"}
        else:
            team_doc = frappe.db.get_value("Harvest Team", {"team_number": team_number}, "name")
            if not team_doc:
                frappe.response["message"] = {"error": "Team " + team_number + " not found"}
            else:
                crate = frappe.db.get_value("Crate", crate_id, ["name", "status"], as_dict=True)
                if not crate:
                    frappe.response["message"] = {"error": "Crate '" + crate_id + "' not in registry"}
                elif crate.status and crate.status != "Active":
                    frappe.response["message"] = {"error": "Crate is " + str(crate.status), "crate_status": crate.status}
                else:
                    # Cycle-aware: only block if there's an OPEN allocation for this crate.
                    # Same-day reuse is fine — the previous cycle's row stays as history.
                    in_use = frappe.db.get_value(
                        "Crate Allocation",
                        {"crate_id": crate_id, "status": ["in", ["Filling", "Full", "Ready for Collection", "Released", "In Transit"]]},
                        ["name", "status"],
                        as_dict=True
                    )
                    if in_use:
                        frappe.response["message"] = {"error": "Crate is currently in use (" + str(in_use.status) + ")", "in_use": True}
                    else:
                        doc = frappe.new_doc("Crate Allocation")
                        doc.crate_id = crate_id
                        doc.team_id = team_doc
                        doc.status = "Filling"
                        doc.allocated_at = frappe.utils.now_datetime()
                        if block:
                            doc.block_ref = block
                        doc.insert(ignore_permissions=True)
                        frappe.db.commit()
                        frappe.response["message"] = {
                            "crate_id": crate_id,
                            "status": "Filling",
                            "team_id": team_doc,
                            "allocation": doc.name
                        }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("scan_crate", str(e))
        frappe.response["message"] = {"error": str(e)}
