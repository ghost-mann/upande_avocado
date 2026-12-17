"""Ported from Server Script 'Avocado Data' (v15 kaitet-group, modified 2026-09-01)."""

import re

import frappe

from upande_avocado.stock.settings import get_settings


def planting_year(block_name, rules):
    """Planting year of a block from the settings' rules (Cold rooms & harvest tab).

    Prefixes like DAIRY and MIMA are reused across plantings, so a rule can start at a block
    number: the matching rule with the highest From block number that fits wins.
    """
    name = re.sub(r" - [A-Z0-9]+$", "", (block_name or "").strip().upper())
    prefix = name.split(" BLK ")[0] if " BLK " in name else name
    num = 0
    if " BLK " in name:
        m = re.match(r"(\d+)", name.split(" BLK ")[1])
        num = int(m.group(1)) if m else 0
    best = None
    for r in rules:
        if r.prefix == prefix and num >= r.from_block_no and (best is None or r.from_block_no > best.from_block_no):
            best = r
    return best.year if best else "unclassified"


@frappe.whitelist()
def avocado_overview():
    # =====================================================================
    #  Server Script · Type: API · Method: avocado_overview
    #  Multi-tab live endpoint for the Avocado dashboard.
    #
    #  Params (frappe.form_dict):
    #    tab        overview|blocks|containers|crates|pallets|quality|
    #               performance|dataissues|meta
    #    from_date  'YYYY-MM-DD'  (optional; defaults to full span)
    #    to_date    'YYYY-MM-DD'
    #    container  (containers tab drill-down: dispatch form name)
    #    crate      (crates tab drill-down: crate_id)
    #
    #  Data semantics verified via System Console (kaitet-group prod):
    #   - Throughput from Pallet Record (HDN weight fields unreliable).
    #   - container_ref empty on pallets -> containers come from Dispatch
    #     Form (container_no) + its child pallet table.
    #   - Pallet statuses: only 'Dispatched','Available'.
    #   - Quality issues live in child 'Avocado Quality Fruit Issue'
    #     (parameter, category, severity); attribute to block via
    #     QI.crate_id -> Crate Allocation.block_ref.
    #   - Section = block name prefix (WESA, BONDENI, MIMA, ...).
    #   - PERFORMANCE tab: estimate (Crop Estimate Block.est_kg) vs actual
    #     (Crate Allocation crates * kg_per_crate) by block & planting era.
    #     Pallet Record has NO block field, so actual is a crate-count proxy.
    #
    #  RestrictedPython-safe: no import/def/augmented-subscript/sql_list/
    #  has_column/as_json/lambda. Uses %s string interpolation only with
    #  server-built date strings (never raw user SQL).
    # =====================================================================

    tab = frappe.form_dict.get("tab") or "overview"
    from_date = frappe.form_dict.get("from_date") or "2026-05-01"
    to_date = frappe.form_dict.get("to_date") or "2026-12-31"
    sel_container = frappe.form_dict.get("container") or ""
    sel_crate = frappe.form_dict.get("crate") or ""

    # datetime bounds for *_at fields
    dt_from = from_date + " 00:00:00"
    dt_to = to_date + " 23:59:59"

    resp = {"tab": tab, "from_date": from_date, "to_date": to_date,
            "generated_at": frappe.utils.now()}

    # ---------------------------------------------------------------
    # CROP ESTIMATE (SEASON) SELECTION
    # There can be more than one Crop Estimate per year (1st Harvest,
    # 2nd Harvest, ...) and the same blocks repeat across them, so any
    # unscoped SUM/GROUP BY over `tabCrop Estimate Block` double-counts
    # once a 2nd harvest exists. Nothing is hardcoded to one record:
    # the caller may pass ?crop_estimate=<name> to pin a specific
    # season; if omitted (or invalid), default to the highest
    # harvest_number for the most recent harvest_year on record. The
    # full list is always returned so the UI can offer a picker.
    # ---------------------------------------------------------------
    HNUM_RANK = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5}
    ce_rows = frappe.db.sql(
        "SELECT name, harvest_year, harvest_number, season_name, harvest_start_date FROM `tabCrop Estimate`",
        as_dict=True,
    )
    ce_by_name = {}
    ce_start_by_name = {}
    ce_year_by_name = {}
    ce_ranked = []
    for r in ce_rows:
        ce_by_name[r.name] = r.season_name
        ce_start_by_name[r.name] = r.harvest_start_date
        ce_year_by_name[r.name] = r.harvest_year or 0
        ce_ranked.append((r.harvest_year or 0, HNUM_RANK.get(r.harvest_number, 0), r.name, r.season_name))
    ce_ranked.sort()

    sel_ce = frappe.form_dict.get("crop_estimate") or ""
    if sel_ce and sel_ce in ce_by_name:
        current_ce_name = sel_ce
        current_ce_label = ce_by_name[sel_ce]
    else:
        current_ce_name = ce_ranked[-1][2] if ce_ranked else None
        current_ce_label = ce_ranked[-1][3] if ce_ranked else None

    current_ce_start = ce_start_by_name.get(current_ce_name) if current_ce_name else None

    # Actual-vs-estimate figures for the selected season should be bounded to
    # THAT season's own dates, not all-time/whole-year. If the Crop Estimate
    # has harvest_start_date set, "actual" is LIVE: everything from that date
    # through now (no fixed end — always reflects today's real data). If it
    # has no start date, fall back to whole calendar-year scoping.
    if current_ce_start:
        ce_period_sql = "DATE(allocated_at) >= %s"
        ce_period_params = (str(current_ce_start),)
    else:
        ce_period_sql = "YEAR(allocated_at) = %s"
        ce_period_params = (ce_year_by_name.get(current_ce_name, 0),)

    resp["crop_estimate"] = current_ce_name
    resp["crop_estimate_label"] = current_ce_label
    resp["crop_estimate_is_default"] = not (sel_ce and sel_ce in ce_by_name)
    resp["crop_estimate_harvest_start"] = str(current_ce_start) if current_ce_start else None
    resp["crop_estimates"] = [
        {"name": p[2], "label": p[3],
         "harvest_start_date": str(ce_start_by_name.get(p[2])) if ce_start_by_name.get(p[2]) else None}
        for p in ce_ranked[::-1]
    ]


    # ---------------------------------------------------------------
    # OVERVIEW
    # ---------------------------------------------------------------
    if tab == "overview":
        # estimate (current Crop Estimate only, not date-bound)
        etot = frappe.db.sql("""
            SELECT COALESCE(SUM(est_kg),0), COALESCE(SUM(est_crates),0), COUNT(*)
            FROM `tabCrop Estimate Block`
            WHERE parent = %s
        """, (current_ce_name,))[0]
        est_kg = etot[0] or 0
        est_crates = etot[1] or 0

        # packed (Pallet Record, by packed_at in range)
        prow = frappe.db.sql("""
            SELECT status, COUNT(*), COALESCE(SUM(net_weight_kg),0)
            FROM `tabPallet Record`
            WHERE packed_at BETWEEN %s AND %s
            GROUP BY status
        """, (dt_from, dt_to))
        packed_kg = 0.0
        packed_pallets = 0
        disp_kg = 0.0
        disp_pallets = 0
        avail_pallets = 0
        for r in prow:
            st = r[0] or ""
            n = r[1] or 0
            net = r[2] or 0
            packed_kg = packed_kg + net
            if net > 0:
                packed_pallets = packed_pallets + n
            if st == "Dispatched":
                disp_kg = disp_kg + net
                disp_pallets = disp_pallets + n
            elif st == "Available":
                avail_pallets = avail_pallets + n
        storage_kg = packed_kg - disp_kg

        # tonnes invoiced (Proforma net_kgs, by invoice_date in range)
        inv = frappe.db.sql("""
            SELECT COUNT(*), COALESCE(SUM(net_kgs),0),
                   SUM(docstatus=1), COALESCE(SUM(total_fob),0)
            FROM `tabAvocado Proforma Invoice`
            WHERE invoice_date BETWEEN %s AND %s
        """, (from_date, to_date))[0]
        invoiced_kg = inv[1] or 0
        inv_disp_gap = round(invoiced_kg - disp_kg, 0)

        # crates harvested in range
        ctot = frappe.db.sql("""
            SELECT COUNT(*) FROM `tabCrate Allocation`
            WHERE allocated_at BETWEEN %s AND %s
        """, (dt_from, dt_to))[0][0]

        resp["funnel"] = {
            "estimate_kg": round(est_kg, 0),
            "packed_kg": round(packed_kg, 0),
            "invoiced_kg": round(invoiced_kg, 0),
            "dispatched_kg": round(disp_kg, 0),
            "storage_kg": round(storage_kg, 0),
            "packed_pct": round(packed_kg / est_kg * 100, 1) if est_kg else 0,
        }
        resp["kpis"] = {
            "estimate_kg": round(est_kg, 0),
            "estimate_crates": round(est_crates, 0),
            "packed_kg": round(packed_kg, 0),
            "packed_pallets": packed_pallets,
            "dispatched_kg": round(disp_kg, 0),
            "dispatched_pallets": disp_pallets,
            "storage_kg": round(storage_kg, 0),
            "available_pallets": avail_pallets,
            "invoiced_kg": round(invoiced_kg, 0),
            "invoices": inv[0] or 0,
            "invoices_submitted": int(inv[2] or 0),
            "invoiced_fob": round(inv[3] or 0, 0),
            "inv_disp_gap": inv_disp_gap,
            "crates_harvested": ctot or 0,
        }

        # --- crop vs estimate, per season (dynamic — every known season shown
        #     by default; if the caller explicitly pinned one via
        #     ?crop_estimate=, only that one is shown) + a separate cumulative
        #     per-year rollup. Each season's own "actual" is bounded to ITS OWN
        #     period — live from harvest_start_date when set, else that
        #     season's calendar year (the 1st Harvest has no start date on
        #     purpose; it stays on the old calendar-year basis). ---
        season_breakdown = []
        for r in ce_rows:
            if r.harvest_start_date:
                sb_sql = "DATE(allocated_at) >= %s"
                sb_params = (str(r.harvest_start_date),)
                sb_scope = "live from " + str(r.harvest_start_date)
            else:
                sb_sql = "YEAR(allocated_at) = %s"
                sb_params = (r.harvest_year or 0,)
                sb_scope = "calendar year " + str(r.harvest_year or "-")

            sb_est_row = frappe.db.sql(
                "SELECT COALESCE(SUM(est_kg),0) AS kg FROM `tabCrop Estimate Block` WHERE parent = %s",
                (r.name,), as_dict=True)
            sb_est_kg = float(sb_est_row[0].kg or 0) if sb_est_row else 0.0

            sb_act_row = frappe.db.sql(
                "SELECT COUNT(*) AS n FROM `tabCrate Allocation` WHERE " + sb_sql,
                sb_params, as_dict=True)
            sb_act_crates = int(sb_act_row[0].n or 0) if sb_act_row else 0
            sb_act_kg = sb_act_crates * 18.0

            season_breakdown.append({
                "name": r.name,
                "label": r.season_name,
                "year": r.harvest_year,
                "harvest_number": r.harvest_number,
                "harvest_start_date": str(r.harvest_start_date) if r.harvest_start_date else None,
                "scope": sb_scope,
                "est_kg": sb_est_kg,
                "act_crates": sb_act_crates,
                "act_kg": sb_act_kg,
                "pct": round(sb_act_kg / sb_est_kg * 100, 1) if sb_est_kg else 0.0,
            })

        # sort newest first: year desc, then harvest_number rank desc
        # (tuple-sort — no lambda)
        sb_rank = {}
        for yr, rk, nm, lbl in ce_ranked:
            sb_rank[nm] = (yr, rk)
        sb_pairs = []
        sbix = 0
        for s in season_breakdown:
            yr_r = sb_rank.get(s["name"], (0, 0))
            sb_pairs.append(((0 - yr_r[0]), (0 - yr_r[1]), sbix, s))
            sbix = sbix + 1
        sb_pairs.sort()
        season_breakdown = [p[3] for p in sb_pairs]

        # explicit season filter: show only the one the caller pinned
        if not resp["crop_estimate_is_default"]:
            season_breakdown = [s for s in season_breakdown if s["name"] == current_ce_name]

        # --- cumulative per year: estimates are legitimately additive (each
        #     harvest in a year is a real, separate crop event off the same
        #     trees), so summing est_kg across a year's Crop Estimates is
        #     sound. Actual is NOT the sum of the per-season actuals above —
        #     those can share overlapping date windows (the 1st Harvest's
        #     calendar-year fallback covers dates that are also inside the 2nd
        #     Harvest's live period), so summing them would double-count real
        #     crates. Instead it's one unified year-level query. ---
        years_seen = {}
        for r in ce_rows:
            years_seen[r.harvest_year or 0] = True

        yearly_pairs = []
        for yr in years_seen:
            y_est_row = frappe.db.sql(
                """SELECT COALESCE(SUM(ceb.est_kg), 0) AS kg
                   FROM `tabCrop Estimate Block` ceb
                   JOIN `tabCrop Estimate` ce ON ceb.parent = ce.name
                   WHERE ce.harvest_year = %s""",
                (yr,), as_dict=True)
            y_est_kg = float(y_est_row[0].kg or 0) if y_est_row else 0.0

            y_act_row = frappe.db.sql(
                "SELECT COUNT(*) AS n FROM `tabCrate Allocation` WHERE YEAR(allocated_at) = %s",
                (yr,), as_dict=True)
            y_act_crates = int(y_act_row[0].n or 0) if y_act_row else 0
            y_act_kg = y_act_crates * 18.0

            n_harvests = 0
            for r in ce_rows:
                if (r.harvest_year or 0) == yr:
                    n_harvests = n_harvests + 1

            yearly_pairs.append((0 - yr, {
                "year": yr,
                "harvests_included": n_harvests,
                "est_kg": y_est_kg,
                "act_crates": y_act_crates,
                "act_kg": y_act_kg,
                "pct": round(y_act_kg / y_est_kg * 100, 1) if y_est_kg else 0.0,
            }))
        yearly_pairs.sort()
        yearly_breakdown = [p[1] for p in yearly_pairs]

        resp["season_breakdown"] = season_breakdown
        resp["yearly_breakdown"] = yearly_breakdown


    # ---------------------------------------------------------------
    # BLOCKS & SECTIONS
    # ---------------------------------------------------------------
    elif tab == "blocks":
        # estimate per block
        erows = frappe.db.sql("""
            SELECT block, COALESCE(SUM(est_crates),0), COALESCE(SUM(est_kg),0)
            FROM `tabCrop Estimate Block`
            WHERE block IS NOT NULL AND block != '' AND parent = %s
            GROUP BY block
        """, (current_ce_name,))
        est_map = {}
        for r in erows:
            est_map[(r[0] or "").strip()] = {"crates": r[1] or 0, "kg": r[2] or 0}

        # harvested crates per block (Crate Allocation.block_ref, in range)
        hrows = frappe.db.sql("""
            SELECT block_ref, COUNT(*),
                   SUM(status='Received'), SUM(status='Ready for Collection')
            FROM `tabCrate Allocation`
            WHERE allocated_at BETWEEN %s AND %s
              AND block_ref IS NOT NULL AND block_ref != ''
              AND batch_id_ref NOT LIKE '%%TEST%%'
            GROUP BY block_ref
        """, (dt_from, dt_to))
        harv_map = {}
        for r in hrows:
            harv_map[(r[0] or "").strip()] = {
                "crates": r[1] or 0, "received": int(r[2] or 0), "ready": int(r[3] or 0)}

        # quality reject per block (QI -> crate -> block, in range)
        qrows = frappe.db.sql("""
            SELECT ca.block_ref,
                   COALESCE(SUM(qi.fruit_count_total),0),
                   COALESCE(SUM(qi.fruit_count_rejects),0),
                   COUNT(*)
            FROM `tabAvocado Quality Inspection` qi
            JOIN `tabCrate Allocation` ca ON qi.crate_id = ca.crate_id
            WHERE qi.inspected_at BETWEEN %s AND %s
              AND ca.block_ref IS NOT NULL AND ca.block_ref != ''
            GROUP BY ca.block_ref
        """, (dt_from, dt_to))
        qual_map = {}
        for r in qrows:
            bn = (r[0] or "").strip()
            ft = r[1] or 0
            rj = r[2] or 0
            qual_map[bn] = {"fruits": ft, "rejects": rj,
                            "reject_pct": round(rj / ft * 100, 1) if ft else 0,
                            "inspections": r[3] or 0}

        # block -> section map via Warehouse.parent_warehouse (the *HA_SECTION)
        secmap = {}
        wrows = frappe.db.sql("""
            SELECT name, parent_warehouse FROM `tabWarehouse`
            WHERE custom_farm = 'Lokitela' AND is_group = 0
        """)
        for w in wrows:
            pw = w[1] or ""
            if "HA_SECTION" in pw:
                secmap[(w[0] or "").strip()] = pw.replace("_SECTION", "").replace(" - KL", "").strip()
            else:
                secmap[(w[0] or "").strip()] = "Unassigned"

        # union of all block keys
        keys = {}
        for k in est_map:
            keys[k] = True
        for k in harv_map:
            keys[k] = True
        for k in qual_map:
            keys[k] = True

        blocks = []
        sections = {}
        for k in keys:
            e = est_map.get(k) or {"crates": 0, "kg": 0}
            h = harv_map.get(k) or {"crates": 0, "received": 0, "ready": 0}
            q = qual_map.get(k) or {"fruits": 0, "rejects": 0, "reject_pct": 0, "inspections": 0}
            clean = k.replace(" - KL", "")
            pct = round(h["crates"] / e["crates"] * 100, 1) if e["crates"] else 0
            sec = secmap.get(k) or "Unassigned"
            blocks.append({
                "block": clean, "section": sec, "est_crates": round(e["crates"], 0),
                "crates": h["crates"], "received": h["received"],
                "pct": pct, "reject_pct": q["reject_pct"],
                "inspections": q["inspections"],
            })
            cur = sections.get(sec) or {"est_crates": 0.0, "crates": 0, "fruits": 0, "rejects": 0, "blocks": 0}
            cur["est_crates"] = cur["est_crates"] + e["crates"]
            cur["crates"] = cur["crates"] + h["crates"]
            cur["fruits"] = cur["fruits"] + q["fruits"]
            cur["rejects"] = cur["rejects"] + q["rejects"]
            cur["blocks"] = cur["blocks"] + 1
            sections[sec] = cur

        pairs = []
        ix = 0
        for b in blocks:
            pairs.append((b["crates"], ix, b))
            ix = ix + 1
        pairs = sorted(pairs, reverse=True)
        blocks = []
        for p in pairs:
            blocks.append(p[2])

        sec_out = []
        for s in sections:
            v = sections[s]
            sec_out.append({
                "section": s, "blocks": v["blocks"],
                "est_crates": round(v["est_crates"], 0), "crates": v["crates"],
                "pct": round(v["crates"] / v["est_crates"] * 100, 1) if v["est_crates"] else 0,
                "reject_pct": round(v["rejects"] / v["fruits"] * 100, 1) if v["fruits"] else 0,
            })
        spairs = []
        six = 0
        for row in sec_out:
            spairs.append((row["crates"], six, row))
            six = six + 1
        spairs = sorted(spairs, reverse=True)
        sec_out = []
        for p in spairs:
            sec_out.append(p[2])

        resp["blocks"] = blocks
        resp["sections"] = sec_out


    # ---------------------------------------------------------------
    # CONTAINERS  (from Dispatch Forms; drill-down to pallets + journey)
    # ---------------------------------------------------------------
    elif tab == "containers":
        if sel_container:
            d = frappe.db.get_value("Avocado Dispatch Form", sel_container,
                ["name", "container_no", "status", "docstatus", "total_pallets",
                 "total_cartons", "total_net_kg", "destination", "proforma_invoice",
                 "issue_date", "pti_inspection_datetime", "departure_time",
                 "etd_mombasa", "eta_destination"], as_dict=True)
            resp["container"] = d
            kids = frappe.db.sql("""
                SELECT pallet, cartons, net_weight_kg, count_size
                FROM `tabAvocado Dispatch Pallet`
                WHERE parent = %s ORDER BY pallet
            """, (sel_container,), as_dict=True)
            resp["container_pallets"] = kids
            # journey steps (only those with a value)
            steps = []
            labels = [["issue_date", "Issued"], ["pti_inspection_datetime", "PTI inspection"],
                      ["departure_time", "Departed farm"], ["etd_mombasa", "ETD Mombasa"],
                      ["eta_destination", "ETA destination"]]
            for fld, lbl in labels:
                v = d.get(fld) if d else None
                if v:
                    steps.append({"label": lbl, "at": str(v)[0:16]})
            resp["journey"] = steps
        else:
            rows = frappe.db.sql("""
                SELECT name, container_no, status, docstatus, total_pallets,
                       total_cartons, total_net_kg, destination, proforma_invoice,
                       issue_date
                FROM `tabAvocado Dispatch Form`
                WHERE issue_date BETWEEN %s AND %s
                ORDER BY issue_date DESC
            """, (from_date, to_date), as_dict=True)
            out_rows = []
            for r in rows:
                out_rows.append({
                    "name": r.get("name"), "container": r.get("container_no") or "-",
                    "status": r.get("status") or "-", "sub": r.get("docstatus") == 1,
                    "pallets": r.get("total_pallets") or 0,
                    "cartons": r.get("total_cartons") or 0,
                    "net": round(r.get("total_net_kg") or 0, 0),
                    "dest": r.get("destination") or "-",
                    "pi": r.get("proforma_invoice") or "-",
                    "date": str(r.get("issue_date") or "")[0:10],
                })
            resp["containers"] = out_rows


    # ---------------------------------------------------------------
    # CRATES  (lifecycle + searchable list; drill-down to one crate)
    # ---------------------------------------------------------------
    elif tab == "crates":
        if sel_crate:
            recs = frappe.db.sql("""
                SELECT name, crate_id, block_ref, team_id, harvestor, status,
                       allocated_at, released_at, truck, truck_load, loaded_by, batch_id_ref
                FROM `tabCrate Allocation`
                WHERE crate_id = %s ORDER BY allocated_at DESC LIMIT 50
            """, (sel_crate,), as_dict=True)
            resp["crate_history"] = recs
        else:
            # status funnel (in range)
            srows = frappe.db.sql("""
                SELECT status, COUNT(*) FROM `tabCrate Allocation`
                WHERE allocated_at BETWEEN %s AND %s GROUP BY status
            """, (dt_from, dt_to))
            resp["crate_status"] = [{"status": r[0] or "-", "n": r[1]} for r in srows]
            # recent allocations sample (cap 300 for the table)
            rows = frappe.db.sql("""
                SELECT crate_id, block_ref, team_id, harvestor, status,
                       allocated_at, released_at, truck
                FROM `tabCrate Allocation`
                WHERE allocated_at BETWEEN %s AND %s
                ORDER BY allocated_at DESC LIMIT 300
            """, (dt_from, dt_to), as_dict=True)
            out_rows = []
            for r in rows:
                out_rows.append({
                    "crate": r.get("crate_id"), "block": (r.get("block_ref") or "-").replace(" - KL", ""),
                    "team": r.get("team_id") or "-", "harvestor": r.get("harvestor") or "-",
                    "status": r.get("status") or "-",
                    "allocated": str(r.get("allocated_at") or "")[0:16],
                    "released": str(r.get("released_at") or "")[0:16],
                    "truck": r.get("truck") or "-",
                })
            resp["crates"] = out_rows
            resp["crates_capped"] = len(out_rows) >= 300


    # ---------------------------------------------------------------
    # PALLETS  (full detail, filterable client-side)
    # ---------------------------------------------------------------
    elif tab == "pallets":
        rows = frappe.db.sql("""
            SELECT pallet_id, serial_no, cultivar, size, carton_type, box_count,
                   net_weight_kg, gross_weight_kg, status, dry_matter_pct,
                   smartfresh_rate, cold_room, packing_code, grower,
                   container_ref, invoice_no, packed_at
            FROM `tabPallet Record`
            WHERE packed_at BETWEEN %s AND %s
            ORDER BY packed_at DESC LIMIT 1500
        """, (dt_from, dt_to), as_dict=True)
        out_rows = []
        for r in rows:
            out_rows.append({
                "pallet": r.get("pallet_id") or r.get("serial_no") or "-",
                "cultivar": r.get("cultivar") or "-",
                "size": str(r.get("size") or "-"),
                "carton": r.get("carton_type") or "-",
                "boxes": r.get("box_count") or 0,
                "net": round(r.get("net_weight_kg") or 0, 1),
                "status": r.get("status") or "-",
                "dm": r.get("dry_matter_pct") or 0,
                "sf": r.get("smartfresh_rate") or "-",
                "cold_room": r.get("cold_room") or "-",
                "code": r.get("packing_code") or "-",
                "container": r.get("container_ref") or "-",
                "invoice": r.get("invoice_no") or "-",
                "packed": str(r.get("packed_at") or "")[0:10],
            })
        resp["pallets"] = out_rows
        resp["pallets_capped"] = len(out_rows) >= 1500
        # status + size summary
        ss = frappe.db.sql("""
            SELECT status, COUNT(*), COALESCE(SUM(net_weight_kg),0)
            FROM `tabPallet Record` WHERE packed_at BETWEEN %s AND %s GROUP BY status
        """, (dt_from, dt_to))
        resp["pallet_status_summary"] = [{"status": r[0] or "-", "n": r[1], "kg": round(r[2] or 0, 0)} for r in ss]


    # ---------------------------------------------------------------
    # QUALITY  (reject rate + issue types per block / section / week)
    # ---------------------------------------------------------------
    elif tab == "quality":
        # overall reject rate in range
        o = frappe.db.sql("""
            SELECT COUNT(*), COALESCE(SUM(fruit_count_total),0),
                   COALESCE(SUM(fruit_count_rejects),0)
            FROM `tabAvocado Quality Inspection`
            WHERE inspected_at BETWEEN %s AND %s
        """, (dt_from, dt_to))[0]
        resp["quality_overall"] = {
            "inspections": o[0] or 0, "fruits": o[1] or 0, "rejects": o[2] or 0,
            "reject_pct": round((o[2] or 0) / (o[1] or 1) * 100, 1),
        }

        # top issue types (by parameter + severity) in range
        irows = frappe.db.sql("""
            SELECT iss.parameter AS parameter, iss.severity AS severity, COUNT(*) AS n
            FROM `tabAvocado Quality Fruit Issue` iss
            JOIN `tabAvocado Quality Inspection` qi ON iss.parent = qi.name
            WHERE qi.inspected_at BETWEEN %s AND %s
              AND iss.parameter IS NOT NULL AND iss.parameter != ''
            GROUP BY iss.parameter, iss.severity
            ORDER BY COUNT(*) DESC LIMIT 25
        """, (dt_from, dt_to), as_dict=True)
        resp["issue_types"] = [{"parameter": r.get("parameter"),
                                "severity": r.get("severity") or "-",
                                "n": r.get("n") or 0} for r in irows]

        # per-week reject rate + issue count
        wrows = frappe.db.sql("""
            SELECT YEARWEEK(qi.inspected_at, 3) AS wk,
                   MIN(DATE(qi.inspected_at)) AS wk_start,
                   COALESCE(SUM(qi.fruit_count_total),0),
                   COALESCE(SUM(qi.fruit_count_rejects),0),
                   COUNT(DISTINCT qi.name)
            FROM `tabAvocado Quality Inspection` qi
            WHERE qi.inspected_at BETWEEN %s AND %s
            GROUP BY wk ORDER BY wk
        """, (dt_from, dt_to))
        weeks = []
        for r in wrows:
            ft = r[2] or 0
            rj = r[3] or 0
            weeks.append({"week": str(r[1]), "fruits": ft, "rejects": rj,
                          "reject_pct": round(rj / ft * 100, 1) if ft else 0,
                          "inspections": r[4] or 0})
        resp["weeks"] = weeks

        # per-block + per-section reject (reuse blocks logic, quality only)
        qb = frappe.db.sql("""
            SELECT ca.block_ref,
                   COALESCE(SUM(qi.fruit_count_total),0),
                   COALESCE(SUM(qi.fruit_count_rejects),0),
                   COUNT(DISTINCT qi.name)
            FROM `tabAvocado Quality Inspection` qi
            JOIN `tabCrate Allocation` ca ON qi.crate_id = ca.crate_id
            WHERE qi.inspected_at BETWEEN %s AND %s
              AND ca.block_ref IS NOT NULL AND ca.block_ref != ''
            GROUP BY ca.block_ref
        """, (dt_from, dt_to))
        # block -> section map (stripped keys) for quality rollup
        qsecmap = {}
        wrows2 = frappe.db.sql("""
            SELECT name, parent_warehouse FROM `tabWarehouse`
            WHERE custom_farm = 'Lokitela' AND is_group = 0
        """)
        for w in wrows2:
            pw = w[1] or ""
            if "HA_SECTION" in pw:
                qsecmap[(w[0] or "").replace(" - KL", "")] = pw.replace("_SECTION", "").replace(" - KL", "").strip()
            else:
                qsecmap[(w[0] or "").replace(" - KL", "")] = "Unassigned"

        qblocks = []
        qsec = {}
        for r in qb:
            bn = (r[0] or "").replace(" - KL", "")
            ft = r[1] or 0
            rj = r[2] or 0
            qblocks.append({"block": bn, "fruits": ft, "rejects": rj,
                            "reject_pct": round(rj / ft * 100, 1) if ft else 0,
                            "inspections": r[3] or 0})
            sec = qsecmap.get(bn) or "Unassigned"
            c = qsec.get(sec) or {"fruits": 0, "rejects": 0}
            c["fruits"] = c["fruits"] + ft
            c["rejects"] = c["rejects"] + rj
            qsec[sec] = c
        qbpairs = []
        qix = 0
        for row in qblocks:
            qbpairs.append((row["reject_pct"], qix, row))
            qix = qix + 1
        qbpairs = sorted(qbpairs, reverse=True)
        qblocks = []
        for p in qbpairs:
            qblocks.append(p[2])
        qsec_out = []
        for s in qsec:
            v = qsec[s]
            qsec_out.append({"section": s, "fruits": v["fruits"], "rejects": v["rejects"],
                             "reject_pct": round(v["rejects"] / v["fruits"] * 100, 1) if v["fruits"] else 0})
        qspairs = []
        qsix = 0
        for row in qsec_out:
            qspairs.append((row["reject_pct"], qsix, row))
            qsix = qsix + 1
        qspairs = sorted(qspairs, reverse=True)
        qsec_out = []
        for p in qspairs:
            qsec_out.append(p[2])
        resp["quality_blocks"] = qblocks
        resp["quality_sections"] = qsec_out


    # ---------------------------------------------------------------
    # PERFORMANCE  (estimate vs actual by block & planting era)
    #  Season-cumulative (NOT date-bound): estimate has no date, and actual
    #  is the full crop's crate harvest. Ignores from/to by design.
    # ---------------------------------------------------------------
    elif tab == "performance":
        # estimate side
        est_rows = frappe.db.sql("""
            SELECT block, block_number, hectares, est_kg, kg_per_crate
            FROM `tabCrop Estimate Block`
            WHERE parent = %s
        """, (current_ce_name,), as_dict=True)

        # actual side: harvested crates per block via Crate Allocation -> HDN,
        # bounded to the selected season's own live period (ce_period_sql) —
        # not all-time — so "actual" reflects only crates harvested since this
        # season's harvest_start_date (or its calendar year, if unset).
        act_rows = frappe.db.sql(
            "SELECT hdn.block AS block, COUNT(*) AS crates "
            "FROM `tabCrate Allocation` ca "
            "JOIN `tabHarvest Delivery Note` hdn ON ca.batch_id_ref = hdn.name "
            "WHERE hdn.block IS NOT NULL AND hdn.block != '' AND " + ce_period_sql + " "
            "GROUP BY hdn.block",
            ce_period_params, as_dict=True)
        act_map = {}
        for a in act_rows:
            act_map[a["block"]] = a["crates"]

        blocks_out = []
        _planting_rules = get_settings().planting_years
        era_agg = {}
        era_prefixes = {}
        tot_est = 0.0
        tot_act = 0.0

        for e in est_rows:
            bname = e["block"] or ""
            kgpc = e["kg_per_crate"] or 18.0
            crates = act_map.get(bname, 0)
            act_kg = crates * kgpc
            est_kg = e["est_kg"] or 0.0
            pct = round(act_kg / est_kg * 100, 1) if est_kg else 0.0
            ha = e["hectares"] or 0.0
            yph = round(act_kg / ha) if ha else 0

            # planting-era classifier. Not just a name-prefix match: DAIRY and
            # MIMA prefixes are REUSED across the 2023 and 2024 plantings
            # (DAIRY BLK 1-4 / MIMA BLK 1-8 = 2023, DAIRY BLK 5-9 / MIMA BLK
            # 9-15 = 2024), so the per-prefix block number has to be pulled out
            # of the name and checked too, or 2024-planting blocks silently get
            # folded into "2023" (a real bug that existed here before the 2nd
            # Harvest introduced those blocks).
            prefix = bname.split(" BLK ")[0] if " BLK " in bname else bname
            ek = planting_year(bname, _planting_rules)

            tot_est = tot_est + est_kg
            tot_act = tot_act + act_kg

            blocks_out.append({
                "block": bname.replace(" - KL", ""),
                "bn": e["block_number"],
                "ha": ha,
                "est_kg": round(est_kg),
                "act_kg": round(act_kg),
                "crates": crates,
                "pct": pct,
                "yield_ha": yph,
                "era": ek,
            })

            d = era_agg.get(ek)
            if d is None:
                d = {"era": ek, "est": 0.0, "act": 0.0, "ha": 0.0, "n": 0}
                era_agg[ek] = d
            d["est"] = d["est"] + est_kg
            d["act"] = d["act"] + act_kg
            d["ha"] = d["ha"] + ha
            d["n"] = d["n"] + 1

            pfx_set = era_prefixes.get(ek)
            if pfx_set is None:
                pfx_set = {}
                era_prefixes[ek] = pfx_set
            pfx_set[prefix.title()] = True

        # era list, sorted by era key (tuple-sort). label/status are computed
        # from real data — label is the actual block-name prefixes present in
        # that planting era (not a hand-written description), status is
        # derived from the real pct just computed (not a canned narrative).
        era_pairs = []
        for k in era_agg:
            d = era_agg[k]
            d["est"] = round(d["est"])
            d["act"] = round(d["act"])
            d["ha"] = round(d["ha"], 1)
            d["pct"] = round(d["act"] / d["est"] * 100, 1) if d["est"] else 0.0
            pfx_names = sorted(era_prefixes.get(k, {}).keys())
            d["label"] = " / ".join(pfx_names) if pfx_names else k
            if d["act"] == 0:
                d["status"] = "Not yet harvested"
            elif d["pct"] >= 100:
                d["status"] = "Ahead of estimate"
            elif d["pct"] >= 80:
                d["status"] = "On track"
            else:
                d["status"] = "Behind estimate"
            era_pairs.append((k, d))
        era_pairs = sorted(era_pairs)
        eras_out = []
        for p in era_pairs:
            eras_out.append(p[1])

        # per-block, sorted by pct desc then block number (tuple-sort). A
        # trailing incrementing index breaks ties instead of ever falling
        # through to comparing the dict itself (unorderable -> TypeError).
        blk_pairs = []
        bix = 0
        for b in blocks_out:
            blk_pairs.append(((0 - b["pct"]), b["bn"] or 0, bix, b))
            bix = bix + 1
        blk_pairs = sorted(blk_pairs)
        blocks_sorted = []
        for p in blk_pairs:
            blocks_sorted.append(p[3])

        # harvested-only (exclude 0-crate unharvested) for top/bottom
        harvested = []
        for b in blocks_sorted:
            if b["act_kg"] > 0:
                harvested.append(b)

        unharvested = []
        unharvested_est = 0.0
        for b in blocks_out:
            if b["act_kg"] == 0:
                unharvested.append(b)
                unharvested_est = unharvested_est + b["est_kg"]

        resp["kpis"] = {
            "est_total_kg": round(tot_est),
            "act_total_kg": round(tot_act),
            "perf_pct": round(tot_act / tot_est * 100, 1) if tot_est else 0.0,
            "variance_kg": round(tot_act - tot_est),
            "blocks_estimated": len(est_rows),
            "blocks_harvested": len(harvested),
            "unharvested_n": len(unharvested),
            "unharvested_est_kg": round(unharvested_est),
            "best_block": harvested[0]["block"] if harvested else "-",
            "best_pct": harvested[0]["pct"] if harvested else 0.0,
            "worst_block": harvested[len(harvested) - 1]["block"] if harvested else "-",
            "worst_pct": harvested[len(harvested) - 1]["pct"] if harvested else 0.0,
        }
        resp["eras"] = eras_out
        resp["blocks"] = blocks_sorted
        resp["top"] = harvested[0:6]
        resp["bottom"] = harvested[len(harvested) - 6:] if len(harvested) >= 6 else harvested
        resp["unharvested"] = unharvested

        # --- Vital-signs KPIs per season (for the gauge strip) — same est/act
        #     methodology as the single-season computation above, just
        #     repeated for every season in scope. Every known season shown by
        #     default; if the caller pinned one via ?crop_estimate=, only that
        #     one (matching season_breakdown on the overview tab). ---
        ces_for_vitals = ce_rows
        if not resp["crop_estimate_is_default"]:
            ces_for_vitals = [r for r in ce_rows if r.name == current_ce_name]

        season_vitals = []
        for ce_r in ces_for_vitals:
            v_est_rows = frappe.db.sql(
                "SELECT block, est_kg, kg_per_crate FROM `tabCrop Estimate Block` WHERE parent = %s",
                (ce_r.name,), as_dict=True)

            if ce_r.harvest_start_date:
                v_period_sql = "DATE(allocated_at) >= %s"
                v_period_params = (str(ce_r.harvest_start_date),)
            else:
                v_period_sql = "YEAR(allocated_at) = %s"
                v_period_params = (ce_r.harvest_year or 0,)

            v_act_rows = frappe.db.sql(
                "SELECT hdn.block AS block, COUNT(*) AS crates "
                "FROM `tabCrate Allocation` ca "
                "JOIN `tabHarvest Delivery Note` hdn ON ca.batch_id_ref = hdn.name "
                "WHERE hdn.block IS NOT NULL AND hdn.block != '' AND " + v_period_sql + " "
                "GROUP BY hdn.block",
                v_period_params, as_dict=True)
            v_act_map = {}
            for a in v_act_rows:
                v_act_map[a["block"]] = a["crates"]

            v_tot_est = 0.0
            v_tot_act = 0.0
            v_harvested_n = 0
            v_unharvested_n = 0
            v_unharvested_est = 0.0
            v_best = None
            v_worst = None
            for e in v_est_rows:
                bn = e["block"] or ""
                kgpc = e["kg_per_crate"] or 18.0
                crates = v_act_map.get(bn, 0)
                act_kg_b = crates * kgpc
                est_kg_b = e["est_kg"] or 0.0
                pct_b = round(act_kg_b / est_kg_b * 100, 1) if est_kg_b else 0.0
                v_tot_est = v_tot_est + est_kg_b
                v_tot_act = v_tot_act + act_kg_b
                if act_kg_b > 0:
                    v_harvested_n = v_harvested_n + 1
                    if v_best is None or pct_b > v_best[0]:
                        v_best = (pct_b, bn.replace(" - KL", ""))
                    if v_worst is None or pct_b < v_worst[0]:
                        v_worst = (pct_b, bn.replace(" - KL", ""))
                else:
                    v_unharvested_n = v_unharvested_n + 1
                    v_unharvested_est = v_unharvested_est + est_kg_b

            season_vitals.append({
                "name": ce_r.name,
                "label": ce_r.season_name,
                "scope": ("live from " + str(ce_r.harvest_start_date)) if ce_r.harvest_start_date else ("calendar year " + str(ce_r.harvest_year or "-")),
                "kpis": {
                    "est_total_kg": round(v_tot_est),
                    "act_total_kg": round(v_tot_act),
                    "perf_pct": round(v_tot_act / v_tot_est * 100, 1) if v_tot_est else 0.0,
                    "variance_kg": round(v_tot_act - v_tot_est),
                    "blocks_estimated": len(v_est_rows),
                    "blocks_harvested": v_harvested_n,
                    "unharvested_n": v_unharvested_n,
                    "unharvested_est_kg": round(v_unharvested_est),
                    "best_block": v_best[1] if v_best else "-",
                    "best_pct": v_best[0] if v_best else 0.0,
                    "worst_block": v_worst[1] if v_worst else "-",
                    "worst_pct": v_worst[0] if v_worst else 0.0,
                },
            })

        sv_rank = {}
        for yr, rk, nm, lbl in ce_ranked:
            sv_rank[nm] = (yr, rk)
        sv_pairs = []
        svix = 0
        for s in season_vitals:
            yr_r = sv_rank.get(s["name"], (0, 0))
            sv_pairs.append(((0 - yr_r[0]), (0 - yr_r[1]), svix, s))
            svix = svix + 1
        sv_pairs.sort()
        resp["season_vitals"] = [p[3] for p in sv_pairs]

        # --- cumulative vital signs, one per year — same double-count-safe
        #     methodology as the overview tab's Annual cumulative table:
        #     estimate is additive across a year's harvests, actual is one
        #     unified year-level query (not a sum of the season rows above,
        #     which can share overlapping date windows). ---
        cv_years = {}
        for r in ce_rows:
            cv_years[r.harvest_year or 0] = True
        cv_pairs = []
        for yr in cv_years:
            cv_est_row = frappe.db.sql(
                """SELECT COALESCE(SUM(ceb.est_kg), 0) AS kg
                   FROM `tabCrop Estimate Block` ceb
                   JOIN `tabCrop Estimate` ce ON ceb.parent = ce.name
                   WHERE ce.harvest_year = %s""",
                (yr,), as_dict=True)
            cv_est_kg = float(cv_est_row[0].kg or 0) if cv_est_row else 0.0
            cv_act_row = frappe.db.sql(
                "SELECT COUNT(*) AS n FROM `tabCrate Allocation` WHERE YEAR(allocated_at) = %s",
                (yr,), as_dict=True)
            cv_act_kg = int(cv_act_row[0].n or 0) * 18.0 if cv_act_row else 0.0
            cv_pairs.append((0 - yr, {
                "year": yr,
                "kpis": {
                    "est_total_kg": round(cv_est_kg),
                    "act_total_kg": round(cv_act_kg),
                    "perf_pct": round(cv_act_kg / cv_est_kg * 100, 1) if cv_est_kg else 0.0,
                    "variance_kg": round(cv_act_kg - cv_est_kg),
                },
            }))
        cv_pairs.sort()
        resp["cumulative_vitals"] = [p[1] for p in cv_pairs]

        # --- ocean logistics: real Avocado Dispatch Form data (submitted only).
        #     No fabricated ETAs/status — eta_destination is never populated in
        #     this data, so it is shown as "—" rather than invented. Routing
        #     groups come from the real transhipment field, normalized only for
        #     whitespace/case/punctuation (not re-categorized). ---
        dsp_rows = frappe.db.sql(
            """SELECT name, status, container_no, shipping_line, vessel_route,
                      transhipment, destination, port_of_discharge,
                      etd_lokitela_orchards, etd_mombasa, eta_destination,
                      total_pallets, total_net_kg
               FROM `tabAvocado Dispatch Form`
               WHERE docstatus = 1
               ORDER BY COALESCE(etd_mombasa, etd_lokitela_orchards) DESC, name DESC""",
            as_dict=True,
        )
        route_groups = {}
        for r in dsp_rows:
            raw = (r.transhipment or "").strip()
            norm = " ".join(raw.upper().replace("/", " ").split())
            key = norm if norm else "Direct / no transhipment"
            g = route_groups.get(key)
            if g is None:
                g = {"route": key, "containers": 0, "pallets": 0, "net_kg": 0.0}
                route_groups[key] = g
            g["containers"] = g["containers"] + 1
            g["pallets"] = g["pallets"] + int(r.total_pallets or 0)
            g["net_kg"] = g["net_kg"] + float(r.total_net_kg or 0)
        route_pairs = [(g["containers"], g["route"], g) for g in route_groups.values()]
        route_pairs.sort(reverse=True)
        route_list = [p[2] for p in route_pairs]

        bl_rows = []
        for r in dsp_rows[:200]:
            bl_rows.append({
                "container": (r.container_no or "-").strip(),
                "shipping_line": r.shipping_line,
                "route": r.vessel_route,
                "transhipment": r.transhipment or "Direct",
                "destination": r.destination,
                "status": r.status,
                "etd_mombasa": str(r.etd_mombasa) if r.etd_mombasa else None,
                "eta_destination": str(r.eta_destination) if r.eta_destination else None,
            })

        resp["logistics"] = {
            "containers": len(dsp_rows),
            "routes": route_list,
            "bls": bl_rows,
            "bls_capped": len(dsp_rows) > len(bl_rows),
        }


    # ---------------------------------------------------------------
    # DATA ISSUES  (live audit of gaps per section)
    # ---------------------------------------------------------------
    elif tab == "dataissues":
        issues = []

        # -- Pallets --
        disp = frappe.db.count("Pallet Record", {"status": "Dispatched"})
        pchecks = [("container_ref", "container link"), ("invoice_no", "invoice link"),
                   ("cultivar", "cultivar"), ("dry_matter_pct", "dry matter %"),
                   ("smartfresh_rate", "SmartFresh rate"), ("cold_room", "cold room"),
                   ("size", "count size"), ("packed_at", "packed date"),
                   ("grn_number", "GRN number")]
        for fld, lbl in pchecks:
            n = frappe.db.sql("""
                SELECT COUNT(*) FROM `tabPallet Record`
                WHERE status='Dispatched' AND (`%s` IS NULL OR `%s`='' OR `%s`=0)
            """ % (fld, fld, fld))[0][0]
            if n > 0:
                issues.append({"section": "Pallets", "field": lbl, "missing": n,
                               "of": disp, "pct": round(n / disp * 100, 0) if disp else 0})

        # dispatched pallets not on any dispatch form
        orphan = frappe.db.sql("""
            SELECT COUNT(*) FROM `tabPallet Record` pr
            WHERE pr.status='Dispatched'
              AND pr.name NOT IN (SELECT pallet FROM `tabAvocado Dispatch Pallet` WHERE pallet IS NOT NULL)
        """)[0][0]
        if orphan > 0:
            issues.append({"section": "Pallets", "field": "dispatched but on NO dispatch form",
                           "missing": orphan, "of": disp, "pct": round(orphan / disp * 100, 0) if disp else 0})

        # -- Dispatch forms --
        fcount = frappe.db.count("Avocado Dispatch Form")
        for fld, lbl in [("container_no", "container number"), ("destination", "destination"),
                         ("proforma_invoice", "proforma link"), ("eta_destination", "ETA destination")]:
            n = frappe.db.sql("""
                SELECT COUNT(*) FROM `tabAvocado Dispatch Form`
                WHERE `%s` IS NULL OR `%s`='' OR `%s`=0
            """ % (fld, fld, fld))[0][0]
            if n > 0:
                issues.append({"section": "Containers", "field": lbl, "missing": n,
                               "of": fcount, "pct": round(n / fcount * 100, 0) if fcount else 0})

        # -- Proforma --
        picount = frappe.db.count("Avocado Proforma Invoice")
        for fld, lbl in [("container_no", "container number"), ("invoice_no", "invoice number"),
                         ("customer", "customer")]:
            n = frappe.db.sql("""
                SELECT COUNT(*) FROM `tabAvocado Proforma Invoice`
                WHERE `%s` IS NULL OR `%s`=''
            """ % (fld, fld))[0][0]
            if n > 0:
                issues.append({"section": "Invoicing", "field": lbl, "missing": n,
                               "of": picount, "pct": round(n / picount * 100, 0) if picount else 0})

        # -- Quality --
        qcount = frappe.db.count("Avocado Quality Inspection")
        for fld, lbl in [("crate_id", "crate link (blocks block-attribution)"),
                         ("harvest_delivery_note", "HDN link"), ("inspector", "inspector")]:
            n = frappe.db.sql("""
                SELECT COUNT(*) FROM `tabAvocado Quality Inspection`
                WHERE `%s` IS NULL OR `%s`=''
            """ % (fld, fld))[0][0]
            if n > 0:
                issues.append({"section": "Quality", "field": lbl, "missing": n,
                               "of": qcount, "pct": round(n / qcount * 100, 0) if qcount else 0})

        # -- Crates --
        ccount = frappe.db.count("Crate Allocation")
        for fld, lbl in [("harvestor", "harvestor"), ("released_at", "released date"),
                         ("batch_id_ref", "batch reference"), ("block_ref", "block")]:
            n = frappe.db.sql("""
                SELECT COUNT(*) FROM `tabCrate Allocation`
                WHERE `%s` IS NULL OR `%s`=''
            """ % (fld, fld))[0][0]
            if n > 0:
                issues.append({"section": "Crates", "field": lbl, "missing": n,
                               "of": ccount, "pct": round(n / ccount * 100, 0) if ccount else 0})

        # -- Sections (unmapped blocks) --
        unmapped = frappe.db.sql("""
            SELECT COUNT(*) FROM `tabWarehouse`
            WHERE custom_farm='Lokitela' AND is_group=0
              AND (parent_warehouse IS NULL OR parent_warehouse NOT LIKE '%%HA_SECTION%%')
        """)[0][0]
        if unmapped > 0:
            total_blocks = frappe.db.count("Warehouse", {"custom_farm": "Lokitela", "is_group": 0})
            issues.append({"section": "Sections", "field": "blocks not mapped to a HA section",
                           "missing": unmapped, "of": total_blocks,
                           "pct": round(unmapped / total_blocks * 100, 0) if total_blocks else 0})

        # rank: highest % first, then highest count
        ipairs = []
        iix = 0
        for row in issues:
            ipairs.append((row["pct"], row["missing"], iix, row))
            iix = iix + 1
        ipairs = sorted(ipairs, reverse=True)
        issues = []
        for p in ipairs:
            issues.append(p[3])

        resp["issues"] = issues
        resp["issue_count"] = len(issues)


    # ---------------------------------------------------------------
    # META  (data date span for default range)
    # ---------------------------------------------------------------
    elif tab == "meta":
        r = frappe.db.sql("SELECT MIN(packed_at), MAX(packed_at) FROM `tabPallet Record`")[0]
        resp["span"] = {"min": str(r[0])[0:10], "max": str(r[1])[0:10]}


    frappe.response["message"] = resp
