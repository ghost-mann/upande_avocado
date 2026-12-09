"""Ported from Server Script 'avocado.bulk_create_pallets' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def bulk_create_pallets():
    try:
      data = frappe.request.get_json() or {}
      count = int(data.get("count") or 0)
      prefix = str(data.get("prefix") or "PAL").strip().upper()
      if count <= 0 or count > 2000:
          frappe.response.http_status_code = 400
          frappe.response["message"] = {"error": "count must be between 1 and 2000"}
      else:
          like_pattern = prefix + "-%"
          last = frappe.db.sql(
              "SELECT pallet_id FROM `tabPallet Record` WHERE pallet_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
              like_pattern,
              as_dict=True
          )
          next_num = 1
          if last:
              try:
                  next_num = int(str(last[0].pallet_id).split("-")[-1]) + 1
              except Exception:
                  next_num = 1
          created = []
          for i in range(count):
              seq = next_num + i
              pallet_id = prefix + "-" + str(seq).zfill(5)
              doc = frappe.new_doc("Pallet Record")
              doc.pallet_id = pallet_id
              doc.serial_no = seq
              doc.status = "Available"
              doc.insert(ignore_permissions=True)
              created.append(pallet_id)
          frappe.db.commit()
          frappe.response["message"] = {
              "created": len(created),
              "first": created[0] if created else None,
              "last": created[-1] if created else None,
              "pallet_ids": created
          }
    except Exception as e:
      frappe.db.rollback()
      frappe.log_error("bulk_create_pallets", str(e))
      frappe.response.http_status_code = 500
      frappe.response["message"] = {"error": str(e)}
