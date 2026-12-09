"""Ported from Server Script 'avocado.get_pending_collections_by_block' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_pending_collections_by_block():
    try:
        today = str(frappe.utils.today())
        rows = frappe.db.sql(
            """SELECT block_ref, COUNT(*) AS crate_count, MIN(allocated_at) AS oldest_at
               FROM `tabCrate Allocation`
               WHERE status = 'Ready for Collection'
                 AND creation >= %s
                 AND block_ref IS NOT NULL
                 AND block_ref != ''
               GROUP BY block_ref
               ORDER BY crate_count DESC""",
            (today,),
            as_dict=True
        )
        blocks = []
        total = 0
        for r in rows:
            c = int(r.get("crate_count") or 0)
            total = total + c
            blocks.append({
                "block": r.get("block_ref"),
                "count": c,
                "oldest_at": str(r.get("oldest_at")) if r.get("oldest_at") else None
            })
        frappe.response["message"] = {"blocks": blocks, "total": total}
    except Exception as e:
        frappe.log_error("get_pending_collections_by_block", str(e))
        frappe.response["message"] = {"error": str(e)}
