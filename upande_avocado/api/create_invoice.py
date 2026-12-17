"""Draft a standard Sales Invoice from a dispatch form's Delivery Note.

Replaces the v15 script that wrote the never-used 'Avocado Sales Invoice'.
"""

import frappe

from upande_avocado.api._compat import payload


@frappe.whitelist()
def create_invoice():
    try:
        data = payload()
        form = str(data.get("dispatch_form") or "").strip()
        dn = frappe.db.get_value("Avocado Dispatch Form", form, "delivery_note") if form else None
        if not dn:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {
                "error": "Give dispatch_form of a submitted dispatch form; invoices are made from its Delivery Note"
            }
            return
        existing = frappe.db.get_value(
            "Sales Invoice Item", {"delivery_note": dn, "docstatus": ["<", 2]}, "parent"
        )
        if existing:
            si = frappe.get_doc("Sales Invoice", existing)
        else:
            from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice

            si = make_sales_invoice(dn)
            si.update_stock = 0
            si.flags.ignore_permissions = True
            si.insert()
            frappe.db.commit()
        frappe.response["message"] = {
            "invoice_id": si.name,
            "invoice_no": si.name,
            "consignee": si.customer,
            "delivery_note": dn,
            "cartons": sum(r.qty for r in si.items),
            "grand_total": si.grand_total,
            "currency": si.currency,
            "status": "Draft" if si.docstatus == 0 else "Submitted",
        }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("create_invoice", frappe.get_traceback())
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
