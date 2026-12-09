"""Ported from Server Script 'avocado.create_grn_from_dns' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def create_grn_from_dns():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        dn_names = data.get("delivery_notes") or []
        received_by = str(data.get("received_by") or "").strip()
        if not dn_names:
            frappe.response["message"] = {"error": "delivery_notes is required"}
        else:
            def dict_to_json(d):
                items = []
                for k, v in d.items():
                    ek = str(k).replace("\\", "\\\\").replace("\"", "\\\"")
                    try:
                        nv = int(v)
                        items.append("\"" + ek + "\": " + str(nv))
                    except Exception:
                        ev = str(v).replace("\\", "\\\\").replace("\"", "\\\"")
                        items.append("\"" + ek + "\": \"" + ev + "\"")
                return "{" + ", ".join(items) + "}"
            clean_dns = []
            seen_dn = set()
            for d in dn_names:
                d = str(d or "").strip()
                if not d or d in seen_dn:
                    continue
                seen_dn.add(d)
                clean_dns.append(d)
            if not clean_dns:
                frappe.response["message"] = {"error": "No valid DN supplied"}
            else:
                batches = []
                errors = []
                for dn in clean_dns:
                    b = frappe.db.get_value("Harvest Delivery Note", {"delivery_note": dn}, ["name", "batch_id", "farm_code", "block", "team_id", "grn_number"], as_dict=True)
                    if not b:
                        errors.append({"delivery_note": dn, "error": "DN not found"})
                    elif b.grn_number:
                        errors.append({"delivery_note": dn, "error": "DN already on GRN " + str(b.grn_number)})
                    else:
                        flr_status = None
                        if frappe.db.exists("Field Collection", dn):
                            flr_status = frappe.db.get_value("Field Collection", dn, "status")
                        else:
                            flr_status = frappe.db.get_value("Field Collection", {"delivery_note": dn}, "status")
                        if flr_status and flr_status != "Received":
                            errors.append({"delivery_note": dn, "error": "DN not arrived yet (status=" + str(flr_status) + ") — mark it Arrived first"})
                        else:
                            batches.append({"dn": dn, "batch": b})
                if errors:
                    frappe.response["message"] = {"error": "Validation failed", "errors": errors}
                else:
                    now = frappe.utils.now_datetime()
                    dow = str(now.weekday() + 1).zfill(2)
                    iso_week = str(now.isocalendar()[1]).zfill(2)
                    date_code = dow + iso_week
                    aggregate_blocks = {}
                    cdn_doc = None
                    source_id = batches[0]["dn"]
                    if len(batches) > 1:
                        cdn_doc = frappe.new_doc("Avocado Consolidated Delivery Note")
                        cdn_doc.created_at = now
                        cdn_doc.created_by_user = frappe.session.user
                        total_crates = 0
                        for item in batches:
                            b = item["batch"]
                            allocs = frappe.get_all("Crate Allocation", filters={"batch_id_ref": b.name}, fields=["crate_id", "block_ref"])
                            block_counts = {}
                            for a in allocs:
                                bk = a.block_ref or "(unknown)"
                                block_counts[bk] = block_counts.get(bk, 0) + 1
                                aggregate_blocks[bk] = aggregate_blocks.get(bk, 0) + 1
                            total_crates = total_crates + len(allocs)
                            ci = cdn_doc.append("delivery_notes", {})
                            ci.delivery_note = item["dn"]
                            ci.harvest_delivery_note = b.name
                            ci.crate_count = len(allocs)
                            ci.primary_block = b.block
                            ci.block_breakdown_json = dict_to_json(block_counts)
                        cdn_doc.total_crates = total_crates
                        cdn_doc.total_blocks = len(aggregate_blocks)
                        cdn_doc.total_dns = len(batches)
                        cdn_doc.block_breakdown_json = dict_to_json(aggregate_blocks)
                        cdn_doc.insert(ignore_permissions=True)
                    primary_batch = batches[0]["batch"]
                    farm_abbr = ""
                    if primary_batch.farm_code:
                        farm_abbr = frappe.db.get_value("Farm", primary_batch.farm_code, "abbreviation") or ""
                    if not farm_abbr:
                        farm_abbr = (primary_batch.farm_code or "").upper()[:2]
                    dn_parts = []
                    for item in batches:
                        p = item["dn"].replace("DN-", "")
                        dn_parts.append(p)
                    if len(dn_parts) == 1:
                        grn_number = str(farm_abbr) + dn_parts[0] + date_code
                    else:
                        extras = ""
                        for p in dn_parts[1:]:
                            extras = extras + p[-2:]
                        grn_number = str(farm_abbr) + dn_parts[0] + extras + date_code
                    grn_doc = frappe.new_doc("Goods Receipt Note")
                    grn_doc.grn_number = grn_number
                    grn_doc.harvest_delivery_note = primary_batch.name
                    if cdn_doc:
                        grn_doc.consolidated_delivery_note = cdn_doc.name
                    grn_doc.farm = primary_batch.farm_code
                    grn_doc.block = primary_batch.block
                    grn_doc.received_by = received_by
                    grn_doc.received_at = now
                    grn_doc.status = "Active"
                    grn_doc.insert(ignore_permissions=True)
                    total_crate_count = 0
                    for item in batches:
                        bname = item["batch"].name
                        frappe.db.set_value("Harvest Delivery Note", bname, {"status": "Received", "grn_number": grn_number})
                        flrs = frappe.get_all("Field Collection", filters={"harvest_delivery_note": bname}, pluck="name")
                        for fname in flrs:
                            frappe.db.set_value("Field Collection", fname, "status", "Received")
                        alloc_names = frappe.get_all("Crate Allocation", filters={"batch_id_ref": bname}, pluck="name")
                        for aname in alloc_names:
                            frappe.db.set_value("Crate Allocation", aname, "status", "Received")
                            total_crate_count = total_crate_count + 1
                    if cdn_doc:
                        frappe.db.set_value("Avocado Consolidated Delivery Note", cdn_doc.name, "grn_number", grn_number)
                    frappe.db.commit()
                    frappe.response["message"] = {
                        "grn": grn_number,
                        "source_id": source_id,
                        "is_consolidated": cdn_doc is not None,
                        "consolidated_delivery_note": cdn_doc.name if cdn_doc else None,
                        "delivery_notes": clean_dns,
                        "batch_count": len(batches),
                        "crate_count": total_crate_count,
                        "aggregate_blocks": aggregate_blocks if cdn_doc else None
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("create_grn_from_dns", str(e))
        frappe.response["message"] = {"error": str(e)}
