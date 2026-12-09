"""Ported from Server Script 'avocado.list_assets_for_stickers' (v15 kaitet-group, modified 2026-08-31)."""

import frappe


@frappe.whitelist()
def list_assets_for_stickers():
    try:
        args = frappe.form_dict
        asset_type = (args.get("asset_type") or "").strip().lower()
        q = (args.get("q") or "").strip()
        status = (args.get("status") or "").strip()
        limit = int(args.get("limit") or 500)
        if limit > 1000:
            limit = 1000

        tables = {
            "crate": {"table": "tabCrate", "idf": "crate_id", "extra": ["farm"]},
            "bay": {"table": "tabBay", "idf": "bay_id", "extra": ["cold_room"]},
            "pallet": {"table": "tabPallet Record", "idf": "pallet_id", "extra": ["grower", "cultivar", "net_weight_kg"]},
        }
        if asset_type not in tables:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "asset_type must be one of crate, bay, pallet"}
        else:
            t = tables[asset_type]
            cols = ["name", t["idf"], "status"] + t["extra"]
            col_sql = ", ".join("`" + c + "`" for c in cols)
            conditions = []
            values = []
            if status:
                conditions.append("`status` = %s")
                values.append(status)
            if q:
                conditions.append("`" + t["idf"] + "` LIKE %s")
                values.append("%" + q + "%")
            where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
            rows = frappe.db.sql(
                "SELECT " + col_sql + " FROM `" + t["table"] + "` " + where +
                " ORDER BY `" + t["idf"] + "` DESC LIMIT %s",
                values + [limit],
                as_dict=True,
            )
            frappe.response["message"] = {"rows": rows, "capped": len(rows) >= limit, "idf": t["idf"]}
    except Exception as e:
        frappe.log_error("list_assets_for_stickers", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
