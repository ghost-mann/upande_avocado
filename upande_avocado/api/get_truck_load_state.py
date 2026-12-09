"""Ported from Server Script 'avocado.get_truck_load_state' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def get_truck_load_state():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        truck_load = str(data.get('truck_load') or '').strip()
        if not truck_load:
            frappe.response['message'] = {'error': 'truck_load is required'}
        else:
            tl = frappe.db.get_value('Avocado Truck Load', truck_load,
                ['truck', 'target_crate_count', 'crate_count', 'status', 'started_by', 'started_at'],
                as_dict=True)
            if not tl:
                frappe.response['message'] = {'error': 'Truck load not found'}
            else:
                plate = frappe.db.get_value('Vehicle', tl.truck, 'license_plate') or tl.truck
                rows = frappe.db.sql('''
                    SELECT ca.crate_id, ca.team_id, ca.block_ref, ca.modified
                    FROM `tabCrate Allocation` ca
                    WHERE ca.truck_load = %s
                    ORDER BY ca.modified DESC
                ''', (truck_load,), as_dict=True)
                crates = []
                block_counts = {}
                team_counts = {}
                for r in rows:
                    crates.append({
                        'crate_id': r.crate_id,
                        'team': r.team_id or '',
                        'block': r.block_ref or '',
                        'loaded_at': str(r.modified) if r.modified else None
                    })
                    if r.block_ref:
                        block_counts[r.block_ref] = block_counts.get(r.block_ref, 0) + 1
                    if r.team_id:
                        team_counts[r.team_id] = team_counts.get(r.team_id, 0) + 1
                target = tl.target_crate_count or 0
                count = len(crates)
                block_summary = [{'block': b, 'count': c} for b, c in block_counts.items()]
                team_summary = [{'team': t, 'count': c} for t, c in team_counts.items()]
                frappe.response['message'] = {
                    'name': truck_load,
                    'truck': tl.truck,
                    'license_plate': plate,
                    'target_crate_count': target,
                    'crate_count': count,
                    'status': tl.status,
                    'started_by': tl.started_by,
                    'started_at': str(tl.started_at) if tl.started_at else None,
                    'is_full': count >= target,
                    'crates': crates,
                    'block_breakdown': block_summary,
                    'team_breakdown': team_summary
                }
    except Exception as e:
        frappe.log_error('avocado.get_truck_load_state', str(e))
        frappe.response['message'] = {'error': str(e)}
