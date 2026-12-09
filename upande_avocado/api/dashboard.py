"""Ported from Server Script 'avocado.dashboard' (v15 kaitet-group, modified 2026-05-11)."""

import frappe

from upande_avocado.api._compat import get_all_if_exists


@frappe.whitelist()
def dashboard():
    try:
        data = dict(frappe.form_dict or {})
        period = str(data.get("period") or "today")
        from_date = str(data.get("from_date") or "")
        to_date = str(data.get("to_date") or "")
        farm = str(data.get("farm") or "").strip()
        today = frappe.utils.nowdate()
        yoy_compare = False
        yoy_prev_start = ""
        yoy_prev_end = ""
        if period == "today":
            start_d = today; end_d = today
        elif period == "yesterday":
            start_d = frappe.utils.add_days(today, -1); end_d = start_d
        elif period == "last_7_days":
            start_d = frappe.utils.add_days(today, -6); end_d = today
        elif period == "this_month":
            start_d = today[:7] + "-01"; end_d = today
        elif period == "this_year":
            start_d = today[:4] + "-01-01"; end_d = today
        elif period == "yoy":
            yoy_compare = True
            start_d = today[:4] + "-01-01"; end_d = today
            yr = int(today[:4]) - 1
            yoy_prev_start = str(yr) + "-01-01"
            yoy_prev_end = str(yr) + today[4:]
        elif period == "custom" and from_date and to_date:
            start_d = from_date; end_d = to_date
        else:
            start_d = today; end_d = today

        def in_range(d, lo, hi):
            return d and d >= lo and d <= hi
        def in_period(d):
            return in_range(d, start_d, end_d)

        all_allocs = frappe.get_all(
            "Crate Allocation",
            fields=["name", "status", "team_id", "harvestor", "block_ref", "allocated_at", "batch_id_ref"]
        )
        crates_in_field = len([a for a in all_allocs if a.status in ("Filling", "Full")])
        crates_ready = len([a for a in all_allocs if a.status == "Ready for Collection"])
        crates_in_transit = len([a for a in all_allocs if a.status == "In Transit"])

        batch_filters = {}
        if farm:
            batch_filters["farm_code"] = farm
        all_batches = get_all_if_exists(
            "Harvest Batch",
            filters=batch_filters,
            fields=["name", "batch_id", "delivery_note", "grn_number", "block", "section", "team_id", "status", "total_incoming_kg", "total_reject_kg", "export_kg", "farm_code", "creation"],
            order_by="creation desc",
            limit_page_length=1000
        )
        period_batches = []
        for b in all_batches:
            d = str(b.creation)[:10] if b.creation else ""
            if in_period(d):
                period_batches.append(b)

        in_transit_batches = len([b for b in period_batches if b.status == "In Transit"])
        active_batches_count = len([b for b in period_batches if b.status in ("Received", "In Transit")])

        flrs_period_rows = frappe.db.sql(
            "SELECT COUNT(*) FROM `tabField Loading Record` WHERE DATE(departed_at)>=%s AND DATE(departed_at)<=%s",
            (start_d, end_d)
        )
        delivery_notes_period = int((flrs_period_rows[0][0] if flrs_period_rows else 0) or 0)
        grn_rows = frappe.db.sql(
            "SELECT COUNT(*) FROM `tabGoods Receipt Note` WHERE DATE(received_at)>=%s AND DATE(received_at)<=%s",
            (start_d, end_d)
        )
        grns_period = int((grn_rows[0][0] if grn_rows else 0) or 0)

        pallets_packed_rows = frappe.db.sql(
            "SELECT COUNT(*), COALESCE(SUM(box_count),0) FROM `tabPallet Record` WHERE DATE(packed_at)>=%s AND DATE(packed_at)<=%s AND status IN ('Closed','In Storage','Dispatched')",
            (start_d, end_d)
        )
        pallets_packed = int((pallets_packed_rows[0][0] if pallets_packed_rows else 0) or 0)
        boxes_packed = int((pallets_packed_rows[0][1] if pallets_packed_rows else 0) or 0)

        pallets_in_store = frappe.db.count("Pallet Record", {"status": "In Storage"})

        pallets_disp_rows = frappe.db.sql(
            "SELECT COUNT(*), COALESCE(SUM(box_count),0) FROM `tabPallet Record` WHERE DATE(modified)>=%s AND DATE(modified)<=%s AND status='Dispatched'",
            (start_d, end_d)
        )
        pallets_dispatched = int((pallets_disp_rows[0][0] if pallets_disp_rows else 0) or 0)
        boxes_dispatched = int((pallets_disp_rows[0][1] if pallets_disp_rows else 0) or 0)

        orders_today = frappe.db.count("Avocado Sales Invoice", {"created_at": [">=", today + " 00:00:00"]})

        delivered_sum = 0.0
        exports_sum = 0.0
        rejects_sum = 0.0
        for b in period_batches:
            delivered_sum = delivered_sum + float(b.total_incoming_kg or 0)
            exports_sum = exports_sum + float(b.export_kg or 0)
            rejects_sum = rejects_sum + float(b.total_reject_kg or 0)
        balance = delivered_sum - rejects_sum - exports_sum

        def stage_for(b):
            if b.status == "Closed":
                return "Dispatched"
            if b.status == "In Transit":
                return "Transit"
            if b.status != "Received":
                return "Field"
            rows = frappe.db.sql(
                """SELECT
                    SUM(CASE WHEN status='Dispatched' THEN 1 ELSE 0 END) AS disp,
                    SUM(CASE WHEN status='In Storage' THEN 1 ELSE 0 END) AS storage,
                    SUM(CASE WHEN status='Closed' THEN 1 ELSE 0 END) AS closed
                   FROM `tabPallet Record` WHERE batch_id=%s""",
                b.name,
                as_dict=True
            )
            r = rows[0] if rows else {}
            disp = int(r.get("disp") or 0)
            storage = int(r.get("storage") or 0)
            closed = int(r.get("closed") or 0)
            if disp > 0:
                return "Dispatched"
            if storage > 0:
                return "Bay"
            if closed > 0:
                return "Palleting"
            if float(b.export_kg or 0) > 0:
                return "Packing"
            return "Receiving"

        batch_cards = []
        grn_consol_cache = {}
        def grn_consol_for(grn_number):
            if not grn_number:
                return None
            if grn_number in grn_consol_cache:
                return grn_consol_cache[grn_number]
            gd = frappe.db.get_value("Goods Receipt Note", {"grn_number": grn_number}, ["name", "consolidated_delivery_note"], as_dict=True)
            out = None
            if gd and gd.consolidated_delivery_note:
                cdn = frappe.db.get_value("Avocado Consolidated Delivery Note", gd.consolidated_delivery_note, ["name", "total_crates", "total_blocks", "total_dns"], as_dict=True)
                if cdn:
                    related = get_all_if_exists("Harvest Batch", filters={"grn_number": grn_number}, pluck="name")
                    agg = {}
                    for bn in related:
                        rows = frappe.db.sql("SELECT block_ref, COUNT(*) FROM `tabCrate Allocation` WHERE batch_id_ref=%s GROUP BY block_ref", bn)
                        for row in rows:
                            bk = row[0] or "(unknown)"
                            agg[bk] = agg.get(bk, 0) + int(row[1] or 0)
                    total = 0
                    for v in agg.values():
                        total = total + int(v)
                    ratio = []
                    for k, v in agg.items():
                        pct = 0.0
                        if total > 0:
                            pct = round(float(v) / float(total) * 100.0, 1)
                        ratio.append({"block": k, "crate_count": int(v), "pct": pct})
                    ratio = sorted(ratio, key=lambda r: -r["crate_count"])
                    out = {"name": cdn.name, "total_crates": int(cdn.total_crates or total), "total_blocks": int(cdn.total_blocks or len(agg)), "total_dns": int(cdn.total_dns or 0), "aggregate_blocks": ratio}
            grn_consol_cache[grn_number] = out
            return out

        for b in period_batches[:60]:
            delivered = float(b.total_incoming_kg or 0)
            exports = float(b.export_kg or 0)
            bb = {}
            bb_rows = frappe.db.sql("SELECT block_ref, COUNT(*) FROM `tabCrate Allocation` WHERE batch_id_ref=%s GROUP BY block_ref", b.name)
            for row in bb_rows:
                bk = row[0] or "(unknown)"
                bb[bk] = int(row[1] or 0)
            bb_total = 0
            for v in bb.values():
                bb_total = bb_total + int(v)
            bb_list = []
            for k, v in bb.items():
                pct = 0.0
                if bb_total > 0:
                    pct = round(float(v) / float(bb_total) * 100.0, 1)
                bb_list.append({"block": k, "crate_count": int(v), "pct": pct})
            bb_list = sorted(bb_list, key=lambda r: -r["crate_count"])
            consol = grn_consol_for(b.grn_number)
            batch_cards.append({
                "name": b.name, "batch_id": b.batch_id, "delivery_note": b.delivery_note, "grn": b.grn_number,
                "block": b.block, "section": b.section, "team": b.team_id, "status": b.status, "stage": stage_for(b),
                "delivered_kg": round(delivered, 2), "exports_kg": round(exports, 2),
                "rejects_kg": round(float(b.total_reject_kg or 0), 2),
                "farm": b.farm_code, "creation": str(b.creation)[:10] if b.creation else "",
                "block_breakdown": bb_list,
                "distinct_blocks": len(bb),
                "is_consolidated": consol is not None,
                "consolidated": consol
            })

        lines = frappe.get_all("Packing Line", fields=["name", "line_name", "status", "current_size", "current_grn", "packed_kg", "assigned_at"], order_by="line_name asc")
        line_cards = []
        for l in lines:
            line_cards.append({"name": l.name, "line_name": l.line_name, "status": l.status, "current_size": l.current_size or "", "current_grn": l.current_grn or "", "packed_kg": round(float(l.packed_kg or 0), 2), "assigned_at": str(l.assigned_at) if l.assigned_at else ""})

        cold_rooms = []
        cr_warehouses = frappe.get_all(
            "Warehouse",
            filters={"warehouse_type": "Cold Room"},
            fields=["name", "warehouse_name"],
            order_by="warehouse_name asc"
        )
        for cr in cr_warehouses:
            bays = frappe.get_all("Bay", filters={"cold_room": cr.name}, fields=["name", "max_pallets"])
            bay_count = len(bays)
            max_p = 0
            for bay in bays:
                max_p = max_p + int(bay.max_pallets or 0)
            stored = frappe.db.count("Pallet Record", {"cold_room": cr.name, "status": "In Storage"})
            pct = 0.0
            if max_p > 0:
                pct = round(float(stored) / float(max_p) * 100.0, 1)
            cold_rooms.append({
                "name": cr.name,
                "room_name": cr.warehouse_name or cr.name,
                "stored": stored,
                "bays": bay_count,
                "max": max_p,
                "capacity_pct": pct
            })

        sizes = ["16s", "18s", "20s", "24s", "28s", "36s"]
        size_stock = []
        for sz in sizes:
            rows = frappe.db.sql("SELECT COUNT(*), SUM(net_weight_kg), SUM(box_count) FROM `tabPallet Record` WHERE size=%s AND status='In Storage'", sz)
            pallets = int((rows[0][0] if rows else 0) or 0)
            kg = float((rows[0][1] if rows else 0) or 0)
            boxes_v = int((rows[0][2] if rows else 0) or 0)
            assigned_line = frappe.db.get_value("Packing Line", {"current_size": sz, "status": "Active"}, "line_name") or ""
            size_stock.append({"size": sz, "pallets": pallets, "kg": round(kg, 2), "boxes": boxes_v, "assigned_line": assigned_line})

        invoices = frappe.get_all("Avocado Sales Invoice", fields=["name", "invoice_no", "consignee", "truck", "size", "pallet_count", "total_boxes", "total_weight_kg", "status", "created_at"], order_by="created_at desc", limit_page_length=50)
        orders_due = []
        for inv in invoices:
            cd = str(inv.created_at)[:10] if inv.created_at else ""
            if in_period(cd):
                orders_due.append({"invoice_no": inv.invoice_no, "consignee": inv.consignee, "truck": inv.truck, "size": inv.size, "pallets": inv.pallet_count, "boxes": inv.total_boxes, "kg": round(float(inv.total_weight_kg or 0), 2), "status": inv.status})

        team_counts = {}
        for a in all_allocs:
            if not a.allocated_at:
                continue
            d = str(a.allocated_at)[:10]
            if not in_period(d):
                continue
            t = a.team_id or ""
            team_counts[t] = team_counts.get(t, 0) + 1
        team_leaders_today = []
        for tdoc, c in team_counts.items():
            team_number = ""
            leader_name = ""
            if tdoc:
                row = frappe.db.get_value("Harvest Team", tdoc, ["team_number", "team_leader"], as_dict=True)
                if row:
                    team_number = row.team_number or ""
                    if row.team_leader:
                        leader_name = frappe.db.get_value("Employee", row.team_leader, "employee_name") or row.team_leader
            display_name = leader_name or (("Team " + str(team_number)) if team_number else "(unassigned)")
            team_leaders_today.append({"team_id": tdoc, "team_number": team_number, "name": display_name, "crates": c})
        team_leaders_today = sorted(team_leaders_today, key=lambda r: -r["crates"])[:10]

        block_perf = {}
        for b in period_batches:
            key = (b.farm_code or "", b.block or "")
            if key not in block_perf:
                block_perf[key] = {"farm": b.farm_code, "block": b.block, "crates": 0, "delivered_kg": 0.0, "exports_kg": 0.0, "rejects_kg": 0.0, "batches": 0}
            agg = block_perf[key]
            agg["delivered_kg"] = agg["delivered_kg"] + float(b.total_incoming_kg or 0)
            agg["exports_kg"] = agg["exports_kg"] + float(b.export_kg or 0)
            agg["rejects_kg"] = agg["rejects_kg"] + float(b.total_reject_kg or 0)
            agg["batches"] = agg["batches"] + 1
        for a in all_allocs:
            if not a.allocated_at:
                continue
            d = str(a.allocated_at)[:10]
            if not in_period(d):
                continue
            if not a.block_ref:
                continue
            match = None
            for k in block_perf:
                if k[1] == a.block_ref:
                    match = k
                    break
            if match:
                block_perf[match]["crates"] = block_perf[match]["crates"] + 1
            else:
                block_perf[("", a.block_ref)] = {"farm": "", "block": a.block_ref, "crates": 1, "delivered_kg": 0.0, "exports_kg": 0.0, "rejects_kg": 0.0, "batches": 0}
        block_rows = []
        for v in block_perf.values():
            block_rows.append({"farm": v["farm"], "block": v["block"], "crates": v["crates"], "delivered_kg": round(v["delivered_kg"], 2), "exports_kg": round(v["exports_kg"], 2), "rejects_kg": round(v["rejects_kg"], 2), "batches": v["batches"]})
        block_rows = sorted(block_rows, key=lambda r: (-(r["delivered_kg"] or 0), -(r["crates"] or 0)))

        yoy = None
        if yoy_compare:
            prev_delivered = 0.0; prev_exports = 0.0; prev_rejects = 0.0; prev_batches = 0
            for b in all_batches:
                d = str(b.creation)[:10] if b.creation else ""
                if in_range(d, yoy_prev_start, yoy_prev_end):
                    prev_delivered = prev_delivered + float(b.total_incoming_kg or 0)
                    prev_exports = prev_exports + float(b.export_kg or 0)
                    prev_rejects = prev_rejects + float(b.total_reject_kg or 0)
                    prev_batches = prev_batches + 1
            def pct_change(cur, prev):
                if prev <= 0:
                    return None
                return round(((cur - prev) / prev) * 100, 1)
            yoy = {
                "current": {"delivered_kg": round(delivered_sum, 2), "exports_kg": round(exports_sum, 2), "rejects_kg": round(rejects_sum, 2)},
                "previous": {"delivered_kg": round(prev_delivered, 2), "exports_kg": round(prev_exports, 2), "rejects_kg": round(prev_rejects, 2)},
                "delta_pct": {"delivered": pct_change(delivered_sum, prev_delivered), "exports": pct_change(exports_sum, prev_exports), "rejects": pct_change(rejects_sum, prev_rejects)}
            }

        frappe.response["message"] = {
            "success": True, "today": today, "period": period, "from_date": start_d, "to_date": end_d,
            "yoy": yoy,
            "kpis": {
                "crates_in_field": crates_in_field,
                "crates_ready": crates_ready,
                "crates_in_transit": crates_in_transit,
                "delivery_notes": delivery_notes_period,
                "grns": grns_period,
                "boxes_packed": boxes_packed,
                "pallets_packed": pallets_packed,
                "pallets_in_bays": pallets_in_store,
                "pallets_dispatched": pallets_dispatched,
                "boxes_dispatched": boxes_dispatched,
                "in_transit": in_transit_batches,
                "active_batches": active_batches_count,
                "pallets_packed_today": pallets_packed,
                "pallets_in_store": pallets_in_store,
                "orders_due_today": orders_today
            },
            "mass_balance": {
                "delivered_kg": round(delivered_sum, 2),
                "exports_kg": round(exports_sum, 2),
                "rejects_kg": round(rejects_sum, 2),
                "balance_kg": round(balance, 2),
                "variance_kg": round(balance, 2),
                "balanced": abs(balance) < 10 and delivered_sum > 0
            },
            "batches": batch_cards,
            "lines": line_cards,
            "cold_rooms": cold_rooms,
            "size_stock": size_stock,
            "orders_due": orders_due,
            "team_leaders_today": team_leaders_today,
            "harvestors_today": team_leaders_today,
            "block_performance": block_rows,
            "kg_by_block": block_rows,
            "alerts": []
        }
    except Exception as e:
        frappe.log_error("avocado_dashboard", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"success": False, "error": str(e)}
