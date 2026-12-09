"""Ported from Server Script 'Overview' (v15 kaitet-group, modified 2026-05-12)."""

import frappe


@frappe.whitelist()
def dashboard_today2():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})

        preset    = str(data.get('preset')    or '').strip()
        date_str  = str(data.get('date')      or '').strip()
        from_date = str(data.get('from_date') or '').strip()
        to_date   = str(data.get('to_date')   or '').strip()
        block     = str(data.get('block')     or '').strip()

        def date_clause(col):
            if from_date and to_date:
                return {'clause': 'DATE(' + col + ') BETWEEN %s AND %s', 'params': [from_date, to_date]}
            if preset == 'all':
                return {'clause': '1=1', 'params': []}
            if preset == 'week':
                return {'clause': col + ' >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)', 'params': []}
            if preset == 'month':
                return {'clause': col + ' >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)', 'params': []}
            if preset == 'yesterday':
                return {'clause': 'DATE(' + col + ') = DATE_SUB(CURDATE(), INTERVAL 1 DAY)', 'params': []}
            d = date_str or str(frappe.utils.nowdate())
            return {'clause': 'DATE(' + col + ') = %s', 'params': [d]}

        def add_block(dc, col):
            if not block:
                return dc
            return {
                'clause': dc['clause'] + ' AND ' + col + ' = %s',
                'params': dc['params'] + [block],
            }

        def q(sql, params):
            rows = frappe.db.sql(sql, tuple(params))
            return rows[0][0] if rows and rows[0] else 0

        def rows(sql, params):
            return frappe.db.sql(sql, tuple(params), as_dict=True)

        dc_alloc = add_block(date_clause('ca.allocated_at'), 'ca.block_ref')

        IN_FIELD      = "('In Field','Filling','Full','Ready for Collection')"
        ON_ROAD       = "('Released','In Transit')"
        AT_PACK       = "('Received','Returned')"
        STILL_AT_PACK = "('Received')"
        RETURNED      = "('Returned')"

        total_harvested = q(
            'SELECT COUNT(*) FROM `tabCrate Allocation` ca WHERE ' + dc_alloc['clause'],
            dc_alloc['params']
        )

        in_field_now = q(
            'SELECT COUNT(*) FROM `tabCrate Allocation` ca WHERE ' + dc_alloc['clause']
            + ' AND ca.status IN ' + IN_FIELD,
            dc_alloc['params']
        )

        on_road_now = q(
            'SELECT COUNT(*) FROM `tabCrate Allocation` ca WHERE ' + dc_alloc['clause']
            + ' AND ca.status IN ' + ON_ROAD,
            dc_alloc['params']
        )

        at_packhouse = q(
            'SELECT COUNT(*) FROM `tabCrate Allocation` ca WHERE ' + dc_alloc['clause']
            + ' AND ca.status IN ' + AT_PACK,
            dc_alloc['params']
        )

        still_at_packhouse = q(
            'SELECT COUNT(*) FROM `tabCrate Allocation` ca WHERE ' + dc_alloc['clause']
            + ' AND ca.status IN ' + STILL_AT_PACK,
            dc_alloc['params']
        )

        returned_count = q(
            'SELECT COUNT(*) FROM `tabCrate Allocation` ca WHERE ' + dc_alloc['clause']
            + ' AND ca.status IN ' + RETURNED,
            dc_alloc['params']
        )

        departed_count = on_road_now + at_packhouse

        blk_base_params = list(dc_alloc['params'])
        blk_base_clause = dc_alloc['clause']

        per_block_rows = rows(
            '''
            SELECT
                ca.block_ref                                                         AS block,
                COUNT(*)                                                             AS harvested,
                SUM(CASE WHEN ca.status IN ''' + IN_FIELD      + ''' THEN 1 ELSE 0 END) AS in_field,
                SUM(CASE WHEN ca.status IN ''' + ON_ROAD       + ''' THEN 1 ELSE 0 END) AS on_road,
                SUM(CASE WHEN ca.status IN ''' + AT_PACK       + ''' THEN 1 ELSE 0 END) AS at_packhouse,
                SUM(CASE WHEN ca.status IN ''' + STILL_AT_PACK + ''' THEN 1 ELSE 0 END) AS still_at_packhouse,
                SUM(CASE WHEN ca.status IN ''' + RETURNED      + ''' THEN 1 ELSE 0 END) AS returned
            FROM `tabCrate Allocation` ca
            WHERE ''' + blk_base_clause + '''
              AND IFNULL(ca.block_ref, '') != ''
            GROUP BY ca.block_ref
            ORDER BY ca.block_ref
            ''',
            blk_base_params
        )

        block_crate_counts = {}
        for r in per_block_rows:
            dep = (r.on_road or 0) + (r.at_packhouse or 0)
            eff = round(r.at_packhouse / r.harvested * 100, 1) if (r.harvested or 0) > 0 else None
            block_crate_counts[r.block] = {
                'block':              r.block,
                'harvested':          r.harvested          or 0,
                'in_field':           r.in_field           or 0,
                'on_road':            r.on_road            or 0,
                'at_packhouse':       r.at_packhouse       or 0,
                'still_at_packhouse': r.still_at_packhouse or 0,
                'returned':           r.returned           or 0,
                'departed':           dep,
                'efficiency_pct':     eff,
            }

        dc_alloc_hour  = add_block(date_clause('ca.allocated_at'),  'ca.block_ref')
        dc_depart_hour = add_block(date_clause('fc.departed_at'),   'hdn.block')
        dc_recv_hour   = add_block(date_clause('grn.received_at'),  'hdn.block')
        dc_ret_hour    = add_block(date_clause('ca.released_at'),   'ca.block_ref')

        def hourly(sql, params):
            result = rows(sql, params)
            out = {}
            for r in result:
                out[int(r.h)] = int(r.cnt or 0)
            return out

        harvested_h = hourly(
            'SELECT HOUR(ca.allocated_at) AS h, COUNT(*) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'WHERE ' + dc_alloc_hour['clause'] +
            ' GROUP BY HOUR(ca.allocated_at)',
            dc_alloc_hour['params']
        )

        departed_h = hourly(
            'SELECT HOUR(fc.departed_at) AS h, COUNT(ca.name) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = ca.batch_id_ref '
            'JOIN `tabField Collection` fc ON fc.harvest_delivery_note = hdn.name '
            'WHERE ' + dc_depart_hour['clause'] +
            " AND IFNULL(ca.batch_id_ref, '') != '' "
            ' GROUP BY HOUR(fc.departed_at)',
            dc_depart_hour['params']
        )

        received_h = hourly(
            'SELECT HOUR(grn.received_at) AS h, COUNT(ca.name) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = ca.batch_id_ref '
            'JOIN `tabGoods Receipt Note` grn ON grn.harvest_delivery_note = hdn.name '
            'WHERE ' + dc_recv_hour['clause'] +
            " AND IFNULL(ca.batch_id_ref, '') != '' "
            ' GROUP BY HOUR(grn.received_at)',
            dc_recv_hour['params']
        )

        returned_h = hourly(
            'SELECT HOUR(ca.released_at) AS h, COUNT(*) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'WHERE ' + dc_ret_hour['clause'] +
            ' AND ca.status IN ' + RETURNED +
            ' GROUP BY HOUR(ca.released_at)',
            dc_ret_hour['params']
        )

        pipeline_per_hour = []
        for h in range(24):
            pipeline_per_hour.append({
                'hour':      h,
                'harvested': harvested_h.get(h, 0),
                'departed':  departed_h.get(h, 0),
                'received':  received_h.get(h, 0),
                'returned':  returned_h.get(h, 0),
            })

        dc_blk_alloc = date_clause('ca.allocated_at')
        blk_alloc_params = list(dc_blk_alloc['params'])
        if block:
            blk_alloc_clause = dc_blk_alloc['clause'] + ' AND ca.block_ref = %s'
            blk_alloc_params.append(block)
        else:
            blk_alloc_clause = dc_blk_alloc['clause']

        block_hourly_rows = rows(
            'SELECT ca.block_ref AS block, HOUR(ca.allocated_at) AS h, COUNT(*) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'WHERE ' + blk_alloc_clause +
            " AND IFNULL(ca.block_ref, '') != '' "
            ' GROUP BY ca.block_ref, HOUR(ca.allocated_at)',
            blk_alloc_params
        )
        block_hourly_harvested = {}
        for r in block_hourly_rows:
            b = r.block
            if b not in block_hourly_harvested:
                block_hourly_harvested[b] = [0] * 24
            block_hourly_harvested[b][int(r.h)] = int(r.cnt or 0)

        dc_blk_dep = date_clause('fc.departed_at')
        blk_dep_params = list(dc_blk_dep['params'])
        blk_dep_block_filter = ''
        if block:
            blk_dep_block_filter = ' AND hdn.block = %s'
            blk_dep_params.append(block)

        block_departed_rows = rows(
            'SELECT hdn.block AS block, HOUR(fc.departed_at) AS h, COUNT(*) AS cnt '
            'FROM `tabField Collection` fc '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = fc.harvest_delivery_note '
            'WHERE ' + dc_blk_dep['clause'] + blk_dep_block_filter +
            " AND IFNULL(hdn.block, '') != '' "
            ' GROUP BY hdn.block, HOUR(fc.departed_at)',
            blk_dep_params
        )
        block_hourly_departed = {}
        for r in block_departed_rows:
            b = r.block
            if b not in block_hourly_departed:
                block_hourly_departed[b] = [0] * 24
            block_hourly_departed[b][int(r.h)] = int(r.cnt or 0)

        dc_blk_rec = date_clause('grn.received_at')
        blk_rec_params = list(dc_blk_rec['params'])
        blk_rec_block_filter = ''
        if block:
            blk_rec_block_filter = ' AND hdn.block = %s'
            blk_rec_params.append(block)

        block_received_rows = rows(
            'SELECT hdn.block AS block, HOUR(grn.received_at) AS h, COUNT(*) AS cnt '
            'FROM `tabGoods Receipt Note` grn '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = grn.harvest_delivery_note '
            'WHERE ' + dc_blk_rec['clause'] + blk_rec_block_filter +
            " AND IFNULL(hdn.block, '') != '' "
            ' GROUP BY hdn.block, HOUR(grn.received_at)',
            blk_rec_params
        )
        block_hourly_received = {}
        for r in block_received_rows:
            b = r.block
            if b not in block_hourly_received:
                block_hourly_received[b] = [0] * 24
            block_hourly_received[b][int(r.h)] = int(r.cnt or 0)

        dc_hdn = date_clause('hdn.creation')
        hdn_params = list(dc_hdn['params'])
        hdn_block_filter = ''
        if block:
            hdn_block_filter = ' AND hdn.block = %s'
            hdn_params.append(block)

        timing_rows = rows(
            '''
            SELECT
                hdn.block                                                    AS block,
                hdn.name                                                     AS hdn_name,
                fc.departed_at                                               AS departed_at,
                grn.received_at                                              AS received_at,
                (SELECT MIN(ca2.allocated_at)
                 FROM `tabCrate Allocation` ca2
                 WHERE ca2.batch_id_ref = hdn.name)                         AS first_allocated
            FROM `tabHarvest Delivery Note` hdn
            LEFT JOIN `tabField Collection` fc  ON fc.harvest_delivery_note  = hdn.name
            LEFT JOIN `tabGoods Receipt Note` grn ON grn.harvest_delivery_note = hdn.name
            WHERE ''' + dc_hdn['clause'] + hdn_block_filter + '''
              AND IFNULL(hdn.block, '') != ''
            ''',
            hdn_params
        )

        block_timing = {}
        for r in timing_rows:
            b = r.block
            if b not in block_timing:
                block_timing[b] = {'field_mins': [], 'transit_mins': [], 'total_mins': []}
            bt = block_timing[b]
            if r.first_allocated and r.departed_at:
                fm = (frappe.utils.get_datetime(r.departed_at) - frappe.utils.get_datetime(r.first_allocated)).total_seconds() / 60.0
                if fm >= 0: bt['field_mins'].append(fm)
            if r.departed_at and r.received_at:
                tm = (frappe.utils.get_datetime(r.received_at) - frappe.utils.get_datetime(r.departed_at)).total_seconds() / 60.0
                if tm >= 0: bt['transit_mins'].append(tm)
            if r.first_allocated and r.received_at:
                tot = (frappe.utils.get_datetime(r.received_at) - frappe.utils.get_datetime(r.first_allocated)).total_seconds() / 60.0
                if tot >= 0: bt['total_mins'].append(tot)

        def avg(lst):
            return round(sum(lst) / len(lst), 1) if lst else None

        def median(lst):
            if not lst: return None
            s = sorted(lst); n = len(s); mid = n // 2
            return round((s[mid - 1] + s[mid]) / 2.0, 1) if n % 2 == 0 else round(s[mid], 1)

        time_stats_by_block = []
        for b in sorted(block_timing.keys()):
            bt = block_timing[b]
            time_stats_by_block.append({
                'block':              b,
                'avg_field_min':      avg(bt['field_mins']),
                'median_field_min':   median(bt['field_mins']),
                'avg_transit_min':    avg(bt['transit_mins']),
                'median_transit_min': median(bt['transit_mins']),
                'avg_total_min':      avg(bt['total_mins']),
                'samples':            max(len(bt['field_mins']), len(bt['transit_mins'])),
            })

        dc_qi = date_clause('qi.creation')
        qi_params = list(dc_qi['params'])
        qi_block_filter = ''
        if block:
            qi_block_filter = ' AND hdn.block = %s'
            qi_params.append(block)

        quality_global = rows(
            '''
            SELECT IFNULL(qfi.category, 'other') AS category, COUNT(*) AS cnt
            FROM `tabAvocado Quality Fruit Issue` qfi
            JOIN `tabAvocado Quality Inspection` qi ON qi.name = qfi.parent
            JOIN `tabHarvest Delivery Note` hdn ON hdn.name = qi.harvest_delivery_note
            WHERE ''' + dc_qi['clause'] + qi_block_filter +
            ' GROUP BY qfi.category ORDER BY cnt DESC',
            qi_params
        )
        quality_categories = [{'category': r.category, 'count': r.cnt or 0} for r in quality_global]

        quality_by_block_rows = rows(
            '''
            SELECT hdn.block AS block, IFNULL(qfi.category, 'other') AS category, COUNT(*) AS cnt
            FROM `tabAvocado Quality Fruit Issue` qfi
            JOIN `tabAvocado Quality Inspection` qi ON qi.name = qfi.parent
            JOIN `tabHarvest Delivery Note` hdn ON hdn.name = qi.harvest_delivery_note
            WHERE ''' + date_clause('qi.creation')['clause'] +
            " AND IFNULL(hdn.block, '') != '' "
            ' GROUP BY hdn.block, qfi.category',
            date_clause('qi.creation')['params']
        )
        quality_by_block = {}
        for r in quality_by_block_rows:
            b = r.block
            if b not in quality_by_block: quality_by_block[b] = []
            quality_by_block[b].append({'category': r.category, 'count': r.cnt or 0})

        dc_teams = add_block(date_clause('ca.allocated_at'), 'ca.block_ref')
        team_rows_global = rows(
            '''
            SELECT ca.team_id, t.team_number, e.employee_name AS leader_name, COUNT(*) AS crates
            FROM `tabCrate Allocation` ca
            LEFT JOIN `tabHarvest Team` t  ON t.name = ca.team_id
            LEFT JOIN `tabEmployee` e      ON e.name = t.team_leader
            WHERE ''' + dc_teams['clause'] +
            " AND IFNULL(ca.team_id, '') != '' "
            ' GROUP BY ca.team_id, t.team_number, e.employee_name ORDER BY crates DESC LIMIT 30',
            dc_teams['params']
        )
        teams = [{'team_number': tr.team_number or '?', 'leader_name': tr.leader_name or '', 'crates': tr.crates or 0} for tr in team_rows_global]

        dc_teams_blk = date_clause('ca.allocated_at')
        teams_blk_params = list(dc_teams_blk['params'])
        teams_blk_block_filter = ''
        if block:
            teams_blk_block_filter = ' AND ca.block_ref = %s'
            teams_blk_params.append(block)

        team_rows_by_block = rows(
            '''
            SELECT ca.block_ref AS block, ca.team_id, t.team_number, e.employee_name AS leader_name, COUNT(*) AS crates
            FROM `tabCrate Allocation` ca
            LEFT JOIN `tabHarvest Team` t  ON t.name = ca.team_id
            LEFT JOIN `tabEmployee` e      ON e.name = t.team_leader
            WHERE ''' + dc_teams_blk['clause'] + teams_blk_block_filter +
            " AND IFNULL(ca.block_ref, '') != '' AND IFNULL(ca.team_id, '') != '' "
            ' GROUP BY ca.block_ref, ca.team_id, t.team_number, e.employee_name ORDER BY ca.block_ref, crates DESC',
            teams_blk_params
        )
        teams_by_block = {}
        for tr in team_rows_by_block:
            b = tr.block
            if b not in teams_by_block: teams_by_block[b] = []
            teams_by_block[b].append({'team_number': tr.team_number or '?', 'leader_name': tr.leader_name or '', 'crates': tr.crates or 0})

        block_options_rows = rows(
            "SELECT DISTINCT block_ref AS block FROM `tabCrate Allocation` "
            "WHERE allocated_at >= DATE_SUB(NOW(), INTERVAL 60 DAY) "
            "AND IFNULL(block_ref, '') != '' ORDER BY block_ref",
            []
        )
        block_options = [r.block for r in block_options_rows if r.block]

        # ─── PLAN TARGET — uses same date_clause as everything else ────────────────────────────────────────────
        dc_plan = date_clause('pd.`date`')
        plan_rows = frappe.db.sql(
            'SELECT SUM(pd.target_crates) AS t FROM `tabAvocado Harvest Plan Day` pd '
            'JOIN `tabAvocado Weekly Harvest Plan` p ON p.name = pd.parent '
            "WHERE p.status IN ('Active','Closed') AND " + dc_plan['clause'],
            tuple(dc_plan['params']), as_dict=True)
        plan_target = int(plan_rows[0].t) if plan_rows and plan_rows[0].t else None

        est_by_block = {r.block: float(r.est_crates or 0) for r in frappe.db.sql(
            'SELECT ceb.block, ceb.est_crates FROM `tabCrop Estimate Block` ceb '
            'WHERE ceb.parent = (SELECT name FROM `tabCrop Estimate` '
            'WHERE harvest_year = YEAR(CURDATE()) AND docstatus = 0 '
            'ORDER BY creation DESC LIMIT 1)', as_dict=True)}

        ytd_by_block = {r.block: int(r.cnt or 0) for r in frappe.db.sql(
            'SELECT block_ref AS block, COUNT(*) AS cnt FROM `tabCrate Allocation` '
            "WHERE YEAR(allocated_at) = YEAR(CURDATE()) AND IFNULL(block_ref,'') != '' "
            'GROUP BY block_ref', as_dict=True)}

        all_blocks = sorted(block_crate_counts.keys())
        ts_lookup = {r['block']: r for r in time_stats_by_block}

        per_block_summary = []
        for b in all_blocks:
            cc = block_crate_counts.get(b, {})
            ts = ts_lookup.get(b, {})
            per_block_summary.append({
                'block':              b,
                'harvested':          cc.get('harvested',          0),
                'in_field':           cc.get('in_field',           0),
                'on_road':            cc.get('on_road',            0),
                'at_packhouse':       cc.get('at_packhouse',       0),
                'still_at_packhouse': cc.get('still_at_packhouse', 0),
                'returned':           cc.get('returned',           0),
                'departed':           cc.get('departed',           0),
                'efficiency_pct':     cc.get('efficiency_pct'),
                'avg_field_min':      ts.get('avg_field_min'),
                'median_field_min':   ts.get('median_field_min'),
                'avg_transit_min':    ts.get('avg_transit_min'),
                'median_transit_min': ts.get('median_transit_min'),
                'avg_total_min':      ts.get('avg_total_min'),
                'samples':            ts.get('samples', 0),
                'hourly_harvested':   block_hourly_harvested.get(b, [0] * 24),
                'hourly_departed':    block_hourly_departed.get(b,  [0] * 24),
                'hourly_received':    block_hourly_received.get(b,  [0] * 24),
                'est_crates':         est_by_block.get(b, 0),
                'ytd_harvested':      ytd_by_block.get(b, 0),
                'quality':            quality_by_block.get(b, []),
                'teams':              teams_by_block.get(b, []),
            })

        frappe.response['message'] = {
            'plan_target': plan_target,
            'totals': {
                'harvested':          total_harvested,
                'in_field':           in_field_now,
                'on_road':            on_road_now,
                'at_packhouse':       at_packhouse,
                'still_at_packhouse': still_at_packhouse,
                'departed':           departed_count,
                'returned':           returned_count,
            },
            'pipeline_per_hour':   pipeline_per_hour,
            'per_block_summary':   per_block_summary,
            'ready_by_block': [
                {'block': b['block'], 'count': b['in_field']}
                for b in per_block_summary if b['in_field'] > 0
            ],
            'quality_categories':  quality_categories,
            'time_stats_by_block': time_stats_by_block,
            'teams':               teams,
            'block_options':       block_options,
            'filter': {
                'preset':    preset,
                'date':      date_str,
                'from_date': from_date,
                'to_date':   to_date,
                'block':     block,
            },
        }

    except Exception as e:
        frappe.log_error('avocado.dashboard_today2', str(e))
        frappe.response['message'] = {'error': str(e)}
