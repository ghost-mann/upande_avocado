"""Ported from Server Script 'avocado.overview_v3' (v15 kaitet-group, modified 2026-05-19)."""

import frappe


@frappe.whitelist()
def overview_v3():
    try:
        args = frappe.local.form_dict or {}
        today = str(frappe.utils.nowdate())
        from_date = args.get("from_date") or today
        to_date = args.get("to_date") or today

        est_rows = frappe.db.sql("""
            SELECT ceb.block AS block, IFNULL(ceb.est_crates, 0) AS est_crates,
                   IFNULL(ceb.est_kg, 0) AS est_kg, IFNULL(ceb.kg_per_crate, 18) AS kg_per_crate
            FROM `tabCrop Estimate Block` ceb
            WHERE ceb.parent = (
                SELECT name FROM `tabCrop Estimate`
                WHERE harvest_year = YEAR(CURDATE()) AND docstatus = 0
                ORDER BY creation DESC LIMIT 1
            )
        """, as_dict=True)

        season_doc = frappe.db.sql("""
            SELECT season_name, default_kg_per_crate
            FROM `tabCrop Estimate`
            WHERE harvest_year = YEAR(CURDATE()) AND docstatus = 0
            ORDER BY creation DESC LIMIT 1
        """, as_dict=True)
        season_name_val = season_doc[0].season_name if season_doc else ""
        default_kg = (season_doc[0].default_kg_per_crate if season_doc and season_doc[0].default_kg_per_crate else 18) or 18

        by_block_map = {}
        est_total_crates = 0
        est_total_kg = 0
        for r in est_rows:
            if not r.block:
                continue
            ec = float(r.est_crates or 0)
            ek = float(r.est_kg or 0)
            est_total_crates = est_total_crates + ec
            est_total_kg = est_total_kg + ek
            by_block_map[r.block] = {
                "block": r.block,
                "est_crates": ec,
                "est_kg": ek,
                "kg_per_crate": r.kg_per_crate or default_kg,
                "actual_crates": 0,
                "actual_kg": 0,
            }

        ytd_rows = frappe.db.sql("""
            SELECT block_ref AS block, COUNT(*) AS cnt
            FROM `tabCrate Allocation`
            WHERE YEAR(allocated_at) = YEAR(CURDATE())
              AND IFNULL(block_ref, '') != ''
            GROUP BY block_ref
        """, as_dict=True)
        ytd_total_crates = 0
        ytd_total_kg = 0
        for r in ytd_rows:
            c = int(r.cnt or 0)
            ytd_total_crates = ytd_total_crates + c
            if r.block in by_block_map:
                kpc = by_block_map[r.block]["kg_per_crate"]
                by_block_map[r.block]["actual_crates"] = c
                by_block_map[r.block]["actual_kg"] = c * kpc
                ytd_total_kg = ytd_total_kg + c * kpc
            else:
                ytd_total_kg = ytd_total_kg + c * default_kg
                by_block_map[r.block] = {
                    "block": r.block,
                    "est_crates": 0,
                    "est_kg": 0,
                    "kg_per_crate": default_kg,
                    "actual_crates": c,
                    "actual_kg": c * default_kg,
                }

        period_rows = frappe.db.sql("""
            SELECT block_ref AS block, COUNT(*) AS cnt
            FROM `tabCrate Allocation`
            WHERE DATE(allocated_at) BETWEEN %s AND %s
              AND IFNULL(block_ref, '') != ''
            GROUP BY block_ref
        """, (from_date, to_date), as_dict=True)
        period_total_crates = 0
        period_total_kg = 0
        for r in period_rows:
            c = int(r.cnt or 0)
            period_total_crates = period_total_crates + c
            kpc = by_block_map.get(r.block, {}).get("kg_per_crate", default_kg) if r.block else default_kg
            period_total_kg = period_total_kg + c * kpc

        by_block = []
        for k, b in by_block_map.items():
            var_c = None
            var_k = None
            if b["est_crates"]:
                var_c = round((b["actual_crates"] * 100.0) / b["est_crates"], 1)
            if b["est_kg"]:
                var_k = round((b["actual_kg"] * 100.0) / b["est_kg"], 1)
            b["var_crates_pct"] = var_c
            b["var_kg_pct"] = var_k
            by_block.append(b)
        by_block.sort(key=lambda x: x["block"] or "")

        storage_rows = frappe.db.sql("""
            SELECT COALESCE(SUM(net_weight_kg), 0) AS kg, COUNT(*) AS pallets
            FROM `tabPallet Record`
            WHERE status = 'In Storage'
        """, as_dict=True)
        export_kg = storage_rows[0].kg if storage_rows else 0
        storage_pallets = storage_rows[0].pallets if storage_rows else 0

        reject_rows = frappe.db.sql("""
            SELECT COALESCE(SUM(weight_kg), 0) AS kg
            FROM `tabWeight Record`
            WHERE record_type = 'Reject'
              AND DATE(recorded_at) BETWEEN %s AND %s
        """, (from_date, to_date), as_dict=True)
        non_export_kg = reject_rows[0].kg if reject_rows else 0

        dispatched_rows = frappe.db.sql("""
            SELECT
                COALESCE(SUM(net_weight_kg), 0) AS kg,
                COALESCE(SUM(box_count), 0) AS boxes,
                COUNT(*) AS pallets
            FROM `tabPallet Record`
            WHERE status = 'Dispatched'
        """, as_dict=True)
        dispatched_kg = dispatched_rows[0].kg if dispatched_rows else 0
        dispatched_pallets = dispatched_rows[0].pallets if dispatched_rows else 0
        dispatched_boxes = dispatched_rows[0].boxes if dispatched_rows else 0

        room_rows = frappe.db.sql("""
            SELECT cold_room AS name, COUNT(*) AS pallets
            FROM `tabPallet Record`
            WHERE status = 'In Storage' AND cold_room IS NOT NULL AND cold_room != ''
            GROUP BY cold_room
            ORDER BY cold_room
        """, as_dict=True)
        cold_rooms = []
        total_cold_pallets = 0
        for r in room_rows:
            cold_rooms.append({
                "name": r.name,
                "room_name": r.name,
                "pallets": r.pallets,
            })
            total_cold_pallets = total_cold_pallets + r.pallets

        warehouse_pallets = frappe.db.count("Pallet Record", {"status": "In Storage"}) - total_cold_pallets
        if warehouse_pallets < 0:
            warehouse_pallets = 0

        size_rows = frappe.db.sql("""
            SELECT size, COUNT(*) AS pallets, COALESCE(SUM(box_count),0) AS boxes
            FROM `tabPallet Record`
            WHERE status = 'In Storage' AND size IS NOT NULL AND size != ''
            GROUP BY size
            ORDER BY size
        """, as_dict=True)
        box_size_mix = []
        total_boxes = 0
        for s in size_rows:
            box_size_mix.append({"size": s.size, "pallets": s.pallets, "boxes": s.boxes or 0})
            total_boxes = total_boxes + (s.boxes or 0)

        ytd_var_crates_pct = None
        ytd_var_kg_pct = None
        if est_total_crates:
            ytd_var_crates_pct = round((ytd_total_crates * 100.0) / est_total_crates, 1)
        if est_total_kg:
            ytd_var_kg_pct = round((ytd_total_kg * 100.0) / est_total_kg, 1)

        frappe.response["message"] = {
            "from_date": from_date,
            "to_date": to_date,
            "season": season_name_val,
            "default_kg_per_crate": default_kg,
            "estimate": {"crates": est_total_crates, "kg": est_total_kg},
            "ytd_actual": {"crates": ytd_total_crates, "kg": ytd_total_kg},
            "period_actual": {"crates": period_total_crates, "kg": period_total_kg},
            "variance": {"crates_pct": ytd_var_crates_pct, "kg_pct": ytd_var_kg_pct},
            "by_block": by_block,
            "exports_kg": export_kg,
            "exports_pallets": storage_pallets,
            "dispatched_kg": dispatched_kg,
            "dispatched_pallets": dispatched_pallets,
            "dispatched_boxes": dispatched_boxes,
            "non_export_kg": non_export_kg,
            "cold_rooms": cold_rooms,
            "warehouse_pallets": warehouse_pallets,
            "total_cold_pallets": total_cold_pallets,
            "box_size_mix": box_size_mix,
            "total_boxes": total_boxes,
        }
    except Exception as e:
        frappe.log_error("overview_v3", str(e))
        frappe.response.http_status_code = 500
        frappe.response["message"] = {"error": str(e)}
