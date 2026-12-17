import frappe


def get_all_if_exists(doctype, *args, **kwargs):
    """frappe.get_all that returns [] for a doctype this site does not have.

    v15 returned [] for a missing table; v16 raises. A few ported scripts still query
    doctypes that never existed in this app (Harvest Batch, QC Inspection,
    Field Loading Record), so this keeps their v15 behaviour.
    """
    if not frappe.db.exists("DocType", doctype):
        return []
    return frappe.get_all(doctype, *args, **kwargs)


def payload():
    """Request body as a dict: JSON body first, then form_dict (works in tests and for GET)."""
    data = {}
    req = getattr(frappe.local, "request", None)
    if req is not None:
        try:
            data = req.get_json(silent=True) or {}
        except Exception:
            data = {}
    return data or dict(frappe.form_dict or {})


def grn_closed(grn, hdn):
    """The GRN name if the GRN (given, or the HDN's) is Closed, else None."""
    grn = str(grn or "").strip() or (frappe.db.get_value("Harvest Delivery Note", hdn, "grn_number") if hdn else None)
    if grn and frappe.db.get_value("Goods Receipt Note", grn, "status") == "Closed":
        return grn
    return None
