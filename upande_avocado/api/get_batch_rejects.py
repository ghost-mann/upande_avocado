"""Ported from Server Script 'avocado.get_batch_rejects' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_batch_rejects():
    try:
        data = frappe.request.get_json() or {}
        batch_id = str(data.get("batch_id") or "").strip()
        if not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "batch_id is required"}
        else:
            rows = frappe.get_all(
                "Weight Record",
                filters={"batch_id": batch_id, "record_type": "Reject"},
                fields=["name", "reference_id", "weight_kg", "line", "recorded_at"],
                order_by="recorded_at desc"
            )
            total = 0.0
            entries = []
            for r in rows:
                w = float(r.weight_kg or 0)
                total = total + w
                entries.append({
                    "record_id": r.name,
                    "reference_id": r.reference_id,
                    "weight_kg": round(w, 2),
                    "line": r.line,
                    "recorded_at": str(r.recorded_at) if r.recorded_at else ""
                })
            frappe.response["message"] = {
                "batch_id": batch_id,
                "total_kg": round(total, 2),
                "count": len(entries),
                "entries": entries
            }
    except Exception as e:
        frappe.log_error("get_batch_rejects", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
