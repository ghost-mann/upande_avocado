"""Ported from Server Script 'avocado.post_harvest_dashboard' (v15 kaitet-group, modified 2026-06-15)."""

import frappe


def _avocado_invoice_lines():
    from upande_avocado.stock.settings import get_settings

    st = get_settings()
    codes = {"Avocado", st.reject_item, *st.carton_items.values()} - {None, ""}
    in_list = ", ".join(frappe.db.escape(c) for c in sorted(codes))
    return (
        "(SELECT parent, SUM(qty) AS qty FROM `tabSales Invoice Item` "
        f"WHERE item_code IN ({in_list}) GROUP BY parent)"
    )


@frappe.whitelist()
def post_harvest_dashboard():
    # Avocado Post Harvest Dashboard
    # api_method: upande_avocado.post_harvest_dashboard

    try:
        # One row per invoice (summed avocado lines), so invoice totals are never multiplied by its
        # line count. Avocado items: the old 'Avocado' plus the stock-flow carton and reject items.
        AVO_SII = _avocado_invoice_lines()
        tab = (frappe.form_dict.get("tab") or "overview").strip()
        today = str(frappe.utils.nowdate())
        from_date = frappe.form_dict.get("from_date") or today
        to_date = frappe.form_dict.get("to_date") or today
        block = (frappe.form_dict.get("block") or "").strip()
        rng = (from_date, to_date)
        KG_PER_CRATE = 18

        out = {"tab": tab, "from_date": from_date, "to_date": to_date}

        # ─────────────────────── OVERVIEW (Director summary) ───────────────────
        if tab == "overview":
            # ── Headline kg: planned (season) vs actual EXPORT (packed pallets) ──
            planned = frappe.db.sql("""
                SELECT COALESCE(SUM(ceb.est_kg),0) AS kg
                FROM `tabCrop Estimate Block` ceb
                INNER JOIN `tabCrop Estimate` ce ON ce.name = ceb.parent
                WHERE ce.harvest_year = YEAR(CURDATE()) AND ce.docstatus < 2""", as_dict=True)

            pal = frappe.db.sql("""
                SELECT SUM(CASE WHEN status='In Storage' THEN 1 ELSE 0 END) AS in_storage,
                       COALESCE(SUM(CASE WHEN status='In Storage' THEN net_weight_kg END),0) AS in_storage_kg,
                       SUM(CASE WHEN status='Dispatched' THEN 1 ELSE 0 END) AS dispatched,
                       COALESCE(SUM(CASE WHEN status='Dispatched' THEN net_weight_kg END),0) AS dispatched_kg,
                       COALESCE(SUM(CASE WHEN status IN ('In Storage','Dispatched') THEN net_weight_kg END),0) AS export_kg
                FROM `tabPallet Record`""", as_dict=True)

            containers = frappe.db.sql("""
                SELECT COUNT(DISTINCT container_no) AS c
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 AND IFNULL(container_no,'') != ''""", as_dict=True)

            pi = frappe.db.sql("""SELECT COUNT(*) AS c, COALESCE(SUM(total_value),0) AS v,
                COALESCE(SUM(net_kgs),0) AS kg FROM `tabAvocado Proforma Invoice` WHERE docstatus < 2""", as_dict=True)

            si = frappe.db.sql(f"""
                SELECT COUNT(DISTINCT si.name) AS c,
                       COALESCE(SUM(si.grand_total),0) AS total,
                       COALESCE(SUM(si.outstanding_amount),0) AS outstanding
                FROM `tabSales Invoice` si
                INNER JOIN {AVO_SII} sii ON sii.parent = si.name
                WHERE si.docstatus < 2""", as_dict=True)

            # ── Crop Estimate vs Actual — per block YTD (crates), retained for donut ──
            est = frappe.db.sql("""
                SELECT ceb.block AS block, COALESCE(SUM(ceb.est_crates),0) AS est_crates,
                       COALESCE(SUM(ceb.est_kg),0) AS est_kg
                FROM `tabCrop Estimate Block` ceb
                INNER JOIN `tabCrop Estimate` ce ON ce.name = ceb.parent
                WHERE ce.harvest_year = YEAR(CURDATE()) AND ce.docstatus < 2
                GROUP BY ceb.block""", as_dict=True)
            ytd_block = frappe.db.sql("""
                SELECT block_ref AS block, COUNT(*) AS actual
                FROM `tabCrate Allocation`
                WHERE YEAR(allocated_at) = YEAR(CURDATE()) AND IFNULL(block_ref,'') != ''
                GROUP BY block_ref""", as_dict=True)
            est_map = {r.block: float(r.est_crates or 0) for r in est if r.block}
            est_kg_map = {r.block: float(r.est_kg or 0) for r in est if r.block}
            act_block_map = {r.block: int(r.actual or 0) for r in ytd_block if r.block}
            all_blocks = sorted(set(list(est_map.keys()) + list(act_block_map.keys())))
            estimate_vs_actual = []
            for b in all_blocks:
                e = int(round(est_map.get(b, 0)))
                a = act_block_map.get(b, 0)
                pct = round(a * 100.0 / e, 1) if e else None
                estimate_vs_actual.append({"block": b, "estimate": e, "actual": a, "pct": pct,
                                           "est_kg": int(round(est_kg_map.get(b, 0)))})

            # ── Dispatch by destination (respects date filter) — for donut ──
            disp_dest = frappe.db.sql("""
                SELECT destination,
                       COUNT(DISTINCT container_no) AS containers,
                       COALESCE(SUM(total_net_kg),0) AS net_kg
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 AND IFNULL(destination,'') != ''
                  AND DATE(issue_date) BETWEEN %s AND %s
                GROUP BY destination ORDER BY net_kg DESC""", rng, as_dict=True)

            # ── Dispatch summary: week x destination (respects date filter) — for table ──
            disp_sum = frappe.db.sql("""
                SELECT WEEK(issue_date, 3) AS week_no, destination,
                       COALESCE(SUM(total_cartons_4kg),0)  AS c4kg,
                       COALESCE(SUM(total_cartons_10kg),0) AS c10kg,
                       COALESCE(SUM(total_cartons),0)      AS total_boxes,
                       COALESCE(SUM(total_net_kg),0)       AS net_kg,
                       COUNT(DISTINCT container_no)        AS containers
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 AND IFNULL(destination,'') != ''
                  AND DATE(issue_date) BETWEEN %s AND %s
                GROUP BY WEEK(issue_date, 3), destination
                ORDER BY week_no, destination""", rng, as_dict=True)

            out["kpis"] = {
                "planned_kg": float(planned[0].kg if planned else 0),
                "actual_export_kg": float(pal[0].export_kg or 0 if pal else 0),
                "containers_to_date": int(containers[0].c if containers else 0),
                "pallets_in_storage": int(pal[0].in_storage or 0 if pal else 0),
                "pallets_in_storage_kg": float(pal[0].in_storage_kg or 0 if pal else 0),
                "pallets_dispatched": int(pal[0].dispatched or 0 if pal else 0),
                "pallets_dispatched_kg": float(pal[0].dispatched_kg or 0 if pal else 0),
                "proforma_count": int(pi[0].c if pi else 0),
                "proforma_value": float(pi[0].v if pi else 0),
                "proforma_kg": float(pi[0].kg if pi else 0),
                "non_export_invoices_count": int(si[0].c if si else 0),
                "non_export_invoices_total": float(si[0].total if si else 0),
                "non_export_invoices_outstanding": float(si[0].outstanding if si else 0),
            }
            out["estimate_vs_actual"] = estimate_vs_actual
            out["dispatch_by_destination"] = [
                {"destination": r.destination, "containers": int(r.containers or 0), "net_kg": float(r.net_kg or 0)}
                for r in disp_dest]
            out["dispatch_summary"] = [
                {"week_no": int(r.week_no) if r.week_no is not None else 0, "destination": r.destination,
                 "c4kg": int(r.c4kg or 0), "c10kg": int(r.c10kg or 0), "total_boxes": int(r.total_boxes or 0),
                 "net_kg": float(r.net_kg or 0), "containers": int(r.containers or 0)}
                for r in disp_sum]

            # ── Drilldown breakdowns (cumulative, match each KPI's scope) ──
            containers_list = frappe.db.sql("""
                SELECT container_no, destination,
                       COALESCE(total_net_kg,0) AS net_kg, issue_date
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 AND IFNULL(container_no,'') != ''
                ORDER BY issue_date DESC, container_no""", as_dict=True)
            pallets_by_coldroom = frappe.db.sql("""
                SELECT IFNULL(cold_room,'(none)') AS cold_room,
                       SUM(CASE WHEN status='In Storage' THEN 1 ELSE 0 END) AS in_storage,
                       COALESCE(SUM(CASE WHEN status='In Storage' THEN net_weight_kg END),0) AS in_storage_kg,
                       SUM(CASE WHEN status='Dispatched' THEN 1 ELSE 0 END) AS dispatched,
                       COALESCE(SUM(CASE WHEN status='Dispatched' THEN net_weight_kg END),0) AS dispatched_kg
                FROM `tabPallet Record`
                GROUP BY cold_room ORDER BY in_storage_kg DESC""", as_dict=True)
            proforma_list = frappe.db.sql("""
                SELECT name, COALESCE(net_kgs,0) AS net_kg, COALESCE(total_value,0) AS value
                FROM `tabAvocado Proforma Invoice` WHERE docstatus < 2
                ORDER BY creation DESC LIMIT 200""", as_dict=True)
            non_export_list = frappe.db.sql(f"""
                SELECT si.name AS name, MAX(si.customer_name) AS customer,
                       MAX(si.grand_total) AS total, MAX(si.outstanding_amount) AS outstanding
                FROM `tabSales Invoice` si
                INNER JOIN {AVO_SII} sii ON sii.parent = si.name
                WHERE si.docstatus < 2 GROUP BY si.name ORDER BY MAX(si.posting_date) DESC LIMIT 200""", as_dict=True)

            out["drills"] = {
                "containers": [dict(r) for r in containers_list],
                "pallets_by_coldroom": [dict(r) for r in pallets_by_coldroom],
                "proforma": [dict(r) for r in proforma_list],
                "non_export": [dict(r) for r in non_export_list],
            }

        # ─────────────────────── HARVESTING ───────────────────────
        elif tab == "harvesting":
            h_params = [from_date, to_date]
            h_block = ""
            if block:
                h_block = " AND ca.block_ref = %s"
                h_params.append(block)

            totals = frappe.db.sql("""
                SELECT COUNT(*) AS crates, COUNT(DISTINCT ca.team_id) AS teams,
                       COUNT(DISTINCT ca.block_ref) AS blocks
                FROM `tabCrate Allocation` ca
                WHERE DATE(ca.allocated_at) BETWEEN %s AND %s""" + h_block, h_params, as_dict=True)
            t = totals[0] if totals else {}

            ytd = frappe.db.sql("""SELECT COUNT(*) AS c FROM `tabCrate Allocation`
                WHERE YEAR(allocated_at) = YEAR(CURDATE())""", as_dict=True)

            by_block = frappe.db.sql("""
                SELECT ca.block_ref AS block, COUNT(*) AS crates, COUNT(DISTINCT ca.team_id) AS teams,
                       SUM(CASE WHEN ca.status IN ('In Field','Filling','Full','Ready for Collection') THEN 1 ELSE 0 END) AS in_field,
                       SUM(CASE WHEN ca.status IN ('Released','In Transit') THEN 1 ELSE 0 END) AS on_road,
                       SUM(CASE WHEN ca.status IN ('Received','Returned') THEN 1 ELSE 0 END) AS at_pack
                FROM `tabCrate Allocation` ca
                WHERE DATE(ca.allocated_at) BETWEEN %s AND %s""" + h_block + """
                  AND IFNULL(ca.block_ref, '') != ''
                GROUP BY ca.block_ref ORDER BY crates DESC""", h_params, as_dict=True)
            # Add approx kg
            for r in by_block:
                r["approx_kg"] = int(r.get("crates") or 0) * KG_PER_CRATE

            by_team = frappe.db.sql("""
                SELECT ca.team_id, ht.team_number,
                       IFNULL(e.employee_name, ht.team_leader) AS leader,
                       COUNT(*) AS crates, COUNT(DISTINCT ca.block_ref) AS blocks
                FROM `tabCrate Allocation` ca
                LEFT JOIN `tabHarvest Team` ht ON ht.name = ca.team_id
                LEFT JOIN `tabEmployee` e ON e.name = ht.team_leader
                WHERE DATE(ca.allocated_at) BETWEEN %s AND %s""" + h_block + """
                  AND IFNULL(ca.team_id, '') != ''
                GROUP BY ca.team_id, ht.team_number, e.employee_name, ht.team_leader
                ORDER BY crates DESC LIMIT 50""", h_params, as_dict=True)
            for r in by_team:
                r["approx_kg"] = int(r.get("crates") or 0) * KG_PER_CRATE

            period_crates = int(t.get("crates") or 0)
            ytd_crates = int(ytd[0].c if ytd else 0)

            out["kpis"] = {"period_crates": period_crates,
                           "ytd_crates": ytd_crates,
                           "approx_kg": period_crates * KG_PER_CRATE,
                           "teams": int(t.get("teams") or 0),
                           "blocks": int(t.get("blocks") or 0)}
            out["by_block"] = list(by_block)
            out["by_team"] = list(by_team)

        # ─────────────────────── DELIVERY NOTES ───────────────────────
        elif tab == "delivery_notes":
            # Use crate counts from Crate Allocation (allocated to each HDN via batch_id_ref)
            # then approx_kg = crates * 18
            totals = frappe.db.sql("""
                SELECT COUNT(DISTINCT hdn.name) AS dns,
                       COUNT(DISTINCT hdn.block) AS blocks,
                       COUNT(ca.name) AS crates
                FROM `tabHarvest Delivery Note` hdn
                LEFT JOIN `tabCrate Allocation` ca ON ca.batch_id_ref = hdn.name
                WHERE DATE(hdn.creation) BETWEEN %s AND %s AND hdn.docstatus < 2""", rng, as_dict=True)
            t = totals[0] if totals else {}
            crates = int(t.get("crates") or 0)

            by_status = frappe.db.sql("""
                SELECT IFNULL(hdn.status,'—') AS status, COUNT(DISTINCT hdn.name) AS dns,
                       COUNT(ca.name) AS crates
                FROM `tabHarvest Delivery Note` hdn
                LEFT JOIN `tabCrate Allocation` ca ON ca.batch_id_ref = hdn.name
                WHERE DATE(hdn.creation) BETWEEN %s AND %s AND hdn.docstatus < 2
                GROUP BY hdn.status ORDER BY dns DESC""", rng, as_dict=True)
            for r in by_status:
                r["approx_kg"] = int(r.get("crates") or 0) * KG_PER_CRATE

            by_block = frappe.db.sql("""
                SELECT hdn.block AS block, COUNT(DISTINCT hdn.name) AS dns,
                       COUNT(ca.name) AS crates
                FROM `tabHarvest Delivery Note` hdn
                LEFT JOIN `tabCrate Allocation` ca ON ca.batch_id_ref = hdn.name
                WHERE DATE(hdn.creation) BETWEEN %s AND %s AND hdn.docstatus < 2
                  AND IFNULL(hdn.block,'') != ''
                GROUP BY hdn.block ORDER BY crates DESC LIMIT 30""", rng, as_dict=True)
            for r in by_block:
                r["approx_kg"] = int(r.get("crates") or 0) * KG_PER_CRATE

            out["kpis"] = {"dns": int(t.get("dns") or 0),
                           "crates": crates,
                           "approx_kg": crates * KG_PER_CRATE,
                           "blocks": int(t.get("blocks") or 0)}
            out["by_status"] = list(by_status)
            out["by_block"] = list(by_block)

        # ─────────────────────── RECEIVING / GRN ───────────────────────
        elif tab in ("receiving", "grn"):
            # Derive crate counts from Crate Allocation (joined via HDN)
            totals = frappe.db.sql("""
                SELECT COUNT(DISTINCT grn.name) AS grns,
                       COUNT(DISTINCT grn.block) AS blocks,
                       COUNT(ca.name) AS crates
                FROM `tabGoods Receipt Note` grn
                LEFT JOIN `tabCrate Allocation` ca
                  ON ca.batch_id_ref = grn.harvest_delivery_note
                WHERE DATE(grn.received_at) BETWEEN %s AND %s AND grn.docstatus < 2""", rng, as_dict=True)
            t = totals[0] if totals else {}
            crates = int(t.get("crates") or 0)

            ytd = frappe.db.sql("""
                SELECT COUNT(DISTINCT grn.name) AS grns, COUNT(ca.name) AS crates
                FROM `tabGoods Receipt Note` grn
                LEFT JOIN `tabCrate Allocation` ca ON ca.batch_id_ref = grn.harvest_delivery_note
                WHERE YEAR(grn.received_at) = YEAR(CURDATE()) AND grn.docstatus < 2""", as_dict=True)

            by_status = frappe.db.sql("""
                SELECT IFNULL(grn.status,'—') AS status,
                       COUNT(DISTINCT grn.name) AS grns,
                       COUNT(ca.name) AS crates
                FROM `tabGoods Receipt Note` grn
                LEFT JOIN `tabCrate Allocation` ca ON ca.batch_id_ref = grn.harvest_delivery_note
                WHERE DATE(grn.received_at) BETWEEN %s AND %s AND grn.docstatus < 2
                GROUP BY grn.status ORDER BY grns DESC""", rng, as_dict=True)
            for r in by_status:
                r["approx_kg"] = int(r.get("crates") or 0) * KG_PER_CRATE

            by_block = frappe.db.sql("""
                SELECT grn.block AS block,
                       COUNT(DISTINCT grn.name) AS grns,
                       COUNT(ca.name) AS crates
                FROM `tabGoods Receipt Note` grn
                LEFT JOIN `tabCrate Allocation` ca ON ca.batch_id_ref = grn.harvest_delivery_note
                WHERE DATE(grn.received_at) BETWEEN %s AND %s AND grn.docstatus < 2
                  AND IFNULL(grn.block,'') != ''
                GROUP BY grn.block ORDER BY crates DESC LIMIT 30""", rng, as_dict=True)
            for r in by_block:
                r["approx_kg"] = int(r.get("crates") or 0) * KG_PER_CRATE

            out["kpis"] = {"grns": int(t.get("grns") or 0),
                           "crates": crates,
                           "approx_kg": crates * KG_PER_CRATE,
                           "blocks": int(t.get("blocks") or 0),
                           "ytd_grns": int(ytd[0].grns if ytd else 0),
                           "ytd_crates": int(ytd[0].crates if ytd else 0)}
            out["by_status"] = list(by_status)
            out["by_block"] = list(by_block)

        # ─────────────────────── QUALITY ───────────────────────
        elif tab == "quality":
            totals = frappe.db.sql("""
                SELECT COUNT(*) AS inspections,
                       COALESCE(SUM(fruit_count_total),0) AS fruits,
                       COALESCE(SUM(fruit_count_ok),0) AS ok_fruits,
                       COALESCE(SUM(fruit_count_rejects),0) AS rej_fruits,
                       COALESCE(SUM(total_weight_g)/1000.0,0) AS total_kg,
                       COALESCE(SUM(reject_weight_g)/1000.0,0) AS reject_kg
                FROM `tabAvocado Quality Inspection`
                WHERE DATE(inspected_at) BETWEEN %s AND %s""", rng, as_dict=True)
            t = totals[0] if totals else {}

            by_inspector = frappe.db.sql("""
                SELECT IFNULL(IFNULL(e.employee_name, u.full_name), qi.inspector) AS inspector,
                       COUNT(*) AS inspections,
                       COALESCE(SUM(qi.fruit_count_rejects),0) AS rejects,
                       COALESCE(SUM(qi.fruit_count_total),0) AS fruits
                FROM `tabAvocado Quality Inspection` qi
                LEFT JOIN `tabEmployee` e ON e.name = qi.inspector
                LEFT JOIN `tabUser` u ON u.name = qi.inspector
                WHERE DATE(qi.inspected_at) BETWEEN %s AND %s
                GROUP BY qi.inspector, e.employee_name, u.full_name
                ORDER BY inspections DESC LIMIT 20""", rng, as_dict=True)

            by_block = frappe.db.sql("""
                SELECT IFNULL(hdn.block,'—') AS block,
                       COUNT(qi.name) AS inspections,
                       COALESCE(SUM(qi.fruit_count_rejects),0) AS rejects,
                       COALESCE(SUM(qi.fruit_count_total),0) AS fruits
                FROM `tabAvocado Quality Inspection` qi
                LEFT JOIN `tabHarvest Delivery Note` hdn ON hdn.name = qi.harvest_delivery_note
                WHERE DATE(qi.inspected_at) BETWEEN %s AND %s
                GROUP BY hdn.block ORDER BY rejects DESC LIMIT 30""", rng, as_dict=True)

            fruits = float(t.get("fruits") or 0)
            rej = float(t.get("rej_fruits") or 0)
            rej_rate = round(rej / fruits * 100, 2) if fruits else None

            out["kpis"] = {"inspections": int(t.get("inspections") or 0),
                           "fruits": int(t.get("fruits") or 0),
                           "rejects": int(t.get("rej_fruits") or 0),
                           "rej_rate": rej_rate,
                           "reject_kg": float(t.get("reject_kg") or 0)}
            out["by_inspector"] = list(by_inspector)
            out["by_block"] = list(by_block)

        # ─────────────────────── NON-EXPORT (stub) ───────────────────────
        elif tab == "non_export":
            out["stub"] = True
            out["message"] = "Non-Export tracking is coming soon — distinct from Quality rejects, " \
                             "this will track fruit graded out at the packhouse."

        # ─────────────────────── PALLETS ───────────────────────
        elif tab == "pallets":
            totals = frappe.db.sql("""
                SELECT SUM(CASE WHEN status = 'In Storage' THEN 1 ELSE 0 END) AS in_storage,
                       SUM(CASE WHEN status = 'Dispatched' THEN 1 ELSE 0 END) AS dispatched,
                       SUM(CASE WHEN status = 'Available' THEN 1 ELSE 0 END) AS available,
                       COALESCE(SUM(CASE WHEN status = 'In Storage' THEN net_weight_kg END),0) AS in_storage_kg,
                       COALESCE(SUM(CASE WHEN status = 'Dispatched' THEN net_weight_kg END),0) AS dispatched_kg,
                       COALESCE(SUM(CASE WHEN status = 'In Storage' THEN box_count END),0) AS in_storage_boxes
                FROM `tabPallet Record`""", as_dict=True)
            t = totals[0] if totals else {}

            by_warehouse = frappe.db.sql("""
                SELECT cold_room AS warehouse, COUNT(*) AS pallets,
                       COALESCE(SUM(net_weight_kg),0) AS kg, COALESCE(SUM(box_count),0) AS boxes
                FROM `tabPallet Record`
                WHERE status = 'In Storage' AND cold_room IS NOT NULL AND cold_room != ''
                GROUP BY cold_room ORDER BY cold_room""", as_dict=True)

            size_mix = frappe.db.sql("""
                SELECT size, COUNT(*) AS pallets, COALESCE(SUM(box_count),0) AS boxes,
                       COALESCE(SUM(net_weight_kg),0) AS kg
                FROM `tabPallet Record`
                WHERE status = 'In Storage' AND size IS NOT NULL AND size != ''
                GROUP BY size ORDER BY size""", as_dict=True)

            out["kpis"] = {"in_storage": int(t.get("in_storage") or 0),
                           "dispatched": int(t.get("dispatched") or 0),
                           "available": int(t.get("available") or 0),
                           "in_storage_kg": float(t.get("in_storage_kg") or 0),
                           "dispatched_kg": float(t.get("dispatched_kg") or 0),
                           "in_storage_boxes": int(t.get("in_storage_boxes") or 0)}
            out["by_warehouse"] = list(by_warehouse)
            out["size_mix"] = list(size_mix)

        # ─────────────────────── PALLET ALLOCATION ───────────────────────
        elif tab == "pallet_allocation":
            totals = frappe.db.sql("""
                SELECT COUNT(*) AS total,
                       COUNT(DISTINCT consignee) AS consignees,
                       MAX(allocated_at) AS last_at
                FROM `tabPallet Allocation` WHERE docstatus < 2""", as_dict=True)
            t = totals[0] if totals else {}

            period = frappe.db.sql("""SELECT COUNT(*) AS total
                FROM `tabPallet Allocation`
                WHERE DATE(allocated_at) BETWEEN %s AND %s AND docstatus < 2""", rng, as_dict=True)

            by_consignee = frappe.db.sql("""
                SELECT IFNULL(consignee_name, consignee) AS consignee,
                       COUNT(*) AS allocations
                FROM `tabPallet Allocation`
                WHERE docstatus < 2 AND IFNULL(consignee,'') != ''
                GROUP BY consignee, consignee_name ORDER BY allocations DESC LIMIT 20""", as_dict=True)

            # pallet count per allocation (from child table)
            pallets_per_alloc = frappe.db.sql("""
                SELECT pa.name AS allocation,
                       IFNULL(pa.consignee_name, pa.consignee) AS consignee,
                       pa.status, pa.allocated_at,
                       IFNULL(u.full_name, pa.allocated_by) AS allocated_by,
                       (SELECT COUNT(*) FROM `tabPallet Allocation Item` pai WHERE pai.parent = pa.name) AS pallet_count
                FROM `tabPallet Allocation` pa
                LEFT JOIN `tabUser` u ON u.name = pa.allocated_by
                WHERE pa.docstatus < 2
                ORDER BY pa.allocated_at DESC LIMIT 30""", as_dict=True)

            out["kpis"] = {"total": int(t.get("total") or 0),
                           "consignees": int(t.get("consignees") or 0),
                           "period": int(period[0].total if period else 0)}
            out["by_consignee"] = list(by_consignee)
            out["allocations"] = list(pallets_per_alloc)

        # ─────────────────────── PROFORMA INVOICE ───────────────────────
        elif tab == "proforma":
            all_t = frappe.db.sql("""
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(total_cartons),0) AS cartons,
                       COALESCE(SUM(net_kgs),0) AS net_kg,
                       COALESCE(SUM(gross_kgs),0) AS gross_kg,
                       COALESCE(SUM(total_value),0) AS value,
                       COALESCE(SUM(total_fob),0) AS fob,
                       COALESCE(SUM(freight_value),0) AS freight,
                       COALESCE(SUM(insurance_cost),0) AS insurance
                FROM `tabAvocado Proforma Invoice` WHERE docstatus < 2""", as_dict=True)
            a = all_t[0] if all_t else {}

            by_customer = frappe.db.sql("""
                SELECT customer, COUNT(*) AS pis,
                       COALESCE(SUM(net_kgs),0) AS net_kg,
                       COALESCE(SUM(total_cartons),0) AS cartons,
                       COALESCE(SUM(total_value),0) AS value
                FROM `tabAvocado Proforma Invoice`
                WHERE docstatus < 2 AND IFNULL(customer,'') != ''
                GROUP BY customer ORDER BY value DESC LIMIT 20""", as_dict=True)

            by_shipping_line = frappe.db.sql("""
                SELECT shipping_line, COUNT(*) AS pis,
                       COALESCE(SUM(net_kgs),0) AS net_kg
                FROM `tabAvocado Proforma Invoice`
                WHERE docstatus < 2 AND IFNULL(shipping_line,'') != ''
                GROUP BY shipping_line ORDER BY pis DESC LIMIT 15""", as_dict=True)

            invoices = frappe.db.sql("""
                SELECT name, invoice_no, invoice_date, customer, container_no, container_type,
                       shipping_line, voyage_no, port_of_loading, port_of_entry,
                       total_cartons, net_kgs, gross_kgs, total_fob, total_value,
                       freight_value, insurance_cost, etd_msa, eta_pod
                FROM `tabAvocado Proforma Invoice`
                WHERE docstatus < 2 ORDER BY invoice_date DESC LIMIT 30""", as_dict=True)

            out["kpis"] = {"total": int(a.get("total") or 0),
                           "cartons": int(a.get("cartons") or 0),
                           "net_kg": float(a.get("net_kg") or 0),
                           "value": float(a.get("value") or 0),
                           "fob": float(a.get("fob") or 0),
                           "freight": float(a.get("freight") or 0)}
            out["by_customer"] = list(by_customer)
            out["by_shipping_line"] = list(by_shipping_line)
            out["invoices"] = list(invoices)

        # ─────────────────────── NON-EXPORT INVOICES ───────────────────────
        elif tab == "non_export_invoices":
            totals = frappe.db.sql(f"""
                SELECT COUNT(DISTINCT si.name) AS invoices,
                       COALESCE(SUM(si.grand_total),0) AS total_amount,
                       COALESCE(SUM(si.outstanding_amount),0) AS outstanding,
                       COALESCE(SUM(si.paid_amount),0) AS paid
                FROM `tabSales Invoice` si
                INNER JOIN {AVO_SII} sii ON sii.parent = si.name
                WHERE si.docstatus < 2""", as_dict=True)
            t = totals[0] if totals else {}

            by_customer = frappe.db.sql(f"""
                SELECT si.customer_name, COUNT(DISTINCT si.name) AS invoices,
                       COALESCE(SUM(sii.qty),0) AS qty,
                       COALESCE(SUM(si.grand_total),0) AS total,
                       COALESCE(SUM(si.outstanding_amount),0) AS outstanding
                FROM `tabSales Invoice` si
                INNER JOIN {AVO_SII} sii ON sii.parent = si.name
                WHERE si.docstatus < 2
                GROUP BY si.customer_name ORDER BY total DESC LIMIT 20""", as_dict=True)

            by_status = frappe.db.sql(f"""
                SELECT IFNULL(si.status,'—') AS status, COUNT(DISTINCT si.name) AS invoices,
                       COALESCE(SUM(si.grand_total),0) AS total,
                       COALESCE(SUM(si.outstanding_amount),0) AS outstanding
                FROM `tabSales Invoice` si
                INNER JOIN {AVO_SII} sii ON sii.parent = si.name
                WHERE si.docstatus < 2
                GROUP BY si.status ORDER BY invoices DESC""", as_dict=True)

            invoices = frappe.db.sql(f"""
                SELECT si.name, si.customer_name, si.posting_date, si.due_date,
                       COALESCE(SUM(sii.qty),0) AS qty,
                       si.grand_total, si.paid_amount, si.outstanding_amount,
                       si.status, si.currency
                FROM `tabSales Invoice` si
                INNER JOIN {AVO_SII} sii ON sii.parent = si.name
                WHERE si.docstatus < 2
                GROUP BY si.name, si.customer_name, si.posting_date, si.due_date,
                         si.grand_total, si.paid_amount, si.outstanding_amount, si.status, si.currency
                ORDER BY si.posting_date DESC LIMIT 30""", as_dict=True)

            out["kpis"] = {"invoices": int(t.get("invoices") or 0),
                           "total_amount": float(t.get("total_amount") or 0),
                           "outstanding": float(t.get("outstanding") or 0),
                           "paid": float(t.get("paid") or 0)}
            out["by_customer"] = list(by_customer)
            out["by_status"] = list(by_status)
            out["invoices"] = list(invoices)

        # ─────────────────────── DISPATCH ───────────────────────
        elif tab == "dispatch":
            totals = frappe.db.sql("""
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(total_pallets),0) AS total_pallets,
                       COALESCE(SUM(total_cartons),0) AS total_cartons,
                       COALESCE(SUM(total_cartons_4kg),0) AS cartons_4kg,
                       COALESCE(SUM(total_cartons_10kg),0) AS cartons_10kg,
                       COALESCE(SUM(total_net_kg),0) AS total_net_kg,
                       COALESCE(SUM(total_gross_kg),0) AS total_gross_kg
                FROM `tabAvocado Dispatch Form` WHERE docstatus < 2""", as_dict=True)
            t = totals[0] if totals else {}

            period = frappe.db.sql("""
                SELECT COUNT(*) AS forms, COALESCE(SUM(total_pallets),0) AS pallets,
                       COALESCE(SUM(total_net_kg),0) AS net_kg
                FROM `tabAvocado Dispatch Form`
                WHERE DATE(issue_date) BETWEEN %s AND %s AND docstatus < 2""", rng, as_dict=True)
            p = period[0] if period else {}

            by_destination = frappe.db.sql("""
                SELECT destination, COUNT(*) AS forms,
                       COALESCE(SUM(total_pallets),0) AS pallets,
                       COALESCE(SUM(total_net_kg),0) AS net_kg
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 AND IFNULL(destination,'') != ''
                GROUP BY destination ORDER BY net_kg DESC LIMIT 20""", as_dict=True)

            by_importer = frappe.db.sql("""
                SELECT importer, COUNT(*) AS forms,
                       COALESCE(SUM(total_pallets),0) AS pallets,
                       COALESCE(SUM(total_net_kg),0) AS net_kg
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 AND IFNULL(importer,'') != ''
                GROUP BY importer ORDER BY net_kg DESC LIMIT 20""", as_dict=True)

            forms = frappe.db.sql("""
                SELECT name, issue_date, container_no, vehicle_no, transporter,
                       importer, destination, shipping_line, vessel_voy_ex_mombasa,
                       total_pallets, total_cartons, total_cartons_4kg, total_cartons_10kg,
                       total_net_kg, total_gross_kg, etd_mombasa, eta_destination
                FROM `tabAvocado Dispatch Form`
                WHERE docstatus < 2 ORDER BY issue_date DESC, creation DESC LIMIT 30""", as_dict=True)

            out["kpis"] = {"total": int(t.get("total") or 0),
                           "total_pallets": int(t.get("total_pallets") or 0),
                           "total_cartons": int(t.get("total_cartons") or 0),
                           "cartons_4kg": int(t.get("cartons_4kg") or 0),
                           "cartons_10kg": int(t.get("cartons_10kg") or 0),
                           "total_net_kg": float(t.get("total_net_kg") or 0),
                           "period_forms": int(p.get("forms") or 0),
                           "period_pallets": int(p.get("pallets") or 0),
                           "period_net_kg": float(p.get("net_kg") or 0)}
            out["by_destination"] = list(by_destination)
            out["by_importer"] = list(by_importer)
            out["forms"] = list(forms)

        frappe.response["message"] = out
    except Exception as e:
        frappe.log_error("post_harvest_dashboard", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
