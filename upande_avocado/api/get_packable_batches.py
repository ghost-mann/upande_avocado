"""Ported from Server Script 'avocado.get_packable_batches' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_packable_batches():
    try:
      batches = frappe.get_all(
          "Harvest Delivery Note",
          filters={"status": "Received"},
          fields=["name", "batch_id", "delivery_note", "grn_number", "block", "section", "team_id", "total_incoming_kg",
    "export_kg", "farm_code"],
          order_by="modified desc"
      )
      result = []
      for b in batches:
          if not b.grn_number:
              continue
          assigned = frappe.get_all(
              "Packing Line",
              filters={"current_grn": b.grn_number, "status": "Active"},
              fields=["name", "line_name", "current_size", "packed_kg"]
          )
          delivered = float(b.total_incoming_kg or 0)
          exports = float(b.export_kg or 0)
          result.append({
              "batch_id": b.name,
              "batch_display_id": b.batch_id,
              "delivery_note": b.delivery_note,
              "grn": b.grn_number,
              "block": b.block,
              "section": b.section or "",
              "team": b.team_id,
              "farm_code": b.farm_code,
              "delivered_kg": round(delivered, 2),
              "exports_kg": round(exports, 2),
              "remaining_kg": round(max(delivered - exports, 0), 2),
              "assigned_lines": assigned
          })
      frappe.response["message"] = result
    except Exception as e:
      frappe.log_error("get_packable_batches", str(e))
      frappe.response.http_status_code = 500
      frappe.response["message"] = {"error": str(e)}
