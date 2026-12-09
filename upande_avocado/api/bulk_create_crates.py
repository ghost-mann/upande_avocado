"""Ported from Server Script 'avocado.bulk_create_crates' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def bulk_create_crates():
    try:
        data = frappe.request.get_json() or {}
        count = int(data.get("count") or 0)
        farm = str(data.get("farm") or "").strip()
        prefix = str(data.get("prefix") or "").strip()
        if count <= 0 or count > 2000:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "count must be between 1 and 2000"}
        else:
            if not prefix:
                if farm:
                    abbr = frappe.db.get_value("Farm", farm, "abbreviation") or farm
                    prefix = str(abbr).upper() + "-CR"
                else:
                    prefix = "CR"
            like_pattern = prefix + "-%"
            last = frappe.db.sql(
                "SELECT crate_id FROM `tabCrate` WHERE crate_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
                like_pattern,
                as_dict=True
            )
            next_num = 1
            if last:
                try:
                    next_num = int(str(last[0].crate_id).split("-")[-1]) + 1
                except Exception:
                    next_num = 1
            created = []
            for i in range(count):
                seq = next_num + i
                crate_id = prefix + "-" + str(seq).zfill(5)
                doc = frappe.new_doc("Crate")
                doc.crate_id = crate_id
                doc.serial_no = seq
                doc.status = "Active"
                if farm:
                    doc.farm = farm
                doc.insert(ignore_permissions=True)
                created.append(crate_id)
            frappe.db.commit()
            frappe.response["message"] = {
                "created": len(created),
                "first": created[0] if created else None,
                "last": created[-1] if created else None,
                "crate_ids": created
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("bulk_create_crates", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
