"""Ported from Server Script 'avocado.scan_crate_at_intake' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def scan_crate_at_intake():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_id = str(data.get('crate_id') or '').strip()
        if not crate_id:
            frappe.response['message'] = {'error': 'crate_id is required'}
        else:
            current = frappe.db.sql('''
                SELECT name, team_id, batch_id_ref, status, released_at, released_by
                FROM `tabCrate Allocation`
                WHERE crate_id = %s AND IFNULL(batch_id_ref, '') != ''
                  AND status IN ('In Transit', 'Received')
                ORDER BY creation DESC LIMIT 1
            ''', (crate_id,), as_dict=True)
            is_historical = False
            alloc = None
            if current:
                alloc = current[0]
            else:
                historical = frappe.db.sql('''
                    SELECT name, team_id, batch_id_ref, status, released_at, released_by
                    FROM `tabCrate Allocation`
                    WHERE crate_id = %s AND IFNULL(batch_id_ref, '') != ''
                    ORDER BY creation DESC LIMIT 1
                ''', (crate_id,), as_dict=True)
                if historical:
                    alloc = historical[0]
                    is_historical = True
            if not alloc:
                frappe.response['message'] = {'error': "Crate '" + crate_id + "' has not been collected yet - no batch exists for it."}
            else:
                batch = frappe.db.get_value(
                    'Harvest Delivery Note', alloc.batch_id_ref,
                    ['name', 'batch_id', 'delivery_note', 'farm_code', 'block', 'team_id', 'status', 'grn_number'],
                    as_dict=True
                )
                if not batch:
                    frappe.response['message'] = {'error': "Batch not found for crate '" + crate_id + "'."}
                else:
                    team_leader = ''
                    team_leader_name = ''
                    if alloc.team_id:
                        t = frappe.db.get_value('Harvest Team', alloc.team_id, 'team_leader')
                        if t:
                            emp = frappe.db.get_value('Employee', t, ['name', 'employee_name'], as_dict=True)
                            if emp:
                                team_leader = emp.name
                                team_leader_name = emp.employee_name
                    flr = frappe.db.get_value(
                        'Field Collection', {'harvest_delivery_note': batch.name},
                        ['crate_count', 'truck', 'supervisor', 'departed_at'], as_dict=True
                    )
                    crates_dn = (flr.crate_count if flr else 0) or 0
                    truck = flr.truck if flr else ''
                    truck_label = ''
                    if truck:
                        plate = frappe.db.get_value('Vehicle', truck, 'license_plate')
                        truck_label = plate or truck
                    transit_minutes = 0
                    if flr and flr.departed_at:
                        delta = frappe.utils.now_datetime() - frappe.utils.get_datetime(flr.departed_at)
                        transit_minutes = int(delta.total_seconds() // 60)
                    released_by_name = ''
                    if alloc.released_by:
                        released_by_name = frappe.db.get_value('User', alloc.released_by, 'full_name') or alloc.released_by
                    frappe.response['message'] = {
                        'batch_id': batch.name,
                        'batch_display_id': batch.batch_id,
                        'batch_status': batch.status,
                        'grn_number': batch.grn_number or '',
                        'delivery_note': batch.delivery_note,
                        'farm_code': batch.farm_code,
                        'block': batch.block,
                        'team': batch.team_id,
                        'team_id_ref': alloc.team_id,
                        'team_leader': team_leader,
                        'team_leader_name': team_leader_name,
                        'crates_dn': crates_dn,
                        'transit_minutes': transit_minutes,
                        'vehicle': truck,
                        'license_plate': truck_label,
                        'is_historical': is_historical,
                        'allocation_status': alloc.status or '',
                        'released_at': str(alloc.released_at) if alloc.released_at else None,
                        'released_by': alloc.released_by or '',
                        'released_by_name': released_by_name,
                    }
    except Exception as e:
        frappe.log_error('scan_crate_at_intake', str(e))
        frappe.response['message'] = {'error': str(e)}
