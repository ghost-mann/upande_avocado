"""Ported from Server Script 'avocado.scan_pace' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def scan_pace():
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

        farm_join = ""
        farm_filter = ""
        farm_args = ()
        if farm:
            farm_join = " LEFT JOIN `tabHarvest Batch` hb ON hb.name = ca.batch_id_ref"
            farm_filter = " AND hb.farm_code = %s"
            farm_args = (farm,)

        # Per-harvester pace
        h_rows = frappe.db.sql(
            """SELECT
                  ca.harvestor AS code,
                  COALESCE(e.employee_name, ca.harvestor) AS name,
                  COUNT(*) AS crates,
                  MIN(ca.allocated_at) AS first_at,
                  MAX(ca.allocated_at) AS last_at,
                  TIMESTAMPDIFF(SECOND, MIN(ca.allocated_at), MAX(ca.allocated_at)) AS span_sec
               FROM `tabCrate Allocation` ca
               LEFT JOIN `tabEmployee` e ON e.name = ca.harvestor""" + farm_join + """
               WHERE DATE(ca.creation) BETWEEN %s AND %s
                 AND ca.harvestor IS NOT NULL AND ca.harvestor != ''""" + farm_filter + """
               GROUP BY ca.harvestor, e.employee_name
               ORDER BY crates DESC
               LIMIT 25""",
            (from_date, to_date) + farm_args,
            as_dict=True,
        )
        harvestors = []
        for r in h_rows:
            crates = int(r.get("crates") or 0)
            span = int(r.get("span_sec") or 0)
            avg_gap_sec = round(span / (crates - 1), 1) if crates > 1 and span > 0 else 0
            crates_per_hour = round(crates / (span / 3600.0), 1) if span > 0 else (crates if crates else 0)
            harvestors.append({
                "code": r.get("code"),
                "name": r.get("name") or r.get("code"),
                "crates": crates,
                "span_min": round(span / 60.0, 1),
                "first_at": str(r.get("first_at")) if r.get("first_at") else None,
                "last_at": str(r.get("last_at")) if r.get("last_at") else None,
                "avg_gap_sec": avg_gap_sec,
                "crates_per_hour": crates_per_hour,
            })

        # Per-team pace
        t_rows = frappe.db.sql(
            """SELECT
                  ca.team_id AS team,
                  COUNT(*) AS crates,
                  COUNT(DISTINCT ca.harvestor) AS harvestors,
                  MIN(ca.allocated_at) AS first_at,
                  MAX(ca.allocated_at) AS last_at,
                  TIMESTAMPDIFF(SECOND, MIN(ca.allocated_at), MAX(ca.allocated_at)) AS span_sec
               FROM `tabCrate Allocation` ca""" + farm_join + """
               WHERE DATE(ca.creation) BETWEEN %s AND %s
                 AND ca.team_id IS NOT NULL AND ca.team_id != ''""" + farm_filter + """
               GROUP BY ca.team_id
               ORDER BY crates DESC
               LIMIT 15""",
            (from_date, to_date) + farm_args,
            as_dict=True,
        )
        teams = []
        for r in t_rows:
            crates = int(r.get("crates") or 0)
            span = int(r.get("span_sec") or 0)
            n_harv = int(r.get("harvestors") or 0)
            avg_gap_sec = round(span / (crates - 1), 1) if crates > 1 and span > 0 else 0
            crates_per_hour = round(crates / (span / 3600.0), 1) if span > 0 else (crates if crates else 0)
            per_harvestor_per_hour = round(crates_per_hour / n_harv, 2) if n_harv > 0 else 0
            teams.append({
                "team": r.get("team"),
                "crates": crates,
                "harvestors": n_harv,
                "span_min": round(span / 60.0, 1),
                "first_at": str(r.get("first_at")) if r.get("first_at") else None,
                "last_at": str(r.get("last_at")) if r.get("last_at") else None,
                "avg_gap_sec": avg_gap_sec,
                "crates_per_hour": crates_per_hour,
                "per_harvestor_per_hour": per_harvestor_per_hour,
            })

        # Overall scans per minute (aggregate)
        overall = frappe.db.sql(
            """SELECT
                  COUNT(*) AS crates,
                  MIN(ca.allocated_at) AS first_at,
                  MAX(ca.allocated_at) AS last_at,
                  TIMESTAMPDIFF(SECOND, MIN(ca.allocated_at), MAX(ca.allocated_at)) AS span_sec
               FROM `tabCrate Allocation` ca""" + farm_join + """
               WHERE DATE(ca.creation) BETWEEN %s AND %s""" + farm_filter,
            (from_date, to_date) + farm_args,
            as_dict=True,
        )
        o = (overall[0] if overall else {}) or {}
        crates = int(o.get("crates") or 0)
        span = int(o.get("span_sec") or 0)
        overall_per_hour = round(crates / (span / 3600.0), 1) if span > 0 else (crates if crates else 0)
        overall_per_minute = round(crates / (span / 60.0), 2) if span > 0 else 0

        frappe.response["message"] = {
            "harvestors": harvestors,
            "teams": teams,
            "overall": {
                "crates": crates,
                "span_min": round(span / 60.0, 1),
                "first_at": str(o.get("first_at")) if o.get("first_at") else None,
                "last_at": str(o.get("last_at")) if o.get("last_at") else None,
                "crates_per_hour": overall_per_hour,
                "crates_per_minute": overall_per_minute,
            },
            "from_date": from_date,
            "to_date": to_date,
        }
    except Exception as e:
        frappe.log_error("scan_pace", str(e))
        frappe.response["message"] = {"error": str(e)}
