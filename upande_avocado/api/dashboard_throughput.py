"""Ported from Server Script 'avocado.dashboard_throughput' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def dashboard_throughput():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        plan_name = str(data.get('plan') or '').strip()
        farm_filter = str(data.get('farm') or '').strip()

        plan_rows = frappe.db.sql(
            'SELECT name, farm, year, week_number, week_start_date, status, total_target '
            'FROM `tabAvocado Weekly Harvest Plan` ORDER BY year DESC, week_number DESC LIMIT 60',
            as_dict=True
        )
        plans = []
        for p in plan_rows:
            plans.append({
                'name': p.name,
                'farm': p.farm,
                'year': p.year,
                'week_number': p.week_number,
                'week_start_date': str(p.week_start_date) if p.week_start_date else None,
                'status': p.status,
                'total_target': p.total_target or 0,
            })

        selected = None
        if plan_name:
            for p in plans:
                if p['name'] == plan_name:
                    selected = p
                    break
        if not selected and farm_filter:
            for p in plans:
                if p['farm'] == farm_filter:
                    selected = p
                    break
        if not selected and plans:
            for p in plans:
                if p['status'] == 'Active':
                    selected = p
                    break
            if not selected:
                selected = plans[0]

        farms_rows = frappe.db.sql('SELECT DISTINCT farm FROM `tabAvocado Weekly Harvest Plan` ORDER BY farm', as_dict=True)
        farm_options = []
        for f in farms_rows:
            if f.farm:
                farm_options.append(f.farm)

        days_out = []
        totals = {'target': 0, 'actual': 0, 'variance': 0, 'man_days': 0.0, 'crates_per_md': 0.0}
        plan_meta = None

        if selected:
            full = frappe.db.get_value('Avocado Weekly Harvest Plan', selected['name'],
                ['name', 'farm', 'year', 'week_number', 'week_start_date', 'status', 'total_target', 'total_man_days', 'notes'], as_dict=True)
            plan_meta = {
                'name': full.name, 'farm': full.farm, 'year': full.year,
                'week_number': full.week_number,
                'week_start_date': str(full.week_start_date) if full.week_start_date else None,
                'status': full.status, 'total_target': full.total_target or 0,
                'total_man_days': float(full.total_man_days or 0), 'notes': full.notes or ''
            }
            day_rows = frappe.db.sql(
                'SELECT date, target_crates, man_days FROM `tabAvocado Harvest Plan Day` '
                'WHERE parent = %s ORDER BY date',
                (selected['name'],), as_dict=True
            )
            weekday_labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            for d in day_rows:
                actual = 0
                first_at = None
                last_at = None
                if d.date:
                    actual_rows = frappe.db.sql(
                        'SELECT COUNT(*) AS cnt, MIN(ca.creation) AS first_at, MAX(ca.creation) AS last_at '
                        'FROM `tabCrate Allocation` ca '
                        'LEFT JOIN `tabWarehouse` w ON w.name = ca.block_ref '
                        'WHERE DATE(ca.creation) = %s AND w.custom_farm = %s',
                        (str(d.date), full.farm), as_dict=True
                    )
                    if actual_rows and actual_rows[0]:
                        actual = actual_rows[0].cnt or 0
                        first_at = actual_rows[0].first_at
                        last_at = actual_rows[0].last_at
                target = d.target_crates or 0
                md = float(d.man_days or 0)
                cpm = (actual / md) if md > 0 else 0
                wd_idx = frappe.utils.get_datetime(d.date).weekday() if d.date else 0
                days_out.append({
                    'date': str(d.date) if d.date else None,
                    'day_label': weekday_labels[wd_idx],
                    'target_crates': target,
                    'actual_crates': actual,
                    'variance': target - actual,
                    'man_days': md,
                    'crates_per_md': round(cpm, 1) if md > 0 else None,
                    'first_at': str(first_at) if first_at else None,
                    'last_at': str(last_at) if last_at else None,
                })
                totals['target'] = totals['target'] + target
                totals['actual'] = totals['actual'] + actual
                totals['man_days'] = totals['man_days'] + md
            totals['variance'] = totals['target'] - totals['actual']
            if totals['man_days'] > 0:
                totals['crates_per_md'] = round(totals['actual'] / totals['man_days'], 1)

        frappe.response['message'] = {
            'plans': plans,
            'farm_options': farm_options,
            'plan': plan_meta,
            'days': days_out,
            'totals': totals,
        }
    except Exception as e:
        frappe.log_error('avocado.dashboard_throughput', str(e))
        frappe.response['message'] = {'error': str(e)}
