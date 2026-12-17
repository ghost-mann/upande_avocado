"""Ported from Server Script 'Avocado Dashboard Batches' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def dashboard_batches():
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
        if not date_str:
            date_str = str(frappe.utils.nowdate())

        where_clause = 'DATE(hdn.creation) = %s'
        params = [date_str]
        ca_where = 'DATE(creation) = %s'
        ca_params = [date_str]
        from_date = str(data.get('from_date') or '').strip()
        to_date = str(data.get('to_date') or '').strip()
        if from_date and to_date:
            where_clause = 'DATE(hdn.creation) BETWEEN %s AND %s'; params = [from_date, to_date]
            ca_where = 'DATE(creation) BETWEEN %s AND %s'; ca_params = [from_date, to_date]
        elif preset == 'all':
            where_clause = '1=1'; params = []
            ca_where = '1=1'; ca_params = []
        elif preset == 'week':
            where_clause = 'hdn.creation >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)'; params = []
            ca_where = 'creation >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)'; ca_params = []
        elif preset == 'month':
            where_clause = 'hdn.creation >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)'; params = []
            ca_where = 'creation >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)'; ca_params = []
        elif preset == 'yesterday':
            where_clause = 'DATE(hdn.creation) = DATE_SUB(CURDATE(), INTERVAL 1 DAY)'; params = []
            ca_where = 'DATE(creation) = DATE_SUB(CURDATE(), INTERVAL 1 DAY)'; ca_params = []

        status_filter = str(data.get('status') or '').strip()
        block_filter = str(data.get('block') or '').strip()
        team_filter = str(data.get('team') or '').strip()
        extra = []
        if status_filter:
            extra.append('hdn.status = %s'); params.append(status_filter)
        if block_filter:
            extra.append('hdn.block = %s'); params.append(block_filter)
        if team_filter:
            extra.append('hdn.team_id = %s'); params.append(team_filter)
        full_where = where_clause
        if extra:
            full_where = where_clause + ' AND ' + ' AND '.join(extra)

        sql = ('SELECT '
               'hdn.name AS batch_name, hdn.batch_id AS batch_display_id, hdn.delivery_note, '
               'hdn.team_id, hdn.block, hdn.farm_code, hdn.status AS batch_status, '
               'hdn.grn_number AS hdn_grn_number, hdn.creation AS batch_created_at, '
               'fc.name AS field_collection, fc.truck, fc.departed_at, fc.crate_count AS dn_crate_count, fc.supervisor, '
               'v.license_plate, '
               'grn.name AS grn_name, grn.received_at AS grn_received_at, grn.status AS grn_status '
               'FROM `tabHarvest Delivery Note` hdn '
               'LEFT JOIN `tabField Collection` fc ON fc.harvest_delivery_note = hdn.name '
               'LEFT JOIN `tabVehicle` v ON v.name = fc.truck '
               'LEFT JOIN `tabGoods Receipt Note` grn ON grn.harvest_delivery_note = hdn.name '
               'WHERE ' + full_where + ' ORDER BY hdn.creation DESC')
        rows = frappe.db.sql(sql, tuple(params), as_dict=True)

        hdn_names = []
        for r in rows:
            hdn_names.append(r.batch_name)

        crate_stats = {}
        if hdn_names:
            ph = ', '.join(['%s'] * len(hdn_names))
            crate_rows = frappe.db.sql(
                'SELECT batch_id_ref, status, COUNT(*) AS cnt FROM `tabCrate Allocation` '
                'WHERE batch_id_ref IN (' + ph + ') GROUP BY batch_id_ref, status',
                tuple(hdn_names), as_dict=True
            )
            for cr in crate_rows:
                ref = cr.batch_id_ref
                if ref not in crate_stats:
                    crate_stats[ref] = {'total': 0, 'returned': 0, 'received': 0, 'in_transit': 0}
                cnt = cr.cnt or 0
                crate_stats[ref]['total'] = crate_stats[ref]['total'] + cnt
                if cr.status == 'Returned':
                    crate_stats[ref]['returned'] = cnt
                elif cr.status == 'Received':
                    crate_stats[ref]['received'] = cnt
                elif cr.status == 'In Transit':
                    crate_stats[ref]['in_transit'] = cnt

        weight_stats = {}
        if hdn_names:
            ph = ', '.join(['%s'] * len(hdn_names))
            wt_rows = frappe.db.sql(
                'SELECT batch_id, COALESCE(SUM(weight_kg), 0) AS kg FROM `tabWeight Record` '
                "WHERE batch_id IN (" + ph + ") AND record_type = 'Incoming' GROUP BY batch_id",
                tuple(hdn_names), as_dict=True
            )
            for w in wt_rows:
                weight_stats[w.batch_id] = float(w.kg or 0)

        now = frappe.utils.now_datetime()
        batches_out = []
        in_transit_count = 0; received_count = 0; grns_count = 0
        total_loaded = 0; total_returned = 0; total_kg = 0.0

        for r in rows:
            stats = crate_stats.get(r.batch_name, {'total': 0, 'returned': 0})
            crates_loaded = stats.get('total', 0)
            crates_returned = stats.get('returned', 0)
            all_returned = (crates_loaded > 0 and crates_returned == crates_loaded)
            kg = weight_stats.get(r.batch_name, 0.0)
            transit_minutes = 0
            if r.departed_at:
                departed_dt = frappe.utils.get_datetime(r.departed_at)
                if r.grn_received_at:
                    delta = frappe.utils.get_datetime(r.grn_received_at) - departed_dt
                else:
                    delta = now - departed_dt
                transit_minutes = int(delta.total_seconds() // 60)
            status = r.batch_status or 'Unknown'
            grn = r.grn_name or r.hdn_grn_number or ''
            if status == 'In Transit':
                in_transit_count = in_transit_count + 1
            if status == 'Received' or status == 'Closed':
                received_count = received_count + 1
            if grn:
                grns_count = grns_count + 1
            total_loaded = total_loaded + crates_loaded
            total_returned = total_returned + crates_returned
            total_kg = total_kg + kg
            batches_out.append({
                'name': r.batch_name, 'batch_id': r.batch_display_id or r.batch_name,
                'delivery_note': r.delivery_note or '', 'field_collection': r.field_collection or '',
                'truck': r.truck or '', 'license_plate': r.license_plate or r.truck or '',
                'block': r.block or '', 'team': r.team_id or '', 'farm_code': r.farm_code or '',
                'crates_loaded': crates_loaded, 'crates_returned': crates_returned,
                'all_returned': all_returned,
                'departed_at': str(r.departed_at) if r.departed_at else None,
                'received_at': str(r.grn_received_at) if r.grn_received_at else None,
                'transit_minutes': transit_minutes, 'status': status,
                'supervisor': r.supervisor or '', 'grn': grn,
                'created_at': str(r.batch_created_at) if r.batch_created_at else None,
                'total_kg': kg,
            })

        ca_full = ca_where
        if block_filter:
            ca_full = ca_full + ' AND block_ref = %s'
            ca_params.append(block_filter)
        harvested_in_range = 0
        collected_in_range = 0
        rh = frappe.db.sql('SELECT COUNT(*) FROM `tabCrate Allocation` WHERE ' + ca_full, tuple(ca_params))
        if rh and rh[0]:
            harvested_in_range = rh[0][0] or 0
        rc = frappe.db.sql("SELECT COUNT(*) FROM `tabCrate Allocation` WHERE " + ca_full + " AND IFNULL(batch_id_ref, '') != ''", tuple(ca_params))
        if rc and rc[0]:
            collected_in_range = rc[0][0] or 0
        left_in_field = harvested_in_range - collected_in_range

        frappe.response['message'] = {
            'date': date_str, 'preset': preset,
            'kpis': {
                'batches': len(batches_out), 'in_transit': in_transit_count,
                'received': received_count, 'grns_created': grns_count,
                'crates_loaded': total_loaded, 'crates_returned': total_returned,
                'total_kg': total_kg,
                'harvested': harvested_in_range, 'collected': collected_in_range, 'left_in_field': left_in_field
            },
            'batches': batches_out
        }
    except Exception as e:
        frappe.log_error('avocado.dashboard_batches', str(e))
        frappe.response['message'] = {'error': str(e)}
