"""Ported from Server Script 'avocado.create_invoice' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def create_invoice():
    try:
        data = frappe.request.get_json() or {}
        size = str(data.get("size") or "").strip()
        consignee = str(data.get("consignee") or "").strip()
        truck = str(data.get("truck") or "").strip()
        pallet_count = int(data.get("pallet_count") or 0)
        created_by = str(data.get("created_by") or "").strip()
        if not size or not consignee or not truck or pallet_count <= 0:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "size, consignee, truck and pallet_count > 0 are required"}
        else:
            available = frappe.db.count(
                "Pallet Record",
                {"size": size, "status": "In Storage"}
            )
            if pallet_count > available:
                frappe.response.http_status_code = 400
                frappe.response["message"] = {
                    "error": "Requested " + str(pallet_count) + " pallets but only " + str(available) + " available for size " + size
                }
            else:
                last_inv = frappe.db.get_value(
                    "Avocado Sales Invoice",
                    {},
                    "invoice_no",
                    order_by="creation desc"
                )
                next_num = 1
                if last_inv:
                    last_num = int(str(last_inv).split("-")[-1])
                    next_num = last_num + 1
                invoice_no = "INV-" + str(frappe.utils.now_datetime().year) + "-" + str(next_num).zfill(4)
                totals = frappe.db.sql(
                    "SELECT SUM(box_count) as boxes, SUM(net_weight_kg) as weight FROM `tabPallet Record` WHERE size=%s AND status='In Storage' LIMIT %s",
                    (size, pallet_count),
                    as_dict=True
                )
                total_boxes = 0
                total_weight = 0.0
                if totals:
                    total_boxes = int(totals[0].get("boxes") or 0)
                    total_weight = round(float(totals[0].get("weight") or 0), 2)
                doc = frappe.new_doc("Avocado Sales Invoice")
                doc.invoice_no = invoice_no
                doc.consignee = consignee
                doc.truck = truck
                doc.size = size
                doc.pallet_count = pallet_count
                doc.total_boxes = total_boxes
                doc.total_weight_kg = total_weight
                doc.status = "Draft"
                doc.created_by = created_by
                doc.created_at = frappe.utils.now_datetime()
                doc.insert(ignore_permissions=True)
                frappe.db.commit()
                frappe.response["message"] = {
                    "invoice_id": doc.name,
                    "invoice_no": invoice_no,
                    "consignee": consignee,
                    "size": size,
                    "pallets": pallet_count,
                    "boxes": total_boxes,
                    "weight_kg": total_weight,
                    "status": "Draft"
                }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("create_invoice", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
