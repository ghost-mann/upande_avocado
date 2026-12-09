"""Ported from Server Script 'avocado.collect_crates_bulk' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def collect_crates_bulk():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_ids = data.get("crate_ids") or []
        truck = str(data.get("truck") or "").strip()
        team_leader = str(data.get("team_leader") or "").strip()
        user_dn = str(data.get("delivery_note_number") or "").strip()
        if not crate_ids:
            frappe.response["message"] = {"error": "crate_ids is required"}
        else:
            if user_dn and frappe.db.exists("Field Loading Record", user_dn):
                frappe.response["message"] = {"error": "Delivery Note '" + user_dn + "' already exists"}
            else:
                COLLECTABLE = ("Filling", "Full", "Ready for Collection")
                validated = []
                skipped = []
                seen = set()
                for raw in crate_ids:
                    cid = str(raw or "").strip()
                    if not cid:
                        skipped.append({"crate_id": cid, "reason": "empty id"})
                        continue
                    if cid in seen:
                        skipped.append({"crate_id": cid, "reason": "duplicate in this load"})
                        continue
                    seen.add(cid)
                    # Cycle-aware: find the OPEN uncollected allocation specifically.
                    # If a crate has already cycled today, the old row is `Received`
                    # and we'd otherwise wrongly reject as "already collected".
                    open_rows = frappe.db.sql(
                        """SELECT name, team_id, block_ref, status, batch_id_ref
                           FROM `tabCrate Allocation`
                           WHERE crate_id = %s
                             AND IFNULL(batch_id_ref, '') = ''
                             AND status IN ('Filling', 'Full', 'Ready for Collection')
                           ORDER BY creation DESC
                           LIMIT 1""",
                        (cid,),
                        as_dict=True,
                    )
                    if not open_rows:
                        # Inspect the latest row to give a useful skip reason
                        latest = frappe.db.sql(
                            """SELECT status, batch_id_ref
                               FROM `tabCrate Allocation`
                               WHERE crate_id = %s
                               ORDER BY creation DESC
                               LIMIT 1""",
                            (cid,),
                            as_dict=True,
                        )
                        if not latest:
                            skipped.append({"crate_id": cid, "reason": "not scanned in field"})
                        elif latest[0].batch_id_ref:
                            skipped.append({"crate_id": cid, "reason": "already collected on batch " + str(latest[0].batch_id_ref)})
                        else:
                            skipped.append({"crate_id": cid, "reason": "status is " + str(latest[0].status)})
                    else:
                        alloc = open_rows[0]
                        if alloc.status not in COLLECTABLE:
                            skipped.append({"crate_id": cid, "reason": "status is " + str(alloc.status)})
                        else:
                            validated.append(alloc)
                if not validated:
                    frappe.response["message"] = {
                        "error": "No valid crates to collect — all " + str(len(skipped)) + " failed validation",
                        "skipped": skipped,
                    }
                else:
                    block_counts = {}
                    team_counts = {}
                    for v in validated:
                        bk = v.block_ref or ""
                        if bk:
                            block_counts[bk] = block_counts.get(bk, 0) + 1
                        tk = v.team_id or ""
                        if tk:
                            team_counts[tk] = team_counts.get(tk, 0) + 1
                    first = validated[0]
                    primary_team_doc = max(team_counts.items(), key=lambda x: x[1])[0] if team_counts else first.team_id
                    primary_block = max(block_counts.items(), key=lambda x: x[1])[0] if block_counts else (first.block_ref or "")
                    team_number = ""
                    farm_code = ""
                    if primary_team_doc:
                        tn = frappe.db.get_value("Harvest Team", primary_team_doc, "team_number")
                        if tn:
                            team_number = tn
                    if primary_block:
                        farm_code = frappe.db.get_value("Warehouse", primary_block, "custom_farm") or ""
                    if user_dn:
                        dn = user_dn
                    else:
                        load_count = frappe.db.count("Field Loading Record") + 1
                        dn = "DN-" + str(load_count).zfill(5)
                    now = frappe.utils.now_datetime()
                    day_code = str(now.weekday() + 1).zfill(2)
                    week_no = str(now.isocalendar()[1])
                    dn_suffix = dn.replace("DN-", "DN") if dn.startswith("DN-") else dn
                    batch_id = (str(farm_code) + "-" + str(primary_block) + "-" + dn_suffix + "-" + day_code + "-" + week_no + "-T" + str(team_number))
                    batch = frappe.new_doc("Harvest Batch")
                    batch.batch_id = batch_id
                    batch.team_id = team_number
                    batch.farm_code = farm_code
                    batch.block = primary_block
                    batch.delivery_note = dn
                    batch.status = "In Transit"
                    batch.insert(ignore_permissions=True)
                    load_doc = frappe.new_doc("Field Loading Record")
                    load_doc.name = dn
                    load_doc.batch_id = batch.name
                    load_doc.team_id = team_number
                    if team_leader:
                        load_doc.supervisor = team_leader
                    if truck:
                        load_doc.truck = truck
                    load_doc.crate_count = len(validated)
                    load_doc.delivery_note = dn
                    load_doc.status = "In Transit"
                    load_doc.departed_at = now
                    load_doc.insert(ignore_permissions=True)
                    for v in validated:
                        frappe.db.set_value("Crate Allocation", v.name, {"status": "In Transit", "batch_id_ref": batch.name})
                    frappe.db.commit()
                    blocks_summary = []
                    for b, c in block_counts.items():
                        blocks_summary.append({"block": b, "crate_count": c})
                    teams_summary = []
                    for t, c in team_counts.items():
                        tn = frappe.db.get_value("Harvest Team", t, "team_number") or t
                        teams_summary.append({"team": tn, "team_doc": t, "crate_count": c})
                    frappe.response["message"] = {
                        "delivery_note": dn,
                        "batch_id": batch.name,
                        "batch_display_id": batch_id,
                        "status": "in_transit",
                        "crate_count": len(validated),
                        "primary_block": primary_block,
                        "primary_team": team_number,
                        "blocks": blocks_summary,
                        "teams": teams_summary,
                        "mixed_blocks": len(block_counts) > 1,
                        "mixed_teams": len(team_counts) > 1,
                        "truck": truck or None,
                        "skipped": skipped,
                        "skipped_count": len(skipped),
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error("collect_crates_bulk", str(e))
        frappe.response["message"] = {"error": str(e)}
