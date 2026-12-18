"""Ported from Server Script 'Avocado Dashboard Quality' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def dashboard_quality():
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

        mb = date_clause('creation')
        mb_params = list(mb['params'])
        mb_block_filter = ''
        if block:
            mb_block_filter = ' AND harvest_delivery_note IN (SELECT name FROM `tabHarvest Delivery Note` WHERE block = %s)'
            mb_params.append(block)
        mb_rows = frappe.db.sql(
            'SELECT name, grn_number, harvest_delivery_note, delivered_kg, exports_kg, rejects_kg, variance_kg, balanced '
            'FROM `tabMass Balance` WHERE ' + mb['clause'] + mb_block_filter + ' '
            'ORDER BY ABS(IFNULL(variance_kg, 0)) DESC LIMIT 50',
            tuple(mb_params), as_dict=True
        )
        mb_out = []
        for m in mb_rows:
            mb_out.append({
                'grn': m.grn_number or m.name,
                'harvest_delivery_note': m.harvest_delivery_note or '',
                'delivered': float(m.delivered_kg or 0),
                'exports': float(m.exports_kg or 0),
                'rejects': float(m.rejects_kg or 0),
                'variance': float(m.variance_kg or 0),
                'balanced': bool(m.balanced)
            })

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
        rejects_by_category = {'pest': 0, 'disease': 0, 'physical_damage': 0, 'physiological_defect': 0, 'other_issue': 0}
        for c in cat_rows:
            key = (c.category or 'other').lower().replace(' ', '_')
            if key in rejects_by_category:
                rejects_by_category[key] = c.cnt or 0
            else:
                rejects_by_category['other_issue'] = rejects_by_category['other_issue'] + (c.cnt or 0)

        wr = date_clause('wr.creation')
        wr_params = list(wr['params'])
        wr_block_filter = ''
        if block:
            wr_block_filter = ' AND hdn.block = %s'
            wr_params.append(block)
        block_rows = frappe.db.sql(
            'SELECT hdn.block AS block, COALESCE(SUM(wr.weight_kg), 0) AS kg, COUNT(*) AS cnt '
            'FROM `tabWeight Record` wr '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = wr.harvest_delivery_note '
            "WHERE wr.record_type = 'Reject' AND " + wr['clause'] + wr_block_filter +
            " AND IFNULL(hdn.block, '') != '' "
            'GROUP BY hdn.block ORDER BY kg DESC LIMIT 20',
            tuple(wr_params), as_dict=True
        )
        rejects_by_block = []
        for b in block_rows:
            rejects_by_block.append({'block': b.block, 'count': b.cnt or 0, 'kg': float(b.kg or 0)})

        stuck_block_filter = ''
        stuck_params = []
        if block:
            stuck_block_filter = ' AND block_ref = %s'
            stuck_params.append(block)
        stuck_rows = frappe.db.sql(
            'SELECT crate_id, status, allocated_at, TIMESTAMPDIFF(HOUR, allocated_at, NOW()) AS hours '
            'FROM `tabCrate Allocation` '
            "WHERE ((status = 'Filling' AND TIMESTAMPDIFF(HOUR, allocated_at, NOW()) > 12) "
            "OR (status = 'Full' AND TIMESTAMPDIFF(HOUR, allocated_at, NOW()) > 12) "
            "OR (status = 'Ready for Collection' AND TIMESTAMPDIFF(HOUR, allocated_at, NOW()) > 8) "
            "OR (status = 'In Transit' AND TIMESTAMPDIFF(HOUR, modified, NOW()) > 4))" + stuck_block_filter +
            ' ORDER BY allocated_at ASC LIMIT 30',
            tuple(stuck_params), as_dict=True
        )
        stuck = []
        for s in stuck_rows:
            stuck.append({'crate_id': s.crate_id, 'status': s.status, 'hours': int(s.hours or 0)})

        gr = date_clause('grn.creation')
        gr_params = list(gr['params'])
        gr_block_filter = ''
        if block:
            gr_block_filter = ' AND hdn.block = %s'
            gr_params.append(block)
        gap_rows = frappe.db.sql(
            'SELECT grn.name AS grn, grn.harvest_delivery_note AS hdn '
            'FROM `tabGoods Receipt Note` grn '
            'JOIN `tabHarvest Delivery Note` hdn ON hdn.name = grn.harvest_delivery_note '
            'WHERE ' + gr['clause'] + gr_block_filter + ' '
            "AND IFNULL(grn.harvest_delivery_note, '') != '' "
            'AND NOT EXISTS (SELECT 1 FROM `tabAvocado Quality Inspection` qi WHERE qi.harvest_delivery_note = grn.harvest_delivery_note) '
            'LIMIT 30',
            tuple(gr_params), as_dict=True
        )
        gaps = []
        for g in gap_rows:
            gaps.append({'grn': g.grn, 'harvest_delivery_note': g.hdn or ''})

        block_options_rows = frappe.db.sql(
            "SELECT DISTINCT block_ref AS block FROM `tabCrate Allocation` WHERE creation >= DATE_SUB(CURDATE(), INTERVAL 60 DAY) AND IFNULL(block_ref, '') != '' ORDER BY block_ref",
            as_dict=True
        )
        block_options = []
        for b in block_options_rows:
            if b.block:
                block_options.append(b.block)

        frappe.response['message'] = {
            'mass_balance': mb_out,
            'rejects_by_category': rejects_by_category,
            'rejects_by_block': rejects_by_block,
            'stuck': stuck,
            'gap_grns': gaps,
            'block_options': block_options
        }
    except Exception as e:
        frappe.log_error('avocado.dashboard_quality', str(e))
        frappe.response['message'] = {'error': str(e)}
