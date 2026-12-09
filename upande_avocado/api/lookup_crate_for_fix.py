"""Ported from Server Script 'avocado.lookup_crate_for_fix' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def lookup_crate_for_fix():
    try:
        data = frappe.request.get_json() or {}
        crate_id = str(data.get('crate_id') or '').strip()
        if not crate_id:
            frappe.response.http_status_code = 400
            frappe.response['message'] = {'error': 'crate_id is required'}
        else:
            crate = frappe.db.get_value(
                'Crate Allocation',
                {'crate_id': crate_id},
                ['name', 'crate_id', 'block_ref', 'status', 'team_id', 'harvestor', 'allocated_at', 'batch_id_ref'],
                as_dict=True
            )
            if not crate:
                frappe.response.http_status_code = 404
                frappe.response['message'] = {'error': 'Crate ' + crate_id + ' not found'}
            else:
                team_number = ''
                leader_name = ''
                if crate.team_id:
                    t = frappe.db.get_value('Harvest Team', crate.team_id, ['team_number', 'team_leader'], as_dict=True)
                    if t:
                        team_number = t.team_number or ''
                        if t.team_leader:
                            leader_name = frappe.db.get_value('Employee', t.team_leader, 'employee_name') or ''
                frappe.response['message'] = {
                    'crate_id': crate.crate_id,
                    'doc_name': crate.name,
                    'block': crate.block_ref or '',
                    'status': crate.status or '',
                    'team_id': crate.team_id or '',
                    'team_number': team_number,
                    'leader_name': leader_name,
                    'allocated_at': str(crate.allocated_at or ''),
                    'batch_id': crate.batch_id_ref or ''
                }
    except Exception as e:
        frappe.log_error('lookup_crate_for_fix', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
