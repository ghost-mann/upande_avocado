"""Ported from Server Script 'Avocado Overview' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def dashboard_today():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})

        preset = str(data.get('preset') or '').strip()
        date_str = str(data.get('date') or '').strip()
        from_date = str(data.get('from_date') or '').strip()
        to_date = str(data.get('to_date') or '').strip()
        block = str(data.get('block') or '').strip()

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

        def with_block(dc, col):
            if not block:
                return dc
            return {'clause': dc['clause'] + ' AND ' + col + ' = %s', 'params': dc['params'] + [block]}

        def cnt(sql, p):
            r = frappe.db.sql(sql, tuple(p))
            return r[0][0] if r and r[0] else 0
        def hourly(sql, p):
            rows = frappe.db.sql(sql, tuple(p), as_dict=True)
            out = {}
            for r in rows:
                out[int(r.h)] = r.cnt or 0
            return out

        ca = with_block(date_clause('creation'), 'block_ref')
        ca_aliased = with_block(date_clause('ca.creation'), 'ca.block_ref')
        fc = date_clause('fc.departed_at')
        grn = date_clause('grn.received_at')
        ret = with_block(date_clause('released_at'), 'block_ref')

        total_today = cnt('SELECT COUNT(*) FROM `tabCrate Allocation` WHERE ' + ca['clause'], ca['params'])
        on_hdn = cnt('SELECT COUNT(*) FROM `tabCrate Allocation` WHERE ' + ca['clause'] + " AND IFNULL(batch_id_ref, '') != ''", ca['params'])
        left_field = total_today - on_hdn

        harvested_h = hourly('SELECT HOUR(creation) AS h, COUNT(*) AS cnt FROM `tabCrate Allocation` WHERE ' + ca['clause'] + ' GROUP BY HOUR(creation)', ca['params'])
        fc_block_filter = ''
        fc_extra = list(fc['params'])
        if block:
            fc_block_filter = ' AND hdn.block = %s'
            fc_extra.append(block)
        departed_h = hourly(
            'SELECT HOUR(fc.departed_at) AS h, COUNT(ca.name) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'JOIN `tabField Collection` fc ON fc.harvest_delivery_note = ca.batch_id_ref '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = ca.batch_id_ref '
            'WHERE ' + fc['clause'] + fc_block_filter + ' GROUP BY HOUR(fc.departed_at)',
            fc_extra
        )
        grn_extra = list(grn['params'])
        grn_block_filter = ''
        if block:
            grn_block_filter = ' AND hdn.block = %s'
            grn_extra.append(block)
        received_h = hourly(
            'SELECT HOUR(grn.received_at) AS h, COUNT(ca.name) AS cnt '
            'FROM `tabCrate Allocation` ca '
            'JOIN `tabGoods Receipt Note` grn ON grn.harvest_delivery_note = ca.batch_id_ref '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = ca.batch_id_ref '
            'WHERE ' + grn['clause'] + grn_block_filter + ' GROUP BY HOUR(grn.received_at)',
            grn_extra
        )
        returned_h = hourly(
            "SELECT HOUR(released_at) AS h, COUNT(*) AS cnt FROM `tabCrate Allocation` WHERE " + ret['clause'] + " AND status = 'Returned' GROUP BY HOUR(released_at)",
            ret['params']
        )
        pipeline = []
        for h in range(24):
            pipeline.append({'hour': h, 'harvested': harvested_h.get(h, 0), 'departed': departed_h.get(h, 0), 'received': received_h.get(h, 0), 'returned': returned_h.get(h, 0)})

        rfc_block_filter = ''
        rfc_params = []
        if block:
            rfc_block_filter = ' AND block_ref = %s'
            rfc_params.append(block)
        rfc_rows = frappe.db.sql(
            "SELECT block_ref AS block, COUNT(*) AS cnt FROM `tabCrate Allocation` "
            "WHERE status = 'Ready for Collection' AND IFNULL(block_ref, '') != ''" + rfc_block_filter +
            " GROUP BY block_ref ORDER BY cnt DESC LIMIT 30",
            tuple(rfc_params), as_dict=True
        )
        ready_by_block = []
        for r in rfc_rows:
            ready_by_block.append({'block': r.block, 'count': r.cnt or 0})

        qi = date_clause('qi.creation')
        qi_params = list(qi['params'])
        qi_block_filter = ''
        if block:
            qi_block_filter = ' AND hdn.block = %s'
            qi_params.append(block)
        cat_rows = frappe.db.sql(
            "SELECT IFNULL(qfi.category, 'other') AS category, COUNT(*) AS cnt "
            'FROM `tabAvocado Quality Fruit Issue` qfi '
            'JOIN `tabAvocado Quality Fruit` qf ON qf.name = qfi.parent '
            'JOIN `tabAvocado Quality Inspection` qi ON qi.name = qf.parent '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = qi.harvest_delivery_note '
            'WHERE ' + qi['clause'] + qi_block_filter + ' GROUP BY qfi.category',
            tuple(qi_params), as_dict=True
        )
        quality_categories = []
        for c in cat_rows:
            quality_categories.append({'category': c.category or 'other', 'count': c.cnt or 0})

        hdn = date_clause('hdn.creation')
        hdn_params = list(hdn['params'])
        hdn_block_filter = ''
        if block:
            hdn_block_filter = ' AND hdn.block = %s'
            hdn_params.append(block)
        time_rows = frappe.db.sql(
            'SELECT hdn.block AS block, hdn.name AS hdn, fc.departed_at AS departed_at, grn.received_at AS received_at, '
            '(SELECT MIN(ca.creation) FROM `tabCrate Allocation` ca WHERE ca.batch_id_ref = hdn.name) AS first_alloc '
            'FROM `tabHarvest Delivery Note` hdn '
            'LEFT JOIN `tabField Collection` fc ON fc.harvest_delivery_note = hdn.name '
            'LEFT JOIN `tabGoods Receipt Note` grn ON grn.harvest_delivery_note = hdn.name '
            "WHERE " + hdn['clause'] + hdn_block_filter + " AND IFNULL(hdn.block, '') != ''",
            tuple(hdn_params), as_dict=True
        )
        block_stats = {}
        for r in time_rows:
            b = r.block
            if b not in block_stats:
                block_stats[b] = {'field_total': 0.0, 'field_count': 0, 'transit_total': 0.0, 'transit_count': 0}
            if r.first_alloc and r.departed_at:
                field_min = (frappe.utils.get_datetime(r.departed_at) - frappe.utils.get_datetime(r.first_alloc)).total_seconds() / 60.0
                block_stats[b]['field_total'] = block_stats[b]['field_total'] + field_min
                block_stats[b]['field_count'] = block_stats[b]['field_count'] + 1
            if r.departed_at and r.received_at:
                transit_min = (frappe.utils.get_datetime(r.received_at) - frappe.utils.get_datetime(r.departed_at)).total_seconds() / 60.0
                block_stats[b]['transit_total'] = block_stats[b]['transit_total'] + transit_min
                block_stats[b]['transit_count'] = block_stats[b]['transit_count'] + 1
        time_stats = []
        for b in block_stats:
            s = block_stats[b]
            afv = round(s['field_total'] / s['field_count'], 1) if s['field_count'] > 0 else None
            atv = round(s['transit_total'] / s['transit_count'], 1) if s['transit_count'] > 0 else None
            time_stats.append({'block': b, 'avg_field_min': afv, 'avg_transit_min': atv, 'samples': max(s['field_count'], s['transit_count'])})
        time_stats.sort(key=lambda x: x['block'])

        team_rows = frappe.db.sql(
            'SELECT ca.team_id, t.team_number, e.employee_name AS leader_name, COUNT(*) AS crates '
            'FROM `tabCrate Allocation` ca '
            'LEFT JOIN `tabHarvest Team` t ON t.name = ca.team_id '
            'LEFT JOIN `tabEmployee` e ON e.name = t.team_leader '
            'WHERE ' + ca_aliased['clause'] + " AND IFNULL(ca.team_id, '') != '' "
            'GROUP BY ca.team_id, t.team_number, e.employee_name '
            'ORDER BY crates DESC LIMIT 30',
            tuple(ca_aliased['params']), as_dict=True
        )
        teams = []
        for tr in team_rows:
            teams.append({'team_number': tr.team_number or '?', 'leader_name': tr.leader_name or '', 'crates': tr.crates or 0})

        block_options_rows = frappe.db.sql(
            "SELECT DISTINCT block_ref AS block FROM `tabCrate Allocation` WHERE creation >= DATE_SUB(CURDATE(), INTERVAL 60 DAY) AND IFNULL(block_ref, '') != '' ORDER BY block_ref",
            as_dict=True
        )
        block_options = []
        for b in block_options_rows:
            if b.block:
                block_options.append(b.block)

        frappe.response['message'] = {
            'totals': {'harvested': total_today, 'collected': on_hdn, 'left_in_field': left_field},
            'pipeline_per_hour': pipeline,
            'ready_by_block': ready_by_block,
            'quality_categories': quality_categories,
            'time_stats_by_block': time_stats,
            'teams': teams,
            'block_options': block_options,
            'filter': {'preset': preset, 'date': date_str, 'from_date': from_date, 'to_date': to_date, 'block': block}
        }
    except Exception as e:
        frappe.log_error('avocado.dashboard_today', str(e))
        frappe.response['message'] = {'error': str(e)}
