"""Ported from Server Script 'avocado.reconcile_stickers' (v15 kaitet-group, modified 2026-09-01)."""

import frappe


@frappe.whitelist()
def reconcile_stickers():
    try:
        args = frappe.form_dict
        asset_type = (args.get("asset_type") or "").strip().lower()
        since = (args.get("since") or "2026-08-31").strip()

        tables = {
            "crate": {"table": "tabCrate", "idf": "crate_id"},
            "bay": {"table": "tabBay", "idf": "bay_id"},
            "pallet": {"table": "tabPallet Record", "idf": "pallet_id"},
        }
        if asset_type not in tables:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "asset_type must be one of crate, bay, pallet"}
        else:
            t = tables[asset_type]
            sticker_type = asset_type.capitalize()

            rows = frappe.db.sql(
                "SELECT `" + t["idf"] + "` AS id, creation FROM `" + t["table"] + "` "
                "WHERE creation >= %s ORDER BY creation ASC",
                (since,),
                as_dict=True,
            )
            total = len(rows)

            log_rows = frappe.db.sql(
                "SELECT created_ids FROM `tabAvocado Stickers` "
                "WHERE sticker_type = %s AND docstatus IN (0, 1)",
                (sticker_type,),
                as_dict=True,
            )
            logged = set()
            for r in log_rows:
                for line in (r.created_ids or "").splitlines():
                    line = line.strip()
                    if line:
                        logged.add(line)

            unlabeled = [r["id"] for r in rows if r["id"] not in logged]

            frappe.response["message"] = {
                "since": since,
                "total": total,
                "logged_count": total - len(unlabeled),
                "unlabeled_count": len(unlabeled),
                "unlabeled_ids": unlabeled[:1000],
                "capped": len(unlabeled) > 1000,
            }
    except Exception as e:
        frappe.log_error("reconcile_stickers", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
