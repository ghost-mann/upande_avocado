"""Ported from Server Script 'avocado.save_sticker_run' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def save_sticker_run():
    try:
        data = frappe.request.get_json() or {}
        sticker_type = (data.get("sticker_type") or "").strip()
        count = int(data.get("count") or 0)
        first_id = data.get("first_id") or ""
        last_id = data.get("last_id") or ""
        created_ids = data.get("created_ids") or ""
        notes = data.get("notes") or ""
        prefix = data.get("prefix") or ""
        farm = data.get("farm") or ""
        cold_room = data.get("cold_room") or ""
        file_docname = data.get("file_docname") or ""

        if sticker_type not in ("Crate", "Pallet", "Bay", "Box"):
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "sticker_type must be Crate, Pallet, Bay or Box"}
        elif count <= 0 or not file_docname:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "count and file_docname are required"}
        else:
            # NOTE: this is a log-only entry (insert, never submit). Avocado
            # Stickers has a live "Before Submit" hook ("Avocado Stickers: mint
            # on submit") that mints real Crate/Bay/Pallet/Box records whenever
            # the doc is submitted. This endpoint's job is only to record a
            # history row + hold the already-generated PDF attachment for
            # already-minted or already-existing IDs, so it must stay a draft
            # (docstatus 0) to avoid triggering that hook and creating
            # duplicate/unintended real inventory.
            doc = frappe.new_doc("Avocado Stickers")
            doc.sticker_type = sticker_type
            doc.count = count
            doc.prefix = prefix
            if farm:
                doc.farm = farm
            if cold_room:
                doc.cold_room = cold_room
            doc.notes = notes
            doc.created_count = count
            doc.first_id = first_id
            doc.last_id = last_id
            doc.created_ids = created_ids
            doc.insert(ignore_permissions=True)

            frappe.db.set_value("File", file_docname, {
                "attached_to_doctype": "Avocado Stickers",
                "attached_to_name": doc.name,
                "is_private": 1,
            })
            frappe.db.commit()

            file_url = frappe.db.get_value("File", file_docname, "file_url")
            frappe.response["message"] = {"ok": True, "name": doc.name, "file_url": file_url}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("save_sticker_run", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
