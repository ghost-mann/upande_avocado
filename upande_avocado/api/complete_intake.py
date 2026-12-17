"""Post (or correct) the intake Stock Entry for a GRN from its Incoming weights."""

import frappe

from upande_avocado.api._compat import payload
from upande_avocado.stock.intake import intake_kg, post_intake_receipt


@frappe.whitelist()
def complete_intake():
    try:
        grn = str(payload().get("grn") or "").strip()
        if not grn or not frappe.db.exists("Goods Receipt Note", grn):
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "A valid grn is required"}
            return
        se = post_intake_receipt(grn)
        frappe.db.commit()
        frappe.response["message"] = {"grn": grn, "stock_entry": se, "intake_kg": intake_kg(grn)}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("complete_intake", frappe.get_traceback())
        frappe.response.http_status_code = 417
        frappe.response["message"] = {"error": str(e)}
