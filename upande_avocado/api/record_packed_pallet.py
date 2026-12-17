"""Ported from Server Script 'avocado.record_packed_pallet' (v15 kaitet-group, modified 2026-05-17)."""

import frappe

from upande_avocado.api._compat import payload

from upande_avocado.stock.packing import post_pallet


@frappe.whitelist()
def record_packed_pallet():
    try:
        data = payload()
        pallet_id = str(data.get("pallet_id") or "").strip()
        size = str(data.get("size") or "").strip()
        box_count = int(data.get("box_count") or 0)
        weight_kg = float(data.get("weight_kg") or 0)
        cold_room = str(data.get("cold_room") or "").strip()
        grn = str(data.get("grn") or "").strip()
        batch_id = str(data.get("batch_id") or "").strip()
        packed_by = str(data.get("packed_by") or "").strip()
        carton_type = str(data.get("carton_type") or "").strip().lower()
        if not pallet_id or not size or box_count <= 0 or weight_kg <= 0 or not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "pallet_id, size, box_count, weight_kg and batch_id are required"}
        elif cold_room and not frappe.db.exists("Warehouse", cold_room):
            frappe.response.http_status_code = 404
            frappe.response["message"] = {"error": "Cold room '" + cold_room + "' not found"}
        else:
            now = frappe.utils.now_datetime()
            new_status = "In Storage" if cold_room else "Closed"
            existing = frappe.db.get_value("Pallet Record", {"pallet_id": pallet_id}, "name")
            if existing:
                updates = {
                    "harvest_delivery_note": batch_id,
                    "grn_number": grn,
                    "size": size,
                    "box_count": box_count,
                    "net_weight_kg": weight_kg,
                    "status": new_status,
                    "packed_by": packed_by,
                    "packed_at": now
                }
                if cold_room:
                    updates["cold_room"] = cold_room
                    updates["placed_at"] = now
                if carton_type:
                    updates["carton_type"] = carton_type
                frappe.db.set_value("Pallet Record", existing, updates)
                pallet_name = existing
            else:
                doc = frappe.new_doc("Pallet Record")
                doc.pallet_id = pallet_id
                doc.harvest_delivery_note = batch_id
                doc.grn_number = grn
                doc.size = size
                doc.box_count = box_count
                doc.net_weight_kg = weight_kg
                doc.status = new_status
                doc.packed_by = packed_by
                doc.packed_at = now
                if cold_room:
                    doc.cold_room = cold_room
                    doc.placed_at = now
                if carton_type:
                    doc.carton_type = carton_type
                doc.insert(ignore_permissions=True)
                pallet_name = doc.name
            # Post the pallet's Repack in the same transaction: if stock fails, nothing is saved.
            stock_entry = post_pallet(pallet_name)
            total_rows = frappe.db.sql(
                "SELECT COALESCE(SUM(net_weight_kg),0) FROM `tabPallet Record` WHERE harvest_delivery_note=%s AND status IN ('Closed','In Storage','Dispatched')",
                batch_id
            )
            new_export_total = float((total_rows[0][0] if total_rows else 0) or 0)
            frappe.db.set_value("Harvest Delivery Note", batch_id, "export_kg", round(new_export_total, 3))
            frappe.db.commit()
            frappe.response["message"] = {
                "pallet_id": pallet_id,
                "status": new_status,
                "size": size,
                "weight_kg": weight_kg,
                "cold_room": cold_room,
                "batch_export_kg": round(new_export_total, 3),
                "stock_entry": stock_entry
            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("record_packed_pallet", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
