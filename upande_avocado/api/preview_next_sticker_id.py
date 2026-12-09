"""Ported from Server Script 'avocado.preview_next_sticker_id' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def preview_next_sticker_id():
    try:
        args = frappe.form_dict
        sticker_type = (args.get("sticker_type") or "").strip().lower()
        farm = (args.get("farm") or "").strip()
        cold_room = (args.get("cold_room") or "").strip()
        prefix = (args.get("prefix") or "").strip()

        tables = {
            "crate": {"table": "tabCrate", "idf": "crate_id", "pad": 5, "default_prefix": "CR"},
            "bay": {"table": "tabBay", "idf": "bay_id", "pad": 4, "default_prefix": "BAY"},
            "pallet": {"table": "tabPallet Record", "idf": "pallet_id", "pad": 5, "default_prefix": "PAL"},
        }
        if sticker_type not in tables:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "sticker_type must be crate, bay or pallet"}
        else:
            t = tables[sticker_type]
            if not prefix:
                if sticker_type == "crate" and farm:
                    abbr = frappe.db.get_value("Farm", farm, "abbreviation") or farm
                    prefix = str(abbr).upper() + "-CR"
                else:
                    prefix = t["default_prefix"]
            prefix = prefix.strip().upper()

            like_pattern = prefix + "-%"
            last = frappe.db.sql(
                "SELECT `" + t["idf"] + "` AS last_id, serial_no FROM `" + t["table"] + "` "
                "WHERE `" + t["idf"] + "` LIKE %s ORDER BY serial_no DESC LIMIT 1",
                like_pattern,
                as_dict=True,
            )
            next_num = 1
            if last and last[0].serial_no:
                next_num = int(last[0].serial_no) + 1
            next_id = prefix + "-" + str(next_num).zfill(t["pad"])
            frappe.response["message"] = {
                "prefix": prefix,
                "next_id": next_id,
                "next_serial": next_num,
                "existing_count": int(last[0].serial_no) if last else 0,
            }
    except Exception as e:
        frappe.log_error("preview_next_sticker_id", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
