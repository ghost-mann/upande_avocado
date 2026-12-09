"""Ported from Server Script 'avocado.get_batch_list' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import get_all_if_exists


@frappe.whitelist()
def get_batch_list():
    try:
        data = frappe.request.get_json() or {}
        farm = str(data.get("farm") or "").strip()
        period = str(data.get("period") or "last_30_days").strip()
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
            date_from = str(today).rsplit("-", 1)[0] + "-01"
            date_to = str(today)
        elif period == "this_year":
            date_from = str(today.year) + "-01-01"
            date_to = str(today)
        elif period == "custom" and from_date and to_date:
            date_from = str(from_date)
            date_to = str(to_date)
        else:
            date_from = str(frappe.utils.add_days(today, -30))
            date_to = str(today)
        filters = {"creation": [">=", date_from + " 00:00:00"]}
        if farm:
            filters["farm_code"] = farm
        batches = get_all_if_exists(
            "Harvest Batch",
            filters=filters,
            fields=["name", "batch_id", "delivery_note", "grn_number", "block", "section", "farm_code", "status", "total_incoming_kg", "export_kg", "total_reject_kg", "creation"],
            order_by="creation desc",
            limit=100
        )
        frappe.response["message"] = batches
    except Exception as e:
        frappe.log_error("get_batch_list", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
