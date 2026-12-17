"""Mass balance for a GRN: delivered (intake weights) vs exports (pallets) + rejects."""

import frappe
from frappe.utils import flt

from upande_avocado.api._compat import payload
from upande_avocado.stock.grn_close import _result, reject_kg
from upande_avocado.stock.intake import grn_hdns, intake_kg


@frappe.whitelist()
def get_mass_balance():
    try:
        grn = str(payload().get("grn") or "").strip()
        if not grn:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "grn is required"}
        elif not frappe.db.exists("Goods Receipt Note", grn):
            frappe.response.http_status_code = 404
            frappe.response["message"] = {"error": "No batch found for this GRN"}
        else:
            hdns = grn_hdns(grn)
            delivered = intake_kg(grn)
            rejects = reject_kg(grn)
            exports = flt(frappe.db.sql(
                "SELECT COALESCE(SUM(net_weight_kg), 0) FROM `tabPallet Record` "
                "WHERE grn_number = %(g)s OR harvest_delivery_note IN %(h)s",
                {"g": grn, "h": tuple(hdns) or ("",)})[0][0], 3)
            variance = delivered - (exports + rejects)
            closed = frappe.db.get_value("Goods Receipt Note", grn, "status") == "Closed"
            frappe.response["message"] = {
                "grn": grn,
                "batch_id": hdns[0] if hdns else None,
                "delivered_kg": round(delivered, 2),
                "exports_kg": round(exports, 2),
                "rejects_kg": round(rejects, 2),
                "variance_kg": round(variance, 2),
                "balanced": abs(variance) < 10,
                "formula": "Delivered - (Exports + Rejects) = Variance",
                "stock": _result(grn) if closed else None,
            }
    except Exception as e:
        frappe.log_error("get_mass_balance", frappe.get_traceback())
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
