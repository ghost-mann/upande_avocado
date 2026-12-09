"""Ported from Server Script 'avocado.list_non_export_stock' (v15 kaitet-group, modified 2026-05-15)."""

import frappe


@frappe.whitelist()
def list_non_export_stock():
    try:
        rows = frappe.db.sql(
            "SELECT hdn.grn_number AS grn, hdn.farm_code AS farm, hdn.block AS block, "
            "COUNT(*) AS entries, COALESCE(SUM(wr.weight_kg), 0) AS total_kg, "
            "MAX(wr.recorded_at) AS latest_at "
            "FROM `tabWeight Record` wr "
            "JOIN `tabHarvest Delivery Note` hdn ON hdn.name = wr.harvest_delivery_note "
            "WHERE wr.record_type = 'Reject' AND IFNULL(hdn.grn_number,'') != '' "
            "GROUP BY hdn.grn_number, hdn.farm_code, hdn.block "
            "ORDER BY MAX(wr.recorded_at) DESC",
            as_dict=True
        )
        out = []
        grand_total = 0.0
        grand_entries = 0
        for r in rows:
            kg = round(float(r.total_kg or 0), 2)
            entries = int(r.entries or 0)
            grand_total = grand_total + kg
            grand_entries = grand_entries + entries
            out.append({
                'grn': r.grn,
                'farm': r.farm or '',
                'block': r.block or '',
                'entries': entries,
                'total_kg': kg,
                'latest_at': str(r.latest_at or '')
            })
        frappe.response['message'] = {
            'rows': out,
            'totals': {
                'grn_count': len(out),
                'entries': grand_entries,
                'total_kg': round(grand_total, 2)
            }
        }
    except Exception as e:
        frappe.log_error('list_non_export_stock', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
