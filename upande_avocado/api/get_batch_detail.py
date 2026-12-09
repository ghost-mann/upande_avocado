"""Ported from Server Script 'avocado.get_batch_detail' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import get_all_if_exists


@frappe.whitelist()
def get_batch_detail():
    try:
        data = frappe.request.get_json() or {}
        batch_id = str(data.get("batch_id") or "").strip()
        if not batch_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"error": "batch_id is required"}
        else:
            batch = frappe.db.get_value(
                "Harvest Batch",
                batch_id,
                ["name", "batch_id", "farm_code", "block", "section", "team_id",
                 "delivery_note", "grn_number", "status",
                 "total_incoming_kg", "total_reject_kg", "export_kg", "session_id"],
                as_dict=True
            )
            if not batch:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"error": "Batch not found"}
            else:
                load = frappe.db.get_value(
                    "Field Loading Record",
                    {"batch_id": batch_id},
                    ["name", "crate_count", "departed_at", "supervisor", "truck", "status"],
                    as_dict=True
                )
                grn = frappe.db.get_value(
                    "Goods Receipt Note",
                    {"batch_id": batch_id},
                    ["name", "grn_number", "received_at", "received_by", "crate_count", "vehicle"],
                    as_dict=True
                )
                transit_minutes = 0
                if load and grn and load.departed_at and grn.received_at:
                    diff = grn.received_at - load.departed_at
                    transit_minutes = int(diff.total_seconds() / 60)
                truck_info = None
                if load and load.truck:
                    truck_info = frappe.db.get_value("Vehicle", load.truck, ["license_plate", "driver_name"], as_dict=True)
                supervisor_name = ""
                if load and load.supervisor:
                    supervisor_name = frappe.db.get_value("Employee", load.supervisor, "employee_name") or load.supervisor
                weight_records = frappe.get_all(
                    "Weight Record",
                    filters={"batch_id": batch_id},
                    fields=["record_type", "weight_kg", "reference_id", "recorded_at", "line"],
                    order_by="recorded_at asc"
                )
                incoming_records = [w for w in weight_records if w.record_type == "Incoming"]
                reject_records = [w for w in weight_records if w.record_type == "Reject"]
                pallet_weight_records = [w for w in weight_records if w.record_type == "Pallet"]
                delivered_kg = float(batch.total_incoming_kg or 0)
                rejects_kg = float(batch.total_reject_kg or 0)
                exports_kg = float(batch.export_kg or 0)
                variance_kg = delivered_kg - (exports_kg + rejects_kg)
                balanced = abs(variance_kg) < 10
                pallets = frappe.get_all(
                    "Pallet Record",
                    filters={"batch_id": batch_id},
                    fields=["pallet_id", "size", "box_count", "net_weight_kg", "status", "line_id", "cold_room", "bay", "packed_at", "placed_at"],
                    order_by="packed_at asc"
                )
                size_summary = {}
                for p in pallets:
                    s = p.size or "Unknown"
                    if s not in size_summary:
                        size_summary[s] = {"pallets": 0, "boxes": 0, "kg": 0.0}
                    size_summary[s]["pallets"] += 1
                    size_summary[s]["boxes"] += int(p.box_count or 0)
                    size_summary[s]["kg"] = round(size_summary[s]["kg"] + float(p.net_weight_kg or 0), 2)
                size_rows = [{"size": k, "pallets": v["pallets"], "boxes": v["boxes"], "kg": v["kg"]} for k, v in size_summary.items()]
                qc_inspections = get_all_if_exists(
                    "QC Inspection",
                    filters={"batch_id": batch_id},
                    fields=["name", "crate_id", "fruits_checked", "fruits_ok", "fruits_with_issues", "defect_rate", "total_weight_kg", "submitted_at"],
                    order_by="submitted_at asc"
                )
                qc_issue_rows = []
                if qc_inspections:
                    qci_names = [q.name for q in qc_inspections]
                    for qci in qci_names:
                        issues = frappe.get_all(
                            "QC Issue Entry",
                            filters={"parent": qci},
                            fields=["issue_type", "weight_kg"]
                        )
                        for iss in issues:
                            qc_issue_rows.append({"inspection": qci, "issue_type": iss.issue_type, "weight_kg": float(iss.weight_kg or 0)})
                issue_counts = {}
                for row in qc_issue_rows:
                    it = row["issue_type"] or "Unknown"
                    issue_counts[it] = issue_counts.get(it, 0) + 1
                issue_breakdown = sorted([{"issue_type": k, "count": v} for k, v in issue_counts.items()], key=lambda x: x["count"], reverse=True)
                total_fruits_checked = sum(q.fruits_checked or 0 for q in qc_inspections)
                total_fruits_ok = sum(q.fruits_ok or 0 for q in qc_inspections)
                total_fruits_issues = sum(q.fruits_with_issues or 0 for q in qc_inspections)
                overall_defect_rate = round((total_fruits_issues / total_fruits_checked * 100), 1) if total_fruits_checked > 0 else 0.0
                total_qc_weight = round(sum(float(q.total_weight_kg or 0) for q in qc_inspections), 3)
                invoice = frappe.db.get_value(
                    "Avocado Sales Invoice",
                    {"size": ["in", list(size_summary.keys())]},
                    ["name", "invoice_no", "consignee", "truck", "status", "pallet_count", "total_boxes", "total_weight_kg", "created_at"],
                    as_dict=True
                ) if size_summary else None
                frappe.response["message"] = {
                    "batch": {
                        "name": batch.name,
                        "batch_id": batch.batch_id,
                        "farm_code": batch.farm_code,
                        "block": batch.block,
                        "section": batch.section,
                        "team_id": batch.team_id,
                        "delivery_note": batch.delivery_note,
                        "grn_number": batch.grn_number,
                        "status": batch.status,
                        "session_id": batch.session_id
                    },
                    "harvest": {
                        "crate_count": load.crate_count if load else 0,
                        "departed_at": str(load.departed_at) if load and load.departed_at else None,
                        "supervisor": supervisor_name,
                        "truck": truck_info.license_plate if truck_info else (load.truck if load else ""),
                        "driver": truck_info.driver_name if truck_info else "",
                        "load_status": load.status if load else None
                    },
                    "receiving": {
                        "received_at": str(grn.received_at) if grn and grn.received_at else None,
                        "grn_number": grn.grn_number if grn else None,
                        "crate_count": grn.crate_count if grn else 0,
                        "received_by": grn.received_by if grn else None
                    },
                    "transit_minutes": transit_minutes,
                    "mass_balance": {
                        "delivered_kg": round(delivered_kg, 2),
                        "exports_kg": round(exports_kg, 2),
                        "rejects_kg": round(rejects_kg, 2),
                        "variance_kg": round(variance_kg, 2),
                        "balanced": balanced,
                        "incoming_entries": len(incoming_records),
                        "reject_entries": len(reject_records),
                        "pallet_entries": len(pallet_weight_records)
                    },
                    "packing": {
                        "total_pallets": len(pallets),
                        "total_boxes": sum(int(p.box_count or 0) for p in pallets),
                        "total_kg": round(sum(float(p.net_weight_kg or 0) for p in pallets), 2),
                        "by_size": size_rows,
                        "pallets": [{"pallet_id": p.pallet_id, "size": p.size, "boxes": p.box_count, "kg": float(p.net_weight_kg or 0), "status": p.status, "cold_room": p.cold_room, "bay": p.bay} for p in pallets]
                    },
                    "qc": {
                        "crates_inspected": len(qc_inspections),
                        "fruits_checked": total_fruits_checked,
                        "fruits_ok": total_fruits_ok,
                        "fruits_with_issues": total_fruits_issues,
                        "defect_rate": overall_defect_rate,
                        "total_weight_kg": total_qc_weight,
                        "issue_breakdown": issue_breakdown,
                        "inspections": [{"name": q.name, "crate_id": q.crate_id, "fruits_checked": q.fruits_checked, "fruits_ok": q.fruits_ok, "fruits_with_issues": q.fruits_with_issues, "defect_rate": float(q.defect_rate or 0), "total_weight_kg": float(q.total_weight_kg or 0), "submitted_at": str(q.submitted_at) if q.submitted_at else None} for q in qc_inspections]
                    },
                    "dispatch": {
                        "invoice_no": invoice.invoice_no if invoice else None,
                        "consignee": invoice.consignee if invoice else None,
                        "truck": invoice.truck if invoice else None,
                        "status": invoice.status if invoice else None,
                        "dispatched_at": str(invoice.created_at) if invoice and invoice.created_at else None,
                        "pallet_count": invoice.pallet_count if invoice else 0,
                        "total_boxes": invoice.total_boxes if invoice else 0,
                        "total_weight_kg": float(invoice.total_weight_kg or 0) if invoice else 0
                    }
                }
    except Exception as e:
        frappe.log_error("get_batch_detail", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
