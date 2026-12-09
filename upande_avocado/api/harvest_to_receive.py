"""Ported from Server Script 'avocado.harvest_to_receive' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def harvest_to_receive():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})

        today = str(frappe.utils.today())
        from_date = str(data.get("from_date") or today).strip() or today
        to_date = str(data.get("to_date") or today).strip() or today
        farm = str(data.get("farm") or "").strip()

        farm_filter_sql = ""
        farm_params = ()
        if farm:
            farm_filter_sql = " AND hb.farm_code = %s"
            farm_params = (farm,)

        first_args = (from_date, to_date)
        first_sql = (
            "SELECT MIN(ca.allocated_at) FROM `tabCrate Allocation` ca "
            "WHERE DATE(ca.creation) BETWEEN %s AND %s"
        )
        if farm:
            first_sql += (
                " AND ca.batch_id_ref IN ("
                "SELECT name FROM `tabHarvest Batch` hb WHERE hb.farm_code = %s"
                ")"
            )
            first_args = (from_date, to_date, farm)
        first_row = frappe.db.sql(first_sql, first_args)
        first_scan_at = str(first_row[0][0]) if first_row and first_row[0][0] else None

        rows_args = (from_date, to_date) + farm_params
        rows = frappe.db.sql(
            """SELECT
                  hb.name AS batch_id,
                  hb.block,
                  hb.team_id,
                  hb.farm_code,
                  hb.creation AS batch_created,
                  grn.name AS grn,
                  grn.received_at,
                  (
                    SELECT MIN(ca.allocated_at)
                    FROM `tabCrate Allocation` ca
                    WHERE ca.batch_id_ref = hb.name
                  ) AS first_scan_at,
                  (
                    SELECT MAX(ca.allocated_at)
                    FROM `tabCrate Allocation` ca
                    WHERE ca.batch_id_ref = hb.name
                  ) AS last_scan_at
               FROM `tabGoods Receipt Note` grn
               INNER JOIN `tabHarvest Batch` hb ON grn.batch_id = hb.name
               WHERE DATE(grn.received_at) BETWEEN %s AND %s""" + farm_filter_sql + """
               ORDER BY grn.received_at""",
            rows_args,
            as_dict=True,
        )

        out = []
        durations = []
        pick_totals = 0.0
        wait_totals = 0.0
        transit_totals = 0.0
        for r in rows:
            first = r.get("first_scan_at")
            last = r.get("last_scan_at")
            created = r.get("batch_created")
            recvd = r.get("received_at")
            if not first or not recvd:
                continue
            # Pick = last_scan - first_scan; Wait = batch_created - last_scan;
            # Transit = received_at - batch_created
            pick_min = max((last - first).total_seconds() / 60.0, 0) if last else 0
            if created and last and created > last:
                wait_min = (created - last).total_seconds() / 60.0
            else:
                wait_min = 0
            if created and recvd > created:
                transit_min = (recvd - created).total_seconds() / 60.0
            else:
                # No batch_created or it's after received — lump leftover into transit
                transit_min = max((recvd - (last or first)).total_seconds() / 60.0 - wait_min, 0)
            total_min = (recvd - first).total_seconds() / 60.0
            # Reconcile rounding so segments sum to total
            sum_segs = pick_min + wait_min + transit_min
            if sum_segs > 0 and total_min > 0:
                scale = total_min / sum_segs
                pick_min = pick_min * scale
                wait_min = wait_min * scale
                transit_min = transit_min * scale
            durations.append(round(total_min, 1))
            pick_totals = pick_totals + pick_min
            wait_totals = wait_totals + wait_min
            transit_totals = transit_totals + transit_min
            out.append({
                "batch_id": r.get("batch_id"),
                "block": r.get("block") or "",
                "team_id": r.get("team_id") or "",
                "farm_code": r.get("farm_code") or "",
                "grn": r.get("grn"),
                "first_scan_at": str(first),
                "last_scan_at": str(last) if last else None,
                "batch_created": str(created) if created else None,
                "received_at": str(recvd),
                "pick_min": round(pick_min, 1),
                "wait_min": round(wait_min, 1),
                "transit_min": round(transit_min, 1),
                "duration_min": round(total_min, 1),
            })

        n = len(durations)
        avg_min = round(sum(durations) / n, 1) if n else 0
        max_min = round(max(durations), 1) if n else 0
        min_min = round(min(durations), 1) if n else 0
        avg_pick = round(pick_totals / n, 1) if n else 0
        avg_wait = round(wait_totals / n, 1) if n else 0
        avg_transit = round(transit_totals / n, 1) if n else 0

        frappe.response["message"] = {
            "first_scan_at": first_scan_at,
            "batches": out,
            "avg_min": avg_min,
            "max_min": max_min,
            "min_min": min_min,
            "avg_pick_min": avg_pick,
            "avg_wait_min": avg_wait,
            "avg_transit_min": avg_transit,
            "count": n,
            "from_date": from_date,
            "to_date": to_date,
        }
    except Exception as e:
        frappe.log_error("harvest_to_receive", str(e))
        frappe.response["message"] = {"error": str(e)}
