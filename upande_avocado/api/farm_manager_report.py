"""Ported from Server Script 'avocado.farm_manager_report' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def farm_manager_report():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        period = str(data.get('period') or 'today').strip()
        if period == 'yesterday':
            date_clause = 'DATE(ca.allocated_at) = DATE_SUB(CURDATE(), INTERVAL 1 DAY)'
            label = 'Yesterday'
        elif period == 'week':
            date_clause = 'ca.allocated_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)'
            label = 'Last 7 days'
        elif period == 'month':
            date_clause = 'ca.allocated_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)'
            label = 'Last 30 days'
        else:
            date_clause = 'DATE(ca.allocated_at) = CURDATE()'
            label = 'Today'
            period = 'today'

        IN_FIELD = "('In Field','Filling','Full','Ready for Collection')"
        ON_ROAD = "('Released','In Transit')"
        AT_PACK = "('Received','Returned')"
        RETURNED = "('Returned')"

        totals_rows = frappe.db.sql(
            'SELECT '
            'COUNT(*) AS harvested, '
            'SUM(CASE WHEN status IN ' + IN_FIELD + ' THEN 1 ELSE 0 END) AS in_field, '
            'SUM(CASE WHEN status IN ' + ON_ROAD + ' THEN 1 ELSE 0 END) AS on_road, '
            'SUM(CASE WHEN status IN ' + AT_PACK + ' THEN 1 ELSE 0 END) AS at_packhouse, '
            'SUM(CASE WHEN status IN ' + RETURNED + ' THEN 1 ELSE 0 END) AS returned '
            'FROM `tabCrate Allocation` ca WHERE ' + date_clause,
            as_dict=True
        )
        t = totals_rows[0] if totals_rows else {}
        t_harvested = int(t.get('harvested') or 0)
        t_at_pack = int(t.get('at_packhouse') or 0)

        team_rows = frappe.db.sql(
            'SELECT '
            'ca.team_id, t.team_number, e.employee_name AS leader_name, '
            'COUNT(*) AS harvested, '
            'SUM(CASE WHEN ca.status IN ' + IN_FIELD + ' THEN 1 ELSE 0 END) AS in_field, '
            'SUM(CASE WHEN ca.status IN ' + ON_ROAD + ' THEN 1 ELSE 0 END) AS on_road, '
            'SUM(CASE WHEN ca.status IN ' + AT_PACK + ' THEN 1 ELSE 0 END) AS at_packhouse, '
            'SUM(CASE WHEN ca.status IN ' + RETURNED + ' THEN 1 ELSE 0 END) AS returned '
            'FROM `tabCrate Allocation` ca '
            'LEFT JOIN `tabHarvest Team` t ON t.name = ca.team_id '
            'LEFT JOIN `tabEmployee` e ON e.name = t.team_leader '
            'WHERE ' + date_clause + " AND IFNULL(ca.team_id, '') != '' "
            'GROUP BY ca.team_id, t.team_number, e.employee_name '
            'ORDER BY harvested DESC',
            as_dict=True
        )
        teams = []
        for r in team_rows:
            h = int(r.harvested or 0)
            ap = int(r.at_packhouse or 0)
            rate = round((float(ap) / float(h) * 100.0), 1) if h > 0 else None
            teams.append({
                'team_id': r.team_id,
                'team_number': r.team_number or '?',
                'leader_name': r.leader_name or '',
                'harvested': h,
                'in_field': int(r.in_field or 0),
                'on_road': int(r.on_road or 0),
                'at_packhouse': ap,
                'returned': int(r.returned or 0),
                'delivery_rate_pct': rate
            })

        block_rows = frappe.db.sql(
            'SELECT '
            'ca.block_ref AS block, '
            'COUNT(*) AS harvested, '
            'SUM(CASE WHEN ca.status IN ' + AT_PACK + ' THEN 1 ELSE 0 END) AS at_packhouse, '
            'COUNT(DISTINCT ca.team_id) AS teams_active '
            'FROM `tabCrate Allocation` ca '
            'WHERE ' + date_clause + " AND IFNULL(ca.block_ref, '') != '' "
            'GROUP BY ca.block_ref '
            'ORDER BY harvested DESC',
            as_dict=True
        )
        blocks = []
        for r in block_rows:
            h = int(r.harvested or 0)
            ap = int(r.at_packhouse or 0)
            rate = round((float(ap) / float(h) * 100.0), 1) if h > 0 else None
            blocks.append({
                'block': r.block,
                'harvested': h,
                'at_packhouse': ap,
                'delivery_rate_pct': rate,
                'teams_active': int(r.teams_active or 0)
            })

        overall_rate = round((float(t_at_pack) / float(t_harvested) * 100.0), 1) if t_harvested > 0 else None

        frappe.response['message'] = {
            'period': period,
            'label': label,
            'totals': {
                'harvested': t_harvested,
                'in_field': int(t.get('in_field') or 0),
                'on_road': int(t.get('on_road') or 0),
                'at_packhouse': t_at_pack,
                'returned': int(t.get('returned') or 0),
                'delivery_rate_pct': overall_rate
            },
            'teams': teams,
            'blocks': blocks
        }
    except Exception as e:
        frappe.log_error('farm_manager_report', str(e))
        frappe.response['message'] = {'error': str(e)}
