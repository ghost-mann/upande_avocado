"""Ported from Server Script 'upande_avocado.list_pending_delivery_notes' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def list_pending_delivery_notes():
    try:
      flrs = frappe.get_all(
          "Field Collection",
          filters={"status": ["in", ["In Transit", "Received"]]},
          fields=["name", "harvest_delivery_note", "delivery_note", "truck", "crate_count", "departed_at", "status"],
          order_by="departed_at desc"
      )
      out = []
      for f in flrs:
          if not f.harvest_delivery_note:
              continue
          b = frappe.db.get_value("Harvest Delivery Note", f.harvest_delivery_note, ["name", "batch_id", "farm_code", "block",
    "team_id", "grn_number"], as_dict=True)
          if not b:
              continue
          if b.grn_number:
              continue
          allocs = frappe.get_all(
              "Crate Allocation",
              filters={"batch_id_ref": f.harvest_delivery_note},
              fields=["crate_id", "block_ref"]
          )
          block_counts = {}
          for a in allocs:
              bk = a.block_ref or "(unknown)"
              block_counts[bk] = block_counts.get(bk, 0) + 1
          breakdown = []
          for bk, c in sorted(block_counts.items(), key=lambda x: -x[1]):
              breakdown.append({"block": bk, "crate_count": c})
          truck_label = ""
          if f.truck:
              truck_label = frappe.db.get_value("Vehicle", f.truck, "license_plate") or f.truck
          transit_minutes = 0
          if f.departed_at:
              delta = frappe.utils.now_datetime() - frappe.utils.get_datetime(f.departed_at)
              transit_minutes = int(delta.total_seconds() // 60)
          out.append({
              "delivery_note": f.delivery_note,
              "batch_id": b.name,
              "batch_display_id": b.batch_id,
              "farm_code": b.farm_code,
              "primary_block": b.block,
              "team": b.team_id,
              "crate_count": int(f.crate_count or len(allocs) or 0),
              "distinct_blocks": len(block_counts),
              "block_breakdown": breakdown,
              "truck": truck_label,
              "transit_minutes": transit_minutes,
              "departed_at": str(f.departed_at) if f.departed_at else "",
              "status": f.status,
          })
      frappe.response["message"] = out
    except Exception as e:
      frappe.log_error("list_pending_delivery_notes", str(e))
      frappe.response["message"] = {"error": str(e)}
