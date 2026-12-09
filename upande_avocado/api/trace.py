"""Ported from Server Script 'avocado.trace' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def trace():
    try:
        data = dict(frappe.form_dict or {})
        raw_id = str(data.get("id") or "").strip()
        if not raw_id:
            frappe.response.http_status_code = 400
            frappe.response["message"] = {"success": False, "error": "id is required"}
        else:
            result = {"success": True, "id": raw_id, "type": None, "crate": None, "pallet": None, "allocations": [], "weights": [], "bay": None, "cold_room": None, "line": None, "batch": None, "events": [], "consolidated": None}

            def build_consolidated(grn_number):
                if not grn_number:
                    return None
                grn_doc = frappe.db.get_value("Goods Receipt Note", {"grn_number": grn_number}, ["name", "consolidated_delivery_note", "received_at"], as_dict=True)
                if not grn_doc or not grn_doc.consolidated_delivery_note:
                    return None
                cdn = frappe.get_doc("Avocado Consolidated Delivery Note", grn_doc.consolidated_delivery_note)
                dn_rows = []
                agg = {}
                total_crates = 0
                for it in (cdn.delivery_notes or []):
                    bb = {}
                    if it.batch_id:
                        allocs = frappe.get_all("Crate Allocation", filters={"batch_id_ref": it.batch_id}, fields=["block_ref"])
                        for a in allocs:
                            bk = a.block_ref or "(unknown)"
                            bb[bk] = bb.get(bk, 0) + 1
                            agg[bk] = agg.get(bk, 0) + 1
                    bb_list = []
                    for k, v in bb.items():
                        bb_list.append({"block": k, "crate_count": int(v)})
                    bb_list = sorted(bb_list, key=lambda r: -r["crate_count"])
                    cnt = int(it.crate_count or 0)
                    total_crates = total_crates + cnt
                    dn_rows.append({
                        "delivery_note": it.delivery_note,
                        "batch_id": it.batch_id,
                        "crate_count": cnt,
                        "primary_block": it.primary_block,
                        "block_breakdown": bb_list
                    })
                agg_list = []
                for k, v in agg.items():
                    pct = 0.0
                    if total_crates > 0:
                        pct = round(float(v) / float(total_crates) * 100.0, 1)
                    agg_list.append({"block": k, "crate_count": int(v), "pct": pct})
                agg_list = sorted(agg_list, key=lambda r: -r["crate_count"])
                return {
                    "name": cdn.name,
                    "grn": grn_number,
                    "total_crates": total_crates,
                    "total_blocks": len(agg),
                    "total_dns": len(dn_rows),
                    "delivery_notes": dn_rows,
                    "aggregate_blocks": agg_list
                }

            crate = frappe.db.get_value("Crate", raw_id, ["name", "crate_id", "farm", "serial_no", "status", "notes", "creation"], as_dict=True)
            pallet = frappe.db.get_value("Pallet Record", raw_id, ["name", "pallet_id", "serial_no", "batch_id", "grn_number", "line_id", "size", "box_count", "net_weight_kg", "gross_weight_kg", "status", "packed_by", "packed_at", "cold_room", "bay", "placed_at", "creation"], as_dict=True)
            if crate:
                result["type"] = "crate"
                result["crate"] = crate
                result["events"].append({"stage": "Registered", "ts": str(crate.creation) if crate.creation else "", "detail": "Crate minted in registry"})
                allocs = frappe.get_all(
                    "Crate Allocation",
                    filters={"crate_id": raw_id},
                    fields=["name", "team_id", "harvestor", "status", "allocated_at", "released_at", "truck", "block_ref", "batch_id_ref"],
                    order_by="allocated_at asc"
                )
                emp_cache = {}
                for a in allocs:
                    hn = ""
                    if a.harvestor:
                        if a.harvestor in emp_cache:
                            hn = emp_cache[a.harvestor]
                        else:
                            hn = frappe.db.get_value("Employee", a.harvestor, "employee_name") or a.harvestor
                            emp_cache[a.harvestor] = hn
                    tn = None
                    if a.team_id:
                        tn = frappe.db.get_value("Harvest Team", a.team_id, "team_number") or a.team_id
                    batch_info = None
                    if a.batch_id_ref:
                        b = frappe.db.get_value("Harvest Batch", a.batch_id_ref, ["name", "batch_id", "delivery_note", "grn_number", "status", "total_incoming_kg", "export_kg"], as_dict=True)
                        if b:
                            batch_info = {"batch_id": b.batch_id, "name": b.name, "delivery_note": b.delivery_note, "grn": b.grn_number, "status": b.status, "delivered_kg": float(b.total_incoming_kg or 0), "exports_kg": float(b.export_kg or 0)}
                            if not result["consolidated"]:
                                result["consolidated"] = build_consolidated(b.grn_number)
                    result["allocations"].append({
                        "name": a.name,
                        "team": tn,
                        "team_id": a.team_id,
                        "harvestor_code": a.harvestor,
                        "harvestor_name": hn,
                        "status": a.status,
                        "block": a.block_ref,
                        "allocated_at": str(a.allocated_at) if a.allocated_at else "",
                        "released_at": str(a.released_at) if a.released_at else "",
                        "truck": a.truck,
                        "batch": batch_info
                    })
                    result["events"].append({"stage": "Allocated", "ts": str(a.allocated_at) if a.allocated_at else "", "detail": (hn or "") + " · Team " + str(tn or "") + " · " + str(a.block_ref or "")})
                    if a.status in ("In Transit", "Released") and batch_info:
                        result["events"].append({"stage": "In Transit", "ts": str(a.released_at) if a.released_at else "", "detail": "On DN " + (batch_info.get("delivery_note") or "")})
                weights = frappe.get_all("Weight Record", filters={"reference_id": raw_id, "record_type": "Incoming"}, fields=["name", "weight_kg", "grn_number", "batch_id", "recorded_at", "record_type"], order_by="recorded_at asc")
                for w in weights:
                    result["weights"].append({
                        "record_id": w.name,
                        "weight_kg": float(w.weight_kg or 0),
                        "grn": w.grn_number,
                        "batch": w.batch_id,
                        "recorded_at": str(w.recorded_at) if w.recorded_at else ""
                    })
                    result["events"].append({"stage": "Weighed", "ts": str(w.recorded_at) if w.recorded_at else "", "detail": str(round(float(w.weight_kg or 0), 2)) + " kg · GRN " + (w.grn_number or "")})
            elif pallet:
                result["type"] = "pallet"
                result["pallet"] = pallet
                result["events"].append({"stage": "Registered", "ts": str(pallet.creation) if pallet.creation else "", "detail": "Pallet sticker minted"})
                if pallet.packed_at:
                    result["events"].append({"stage": "Packed", "ts": str(pallet.packed_at), "detail": (pallet.size or "") + " · " + str(pallet.box_count or 0) + " boxes · " + str(round(float(pallet.net_weight_kg or 0), 2)) + " kg"})
                if pallet.placed_at:
                    result["events"].append({"stage": "In Storage", "ts": str(pallet.placed_at), "detail": (pallet.cold_room or "") + " · Bay " + (pallet.bay or "")})
                if pallet.batch_id:
                    b = frappe.db.get_value("Harvest Batch", pallet.batch_id, ["name", "batch_id", "delivery_note", "grn_number", "status", "block", "section", "team_id", "farm_code"], as_dict=True)
                    if b:
                        result["batch"] = b
                        result["consolidated"] = build_consolidated(b.grn_number or pallet.grn_number)
                elif pallet.grn_number:
                    result["consolidated"] = build_consolidated(pallet.grn_number)
                if pallet.line_id:
                    ln = frappe.db.get_value("Packing Line", pallet.line_id, ["name", "line_name", "status", "current_size", "current_grn"], as_dict=True)
                    if ln:
                        result["line"] = ln
                if pallet.bay:
                    bay = frappe.db.get_value("Bay", pallet.bay, ["name", "bay_id", "bay_name", "cold_room"], as_dict=True)
                    if bay:
                        result["bay"] = bay
                if pallet.cold_room:
                    cr = frappe.db.get_value("Warehouse", pallet.cold_room, ["name", "warehouse_name"], as_dict=True)
                    if cr:
                        result["cold_room"] = cr
                pallet_weight = frappe.db.get_value("Weight Record", {"reference_id": raw_id, "record_type": "Pallet"}, ["name", "weight_kg", "grn_number", "recorded_at"], as_dict=True)
                if pallet_weight:
                    result["events"].append({"stage": "Weighed", "ts": str(pallet_weight.recorded_at) if pallet_weight.recorded_at else "", "detail": str(round(float(pallet_weight.weight_kg or 0), 2)) + " kg (pallet weigh-in) · GRN " + (pallet_weight.grn_number or "")})
                invoice = frappe.get_all("Avocado Sales Invoice", filters={"status": ["in", ["Confirmed", "Dispatched"]]}, fields=["name", "invoice_no", "consignee", "status", "size", "pallet_count", "created_at", "truck"], order_by="created_at desc", limit_page_length=1)
                if invoice and pallet.status == "Dispatched":
                    inv = invoice[0]
                    result["events"].append({"stage": "Dispatched", "ts": str(inv.created_at) if inv.created_at else "", "detail": "INV " + str(inv.invoice_no) + " · " + (inv.consignee or "") + " · Truck " + (inv.truck or "")})
            else:
                frappe.response.http_status_code = 404
                frappe.response["message"] = {"success": False, "error": "No Crate or Pallet with ID '" + raw_id + "' found."}
            if result.get("events"):
                result["events"] = sorted(result["events"], key=lambda e: e.get("ts") or "")
            if result.get("type"):
                frappe.response["message"] = result
    except Exception as e:
        frappe.log_error("avocado.trace", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"success": False, "error": str(e)}
