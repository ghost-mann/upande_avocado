"""Ported from Server Script 'avocado.get_qc_dashboard' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import get_all_if_exists


@frappe.whitelist()
def get_qc_dashboard():
    try:
        data = frappe.request.get_json() or {}
        farm = str(data.get("farm") or "").strip()
        period = str(data.get("period") or "today").strip()
        from_date = data.get("from_date")
        to_date = data.get("to_date")
        now = frappe.utils.now_datetime()
        today = now.date()
        if period == "today":
            date_from = str(today)
            date_to = str(today)
        elif period == "yesterday":
            yest = frappe.utils.add_days(today, -1)
            date_from = str(yest)
            date_to = str(yest)
        elif period == "last_7_days":
            date_from = str(frappe.utils.add_days(today, -7))
            date_to = str(today)
        elif period == "this_month":
            date_from = str(today.year) + "-" + str(today.month).zfill(2) + "-01"
            date_to = str(today)
        elif period == "this_year":
            date_from = str(today.year) + "-01-01"
            date_to = str(today)
        elif period == "custom" and from_date and to_date:
            date_from = str(from_date)
            date_to = str(to_date)
        else:
            date_from = str(today)
            date_to = str(today)
        filters = {"submitted_at": [">=", date_from + " 00:00:00"]}
        if farm:
            filters["batch_id"] = ["like", farm + "%"]
        inspections = get_all_if_exists(
            "QC Inspection",
            filters=filters,
            fields=["name", "crate_id", "batch_id", "block", "section", "fruits_checked", "fruits_ok", "fruits_with_issues", "defect_rate", "total_weight_kg", "submitted_at"],
            order_by="submitted_at desc",
            limit=200
        )
        total_fruits_checked = sum(int(i.fruits_checked or 0) for i in inspections)
        total_fruits_ok = sum(int(i.fruits_ok or 0) for i in inspections)
        total_fruits_issues = sum(int(i.fruits_with_issues or 0) for i in inspections)
        overall_defect_rate = round((total_fruits_issues / total_fruits_checked * 100), 1) if total_fruits_checked > 0 else 0.0
        ok_weights = []
        issue_weights = []
        issue_counts = {}
        block_data = {}
        for insp in inspections:
            ok_rows = frappe.get_all(
                "QC OK Fruit Entry",
                filters={"parent": insp.name},
                fields=["weight_kg"]
            )
            for r in ok_rows:
                if r.weight_kg:
                    ok_weights.append(float(r.weight_kg))
            issue_rows = frappe.get_all(
                "QC Issue Entry",
                filters={"parent": insp.name},
                fields=["issue_type", "weight_kg"]
            )
            for r in issue_rows:
                if r.weight_kg:
                    issue_weights.append(float(r.weight_kg))
                it = r.issue_type or "Unknown"
                issue_counts[it] = issue_counts.get(it, 0) + 1
            blk = str(insp.block or "Unknown")
            if blk not in block_data:
                block_data[blk] = {"block": blk, "section": str(insp.section or ""), "fruits_checked": 0, "fruits_with_issues": 0}
            block_data[blk]["fruits_checked"] = block_data[blk]["fruits_checked"] + int(insp.fruits_checked or 0)
            block_data[blk]["fruits_with_issues"] = block_data[blk]["fruits_with_issues"] + int(insp.fruits_with_issues or 0)
        avg_weight_ok_g = round((sum(ok_weights) / len(ok_weights)) * 1000, 1) if ok_weights else 0
        avg_weight_issue_g = round((sum(issue_weights) / len(issue_weights)) * 1000, 1) if issue_weights else 0
        issue_breakdown = sorted(
            [{"issue_type": k, "count": v} for k, v in issue_counts.items()],
            key=lambda x: x["count"], reverse=True
        )
        by_block = []
        for blk, bd in block_data.items():
            fc = bd["fruits_checked"]
            fi = bd["fruits_with_issues"]
            dr = round((fi / fc * 100), 1) if fc > 0 else 0.0
            by_block.append({
                "block": bd["block"],
                "section": bd["section"],
                "fruits_checked": fc,
                "fruits_with_issues": fi,
                "defect_rate": dr
            })
        by_block.sort(key=lambda x: x["defect_rate"], reverse=True)
        crates = [{"name": i.name, "crate_id": i.crate_id, "batch_id": i.batch_id, "block": i.block, "fruits_checked": int(i.fruits_checked or 0), "fruits_ok": int(i.fruits_ok or 0), "fruits_with_issues": int(i.fruits_with_issues or 0), "defect_rate": float(i.defect_rate or 0), "total_weight_kg": float(i.total_weight_kg or 0), "submitted_at": str(i.submitted_at) if i.submitted_at else ""} for i in inspections]
        frappe.response["message"] = {
            "totals": {
                "fruits_checked": total_fruits_checked,
                "fruits_ok": total_fruits_ok,
                "fruits_with_issues": total_fruits_issues,
                "defect_rate": overall_defect_rate,
                "avg_weight_ok_g": avg_weight_ok_g,
                "avg_weight_issue_g": avg_weight_issue_g
            },
            "issue_breakdown": issue_breakdown,
            "by_block": by_block,
            "crates": crates
        }
    except Exception as e:
        frappe.log_error("avocado_get_qc_dashboard", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
