"""Ported from Server Script 'avocado.preview_next_sticker_id' (v15 kaitet-group, modified 2026-08-31)."""

import frappe

from upande_avocado.stock.settings import get_settings


@frappe.whitelist()
def preview_next_sticker_id():
    try:
        args = frappe.form_dict
        sticker_type = (args.get("sticker_type") or "").strip().lower()
        farm = (args.get("farm") or "").strip()
        cold_room = (args.get("cold_room") or "").strip()
        prefix = (args.get("prefix") or "").strip()

        pre = get_settings().prefixes
        tables = {
            "crate": {"table": "tabCrate", "idf": "crate_id", "pad": pre["crate"][1], "default_prefix": pre["crate"][0]},
            "bay": {"table": "tabBay", "idf": "bay_id", "pad": pre["bay"][1], "default_prefix": pre["bay"][0]},
            "pallet": {"table": "tabPallet Record", "idf": "pallet_id", "pad": pre["pallet"][1], "default_prefix": pre["pallet"][0]},
        }
        if sticker_type not in tables:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "sticker_type must be crate, bay or pallet"}
        else:
            t = tables[sticker_type]
            if not prefix:
                if sticker_type == "crate" and farm:
                    abbr = frappe.db.get_value("Farm", farm, "abbreviation") or farm
                    prefix = str(abbr).upper() + "-" + t["default_prefix"]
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
