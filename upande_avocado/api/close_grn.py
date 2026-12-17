"""Supervisor 'Close GRN': posts rejects and shrinkage/gain, then closes the GRN."""

import frappe

from upande_avocado.api._compat import payload
from upande_avocado.stock.grn_close import close_grn as _close


@frappe.whitelist()
def close_grn():
    try:
        grn = str(payload().get("grn") or "").strip()
        if not grn or not frappe.db.exists("Goods Receipt Note", grn):
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "A valid grn is required"}
            return
        result = _close(grn)
        frappe.db.commit()
        frappe.response["message"] = dict(result, status="Closed")
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("close_grn", frappe.get_traceback())
        frappe.response.http_status_code = 417
        frappe.response["message"] = {"error": str(e)}
