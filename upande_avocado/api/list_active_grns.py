"""Ported from Server Script 'avocado.list_active_grns' (v15 kaitet-group, modified 2026-05-15)."""

import frappe


@frappe.whitelist()
def list_active_grns():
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
            date_clause = 'DATE(grn.received_at) = DATE_SUB(CURDATE(), INTERVAL 1 DAY)'
        elif period == 'week':
            date_clause = 'grn.received_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)'
        else:
            date_clause = 'DATE(grn.received_at) = CURDATE()'
            period = 'today'

        rows = frappe.db.sql(
            'SELECT grn.name AS grn, grn.received_at, grn.farm, grn.block, '
            'grn.consolidated_delivery_note, grn.status, '
            '(SELECT COUNT(*) FROM `tabHarvest Delivery Note` hdn WHERE hdn.grn_number = grn.name) AS dn_count, '
            '(SELECT COUNT(*) FROM `tabCrate Allocation` ca JOIN `tabHarvest Delivery Note` hdn2 ON hdn2.name = ca.batch_id_ref WHERE hdn2.grn_number = grn.name) AS crate_count '
            'FROM `tabGoods Receipt Note` grn '
            'WHERE ' + date_clause + ' '
            'ORDER BY grn.received_at DESC',
            as_dict=True
        )

        out = []
        for r in rows:
            out.append({
                'grn': r.grn,
                'received_at': str(r.received_at or ''),
                'farm': r.farm or '',
                'block': r.block or '',
                'is_consolidated': bool(r.consolidated_delivery_note),
                'status': r.status or '',
                'dn_count': int(r.dn_count or 0),
                'crate_count': int(r.crate_count or 0)
            })
        frappe.response['message'] = {'period': period, 'grns': out}
    except Exception as e:
        frappe.log_error('list_active_grns', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
