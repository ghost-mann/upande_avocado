"""Ported from Server Script 'avocado.dashboard_today_ops' (v15 kaitet-group, modified 2026-09-01)."""

import frappe


@frappe.whitelist()
def dashboard_today_ops():
    try:
        args = frappe.form_dict
        from_date = (args.get("from_date") or "").strip()
        to_date = (args.get("to_date") or "").strip()
        if not from_date or not to_date:
            today_ = str(frappe.db.sql("SELECT CURDATE()")[0][0])
            from_date = from_date or today_
            to_date = to_date or today_
        year = to_date[:4]

        STATUS_ORDER = [
            "In Field", "Filling", "Full", "Ready for Collection",
            "Released", "In Transit", "Received", "Returned",
        ]

        # --- Crop Estimate (season) selection. There can be more than one per
        #     year (1st Harvest, 2nd Harvest, ...) and the same blocks repeat
        #     across them, so any unscoped SUM over Crop Estimate Block
        #     double-counts once a later harvest's estimate exists. Nothing is
        #     hardcoded: the caller may pass crop_estimate=<name> to pin a
        #     specific season; if omitted/invalid, default to the highest
        #     harvest_number for the most recent harvest_year on record. The
        #     full list is returned so the UI can offer a picker. ---
        HNUM_RANK = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5}
        ce_rows = frappe.db.sql(
            "SELECT name, harvest_year, harvest_number, season_name, harvest_start_date FROM `tabCrop Estimate`",
            as_dict=True,
        )
        ce_by_name = {}
        ce_start_by_name = {}
        ce_ranked = []
        for r in ce_rows:
            ce_by_name[r.name] = r.season_name
            ce_start_by_name[r.name] = r.harvest_start_date
            ce_ranked.append((r.harvest_year or 0, HNUM_RANK.get(r.harvest_number, 0), r.name, r.season_name))
        ce_ranked.sort()

        sel_ce = (args.get("crop_estimate") or "").strip()
        if sel_ce and sel_ce in ce_by_name:
            current_ce_name = sel_ce
            current_ce_label = ce_by_name[sel_ce]
            crop_estimate_is_default = False
        else:
            current_ce_name = ce_ranked[-1][2] if ce_ranked else None
            current_ce_label = ce_ranked[-1][3] if ce_ranked else None
            crop_estimate_is_default = True
        crop_estimates_available = [
            {"name": p[2], "label": p[3],
             "harvest_start_date": str(ce_start_by_name.get(p[2])) if ce_start_by_name.get(p[2]) else None}
            for p in ce_ranked[::-1]
        ]
        current_ce_start = ce_start_by_name.get(current_ce_name) if current_ce_name else None

        ce_block_est = {}
        if current_ce_name:
            ce_block_rows = frappe.db.sql(
                "SELECT block, est_kg FROM `tabCrop Estimate Block` WHERE parent = %s",
                (current_ce_name,),
                as_dict=True,
            )
            for r in ce_block_rows:
                ce_block_est[r.block] = float(r.est_kg or 0)

        # season-to-date actual crates per block — a Crop Estimate is a
        # season-long projection with no daily breakdown, so the only fair
        # "actual" to hold it against is season-to-date, not a single
        # day/period's crates (same reasoning as the volume tiles above).
        # If this Crop Estimate has a harvest_start_date set, "season-to-date"
        # is LIVE: everything from that date through now — no fixed end,
        # so it always reflects today's real data. If it has no start date
        # set, fall back to the previous calendar-year scoping.
        if current_ce_start:
            period_sql = "DATE(allocated_at) >= %s"
            period_params = (str(current_ce_start),)
        else:
            period_sql = "YEAR(allocated_at) = %s"
            period_params = (year,)

        season_block_rows = frappe.db.sql(
            "SELECT block_ref, COUNT(*) AS n FROM `tabCrate Allocation` WHERE "
            + period_sql + " AND block_ref IS NOT NULL AND block_ref != '' GROUP BY block_ref",
            period_params,
            as_dict=True,
        )
        season_crates_by_block = {}
        for r in season_block_rows:
            season_crates_by_block[r.block_ref] = int(r.n or 0)

        # --- plan target across the range, summed over every matching plan day ---
        plan_row = frappe.db.sql(
            """SELECT COALESCE(SUM(d.target_crates), 0) AS tc, COALESCE(SUM(d.man_days), 0) AS md
               FROM `tabAvocado Harvest Plan Day` d
               WHERE d.date BETWEEN %s AND %s""",
            (from_date, to_date),
            as_dict=True,
        )
        target_crates = int(plan_row[0].tc or 0) if plan_row else 0
        target_man_days = float(plan_row[0].md or 0) if plan_row else 0.0

        # --- crate allocation totals + active teams (aggregate, not row-by-row —
        #     a Season range can be tens of thousands of rows) ---
        totals_row = frappe.db.sql(
            """SELECT COUNT(*) AS n, COUNT(DISTINCT team_id) AS teams
               FROM `tabCrate Allocation`
               WHERE DATE(allocated_at) BETWEEN %s AND %s""",
            (from_date, to_date),
            as_dict=True,
        )
        harvested_crates = int(totals_row[0].n or 0) if totals_row else 0
        active_teams = int(totals_row[0].teams or 0) if totals_row else 0

        # --- pipeline: full fixed lifecycle order, zero-filled, not just whatever
        #     statuses happen to have activity in this range ---
        status_rows = frappe.db.sql(
            """SELECT status, COUNT(*) AS n
               FROM `tabCrate Allocation`
               WHERE DATE(allocated_at) BETWEEN %s AND %s
               GROUP BY status""",
            (from_date, to_date),
            as_dict=True,
        )
        status_counts = {}
        for r in status_rows:
            status_counts[r.status or "Unknown"] = int(r.n or 0)
        pipeline_list = []
        for st in STATUS_ORDER:
            pipeline_list.append({"status": st, "count": status_counts.get(st, 0)})
        for st, cnt in status_counts.items():
            if st not in STATUS_ORDER:
                pipeline_list.append({"status": st, "count": cnt})

        # --- by block (aggregate, capped) ---
        block_rows = frappe.db.sql(
            """SELECT COALESCE(block_ref, '(no block)') AS block, COUNT(*) AS crates,
                      GROUP_CONCAT(DISTINCT team_id ORDER BY team_id SEPARATOR ', ') AS teams
               FROM `tabCrate Allocation`
               WHERE DATE(allocated_at) BETWEEN %s AND %s
               GROUP BY block_ref
               ORDER BY crates DESC
               LIMIT 100""",
            (from_date, to_date),
            as_dict=True,
        )
        # "crates" stays scoped to the selected range (today/7d/30d/Season), as
        # before. est_kg/act_kg are a SEPARATE comparison against the current
        # Crop Estimate — season-to-date actual crates for that block (18kg/
        # crate) against that block's full-season estimate — since the estimate
        # itself has no daily breakdown to compare a single day/period against.
        KG_PER_CRATE_BLOCK = 18.0
        by_block_list = []
        for r in block_rows:
            blk = r.block
            crates = int(r.crates or 0)
            est_kg = ce_block_est.get(blk)
            season_act_kg = season_crates_by_block.get(blk, 0) * KG_PER_CRATE_BLOCK
            by_block_list.append({
                "block": blk,
                "crates": crates,
                "teams": r.teams or "-",
                "est_kg": est_kg,
                "act_kg": season_act_kg,
                "est_pct": round(season_act_kg / est_kg * 100.0, 1) if est_kg else None,
            })

        # --- by section: blocks are Warehouse records of type "Block"; their
        #     parent_warehouse is the Section that owns them. Group the
        #     already-computed by-block totals up one level. ---
        block_names = [b["block"] for b in by_block_list if b["block"] != "(no block)"]
        section_of = {}
        if block_names:
            placeholders3 = ", ".join(["%s"] * len(block_names))
            wh_rows = frappe.db.sql(
                "SELECT name, parent_warehouse FROM `tabWarehouse` WHERE name IN (" + placeholders3 + ")",
                tuple(block_names),
                as_dict=True,
            )
            for r in wh_rows:
                section_of[r.name] = r.parent_warehouse or "(no section)"

        by_section = {}
        for b in by_block_list:
            sec = section_of.get(b["block"], "(no section)")
            if sec not in by_section:
                by_section[sec] = {"section": sec, "crates": 0, "blocks": 0, "est_kg": 0.0, "act_kg": 0.0}
            by_section[sec]["crates"] = by_section[sec]["crates"] + b["crates"]
            by_section[sec]["blocks"] = by_section[sec]["blocks"] + 1
            by_section[sec]["est_kg"] = by_section[sec]["est_kg"] + (b["est_kg"] or 0.0)
            by_section[sec]["act_kg"] = by_section[sec]["act_kg"] + b["act_kg"]
        section_pairs = [(v["crates"], v["section"], v["blocks"], v["est_kg"], v["act_kg"]) for v in by_section.values()]
        section_pairs.sort(reverse=True)
        by_section_list = [
            {
                "section": sec, "crates": n, "blocks": nb,
                "est_kg": est_kg, "act_kg": act_kg,
                "est_pct": round(act_kg / est_kg * 100.0, 1) if est_kg else None,
            }
            for n, sec, nb, est_kg, act_kg in section_pairs
        ]

        # --- invoiced (Avocado Proforma Invoice, by invoice_date in range) +
        #     dispatched (Avocado Dispatch Form, by etd_mombasa in range — the
        #     best-populated real departure date on that doctype). Drafts are
        #     included, not filtered out (a draft still represents real intent
        #     the user needs to see, e.g. within a 7d window) — each row carries
        #     its own docstatus label so drafts are never mistaken for
        #     submitted/final ones. Totals below are ALL rows in range; the
        #     draft/submitted split is reported alongside so the headline
        #     figures aren't silently inflated by drafts without saying so. ---
        DOCSTATUS_LABEL = {0: "Draft", 1: "Submitted", 2: "Cancelled"}

        inv_row = frappe.db.sql(
            """SELECT COUNT(*) AS n, COALESCE(SUM(net_kgs), 0) AS kg, COALESCE(SUM(total_fob), 0) AS fob,
                      SUM(docstatus = 1) AS n_submitted, SUM(docstatus = 0) AS n_draft
               FROM `tabAvocado Proforma Invoice`
               WHERE invoice_date BETWEEN %s AND %s""",
            (from_date, to_date),
            as_dict=True,
        )
        invoiced_count = int(inv_row[0].n or 0) if inv_row else 0
        invoiced_kg_today = float(inv_row[0].kg or 0) if inv_row else 0.0
        invoiced_fob_today = float(inv_row[0].fob or 0) if inv_row else 0.0
        invoiced_submitted = int(inv_row[0].n_submitted or 0) if inv_row else 0
        invoiced_draft = int(inv_row[0].n_draft or 0) if inv_row else 0
        invoiced_rows = frappe.db.sql(
            """SELECT name, invoice_date, net_kgs, total_fob, docstatus, customer
               FROM `tabAvocado Proforma Invoice`
               WHERE invoice_date BETWEEN %s AND %s
               ORDER BY invoice_date DESC LIMIT 200""",
            (from_date, to_date),
            as_dict=True,
        )
        invoiced_list = [
            {"invoice": r.name, "date": str(r.invoice_date) if r.invoice_date else None,
             "customer": r.customer,
             "net_kg": float(r.net_kgs or 0), "fob": float(r.total_fob or 0),
             "docstatus_label": DOCSTATUS_LABEL.get(r.docstatus, "Draft")}
            for r in invoiced_rows
        ]

        disp_row = frappe.db.sql(
            """SELECT COUNT(*) AS n, COALESCE(SUM(total_pallets), 0) AS pallets,
                      COALESCE(SUM(total_net_kg), 0) AS kg,
                      SUM(docstatus = 1) AS n_submitted, SUM(docstatus = 0) AS n_draft
               FROM `tabAvocado Dispatch Form`
               WHERE etd_mombasa BETWEEN %s AND %s""",
            (from_date, to_date),
            as_dict=True,
        )
        dispatched_count = int(disp_row[0].n or 0) if disp_row else 0
        dispatched_pallets_today = int(disp_row[0].pallets or 0) if disp_row else 0
        dispatched_kg_today = float(disp_row[0].kg or 0) if disp_row else 0.0
        dispatched_submitted = int(disp_row[0].n_submitted or 0) if disp_row else 0
        dispatched_draft = int(disp_row[0].n_draft or 0) if disp_row else 0
        dispatched_rows = frappe.db.sql(
            """SELECT name, container_no, destination, etd_mombasa, total_pallets, total_net_kg, docstatus
               FROM `tabAvocado Dispatch Form`
               WHERE etd_mombasa BETWEEN %s AND %s
               ORDER BY etd_mombasa DESC LIMIT 200""",
            (from_date, to_date),
            as_dict=True,
        )
        dispatched_list = [
            {"dispatch_form": r.name, "container": r.container_no, "destination": r.destination,
             "etd_mombasa": str(r.etd_mombasa) if r.etd_mombasa else None,
             "docstatus_label": DOCSTATUS_LABEL.get(r.docstatus, "Draft"),
             "pallets": int(r.total_pallets or 0), "net_kg": float(r.total_net_kg or 0)}
            for r in dispatched_rows
        ]

        # --- Harvest Delivery Notes in range: accurate total count + capped detail list ---
        hdn_total_row = frappe.db.sql(
            """SELECT COUNT(*) AS n FROM `tabHarvest Delivery Note`
               WHERE DATE(creation) BETWEEN %s AND %s""",
            (from_date, to_date),
            as_dict=True,
        )
        hdn_total = int(hdn_total_row[0].n or 0) if hdn_total_row else 0

        hdn_rows = frappe.db.sql(
            """SELECT name, team_id, block, status, grn_number
               FROM `tabHarvest Delivery Note`
               WHERE DATE(creation) BETWEEN %s AND %s
               ORDER BY creation DESC
               LIMIT 200""",
            (from_date, to_date),
            as_dict=True,
        )
        hdn_names = [r.name for r in hdn_rows]
        hdn_crate_counts = {}
        if hdn_names:
            placeholders = ", ".join(["%s"] * len(hdn_names))
            rows = frappe.db.sql(
                "SELECT batch_id_ref, COUNT(*) AS n FROM `tabCrate Allocation` "
                "WHERE batch_id_ref IN (" + placeholders + ") GROUP BY batch_id_ref",
                tuple(hdn_names),
                as_dict=True,
            )
            for r in rows:
                hdn_crate_counts[r.batch_id_ref] = r.n
        deliveries = []
        for r in hdn_rows:
            deliveries.append({
                "batch_id": r.name,
                "team_id": r.team_id,
                "block": r.block,
                "status": r.status,
                "crates": hdn_crate_counts.get(r.name, 0),
                "grn_number": r.grn_number,
            })

        # --- GRNs in range: accurate total count + accurate received-crates total
        #     (via aggregate join, not by summing the capped detail list) + capped
        #     detail list ---
        # A GRN can have BOTH harvest_delivery_note (direct) AND
        # consolidated_delivery_note set at the same time — and the direct HDN is
        # often also one of the consolidated note's own child items. Resolve each
        # GRN to its full de-duplicated set of HDNs first (union, not sum of two
        # separate queries), THEN count crates per unique HDN once, so an HDN
        # reachable via both paths — or referenced by more than one GRN — is
        # never counted twice.
        grn_rows_all = frappe.db.sql(
            """SELECT name, farm, block, received_by, received_at, status,
                      harvest_delivery_note, consolidated_delivery_note
               FROM `tabGoods Receipt Note`
               WHERE DATE(COALESCE(received_at, creation)) BETWEEN %s AND %s
               ORDER BY COALESCE(received_at, creation) DESC""",
            (from_date, to_date),
            as_dict=True,
        )
        grn_total = len(grn_rows_all)

        grn_hdn_map = {}
        all_hdns = {}
        for r in grn_rows_all:
            hdns = {}
            if r.harvest_delivery_note:
                hdns[r.harvest_delivery_note] = 1
            if r.consolidated_delivery_note:
                child_hdns = frappe.db.sql(
                    """SELECT harvest_delivery_note FROM `tabAvocado Consolidated DN Item`
                       WHERE parent = %s AND harvest_delivery_note IS NOT NULL""",
                    (r.consolidated_delivery_note,),
                    as_dict=True,
                )
                for c in child_hdns:
                    hdns[c.harvest_delivery_note] = 1
            grn_hdn_map[r.name] = list(hdns.keys())
            for h in hdns.keys():
                all_hdns[h] = 1

        hdn_crate_counts2 = {}
        all_hdn_names = list(all_hdns.keys())
        if all_hdn_names:
            placeholders2 = ", ".join(["%s"] * len(all_hdn_names))
            rows2 = frappe.db.sql(
                "SELECT batch_id_ref, COUNT(*) AS n FROM `tabCrate Allocation` "
                "WHERE batch_id_ref IN (" + placeholders2 + ") GROUP BY batch_id_ref",
                tuple(all_hdn_names),
                as_dict=True,
            )
            for r in rows2:
                hdn_crate_counts2[r.batch_id_ref] = r.n

        # Crates are physical, reusable assets — the same crate gets scanned in on
        # a different day than it's scanned out, and a GRN's own date doesn't
        # reliably say which day's harvest it's processing (a GRN today can
        # cover crates allocated yesterday, or vice versa). So "Received" as a
        # daily-ops KPI must stay scoped to THIS RANGE's own allocated crates —
        # of the crates allocated in this range, how many have now reached
        # Received status — not to whenever a GRN document happened to be dated.
        #
        # `status` on Crate Allocation is a single mutable field, not a history
        # log — there's no separate "was received" flag, only "is currently in
        # status X". STATUS_ORDER above is the real, one-way lifecycle
        # (... -> In Transit -> Received -> Returned), so a crate that is
        # *currently* Returned definitely passed through Received already
        # (crates are reused, and Returned is what "received, now recycled for
        # the next load" looks like). Counting only status_counts["Received"]
        # means the figure silently drops back toward zero over the course of
        # the day as crates get returned — this must include Returned too, or
        # "received today" falsely shrinks as the day goes on.
        received_crates = status_counts.get("Received", 0) + status_counts.get("Returned", 0)

        grns = []
        for r in grn_rows_all[:200]:
            crate_n = 0
            for h in grn_hdn_map.get(r.name, []):
                crate_n = crate_n + hdn_crate_counts2.get(h, 0)
            grns.append({
                "grn_number": r.name,
                "farm": r.farm,
                "block": r.block,
                "received_by": r.received_by,
                "received_at": str(r.received_at) if r.received_at else None,
                "status": r.status,
                "crates": crate_n,
            })

        # --- season-to-date totals for the Season snapshot — same period_sql
        #     as the by-block actuals above (live from harvest_start_date when
        #     set, else calendar-year fallback) ---
        ytd_row = frappe.db.sql(
            "SELECT COUNT(*) AS n FROM `tabCrate Allocation` WHERE " + period_sql,
            period_params,
            as_dict=True,
        )
        ytd_crates = int(ytd_row[0].n or 0) if ytd_row else 0

        est_rows = frappe.db.sql(
            """SELECT SUM(b.est_crates) AS est_crates, SUM(b.est_kg) AS est_kg
               FROM `tabCrop Estimate Block` b
               WHERE b.parent = %s""",
            (current_ce_name,),
            as_dict=True,
        )
        est_crates = float(est_rows[0].est_crates or 0) if est_rows else 0.0
        est_kg = float(est_rows[0].est_kg or 0) if est_rows else 0.0

        # --- volume: scanned-at-intake kg (18kg/crate assumption) for this range,
        #     vs kg actually palletized in this same range. The gap between the
        #     two is NOT a claim that that kg is rejected/non-export cargo — it's
        #     simply kg that hasn't been palletized YET (packing normally lags
        #     intake by several days, so on a same-day view this gap is usually
        #     close to the full intake figure, and that's expected/correct, not
        #     a data error). Labelled "not yet palletized" rather than
        #     "non-export" for exactly that reason.
        KG_PER_CRATE = 18.0
        intake_kg = received_crates * KG_PER_CRATE

        export_row = frappe.db.sql(
            """SELECT COALESCE(SUM(net_weight_kg), 0) AS kg, COUNT(*) AS n
               FROM `tabPallet Record`
               WHERE DATE(COALESCE(packed_at, pallet_date)) BETWEEN %s AND %s""",
            (from_date, to_date),
            as_dict=True,
        )
        export_kg = float(export_row[0].kg or 0) if export_row else 0.0
        export_pallets = int(export_row[0].n or 0) if export_row else 0
        not_yet_palletized_kg = intake_kg - export_kg

        frappe.response["message"] = {
            "from_date": from_date,
            "to_date": to_date,
            "crop_estimate": current_ce_name,
            "crop_estimate_label": current_ce_label,
            "crop_estimate_is_default": crop_estimate_is_default,
            "crop_estimates": crop_estimates_available,
            "crop_estimate_harvest_start": str(current_ce_start) if current_ce_start else None,
            "kpis": {
                "target_crates": target_crates,
                "target_man_days": target_man_days,
                "harvested_crates": harvested_crates,
                "pct_of_target": (harvested_crates / target_crates * 100.0) if target_crates else None,
                "received_crates": received_crates,
                "deliveries": hdn_total,
                "grns": grn_total,
                "active_teams": active_teams,
            },
            "volume": {
                "intake_kg": intake_kg,
                "export_kg": export_kg,
                "export_pallets": export_pallets,
                "not_yet_palletized_kg": not_yet_palletized_kg,
                "kg_per_crate": KG_PER_CRATE,
            },
            "pipeline": pipeline_list,
            "by_section": by_section_list,
            "by_block": by_block_list,
            "invoiced": {
                "count": invoiced_count,
                "submitted": invoiced_submitted,
                "draft": invoiced_draft,
                "net_kg": invoiced_kg_today,
                "fob": invoiced_fob_today,
                "list": invoiced_list,
                "capped": invoiced_count > len(invoiced_list),
            },
            "dispatched": {
                "count": dispatched_count,
                "submitted": dispatched_submitted,
                "draft": dispatched_draft,
                "pallets": dispatched_pallets_today,
                "net_kg": dispatched_kg_today,
                "list": dispatched_list,
                "capped": dispatched_count > len(dispatched_list),
            },
            "deliveries": deliveries,
            "deliveries_capped": hdn_total > len(deliveries),
            "grns": grns,
            "grns_capped": grn_total > len(grns),
            "season": {
                "est_crates": est_crates,
                "est_kg": est_kg,
                "ytd_crates": ytd_crates,
                "ytd_pct": (ytd_crates / est_crates * 100.0) if est_crates else None,
            },
        }
    except Exception as e:
        frappe.log_error("dashboard_today", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
