"""Ported from Server Script 'avocado.mark_dn_arrived' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def mark_dn_arrived():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        dn = str(data.get("delivery_note") or "").strip()
        if not dn:
            frappe.response["message"] = {"error": "delivery_note is required"}
        else:
            flr_name = dn if frappe.db.exists("Field Collection", dn) else (
                frappe.db.get_value("Field Collection", {"delivery_note": dn}, "name")
            )
            if not flr_name:
                frappe.response["message"] = {"error": "Delivery Note '" + dn + "' not found"}
            else:
                flr = frappe.db.get_value(
                    "Field Collection", flr_name,
                    ["name", "status", "harvest_delivery_note"], as_dict=True
                )
                if flr.status == "Received":
                    frappe.response["message"] = {
                        "ok": True, "already": True,
                        "delivery_note": dn,
                        "flr_name": flr.name,
                        "status": flr.status,
                        "batch_id": flr.harvest_delivery_note,
                    }
                else:
                    now = frappe.utils.now_datetime()
                    emp = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
                    frappe.db.set_value("Field Collection", flr.name, {"status": "Received"})
                    if flr.harvest_delivery_note:
                        frappe.db.set_value("Harvest Delivery Note", flr.harvest_delivery_note, {"status": "Received"})
                        allocs = frappe.get_all("Crate Allocation", filters={"batch_id_ref": flr.harvest_delivery_note}, fields=["name"])
                        for a in allocs:
                            frappe.db.set_value("Crate Allocation", a.name, {"status": "Received"})
                    frappe.db.commit()
                    frappe.response["message"] = {
                        "ok": True,
                        "already": False,
                        "delivery_note": dn,
                        "flr_name": flr.name,
                        "status": "Received",
                        "batch_id": flr.harvest_delivery_note,
                        "received_at": str(now),
                        "received_by": emp or frappe.session.user,
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("mark_dn_arrived", str(e))
        frappe.response["message"] = {"error": str(e)}
