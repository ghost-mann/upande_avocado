"""Ported from Server Script 'avocado.scan_crate_for_quality' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def scan_crate_for_quality():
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
                SELECT name, team_id, batch_id_ref, status, harvestor, released_at, released_by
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
                    SELECT name, team_id, batch_id_ref, status, harvestor, released_at, released_by
                    FROM `tabCrate Allocation`
                    WHERE crate_id = %s AND IFNULL(batch_id_ref, '') != ''
                    ORDER BY creation DESC LIMIT 1
                ''', (crate_id,), as_dict=True)
                if historical:
                    alloc = historical[0]
                    is_historical = True
            if not alloc:
                frappe.response['message'] = {'error': "No batch record for crate '" + crate_id + "' yet."}
            else:
                batch = frappe.db.get_value(
                    'Harvest Delivery Note', alloc.batch_id_ref,
                    ['name', 'batch_id', 'delivery_note', 'farm_code', 'block', 'team_id', 'status', 'grn_number'],
                    as_dict=True
                )
                if not batch:
                    frappe.response['message'] = {'error': "Batch not found for crate '" + crate_id + "'."}
                else:
                    supervisor_name = ''
                    truck_label = ''
                    flr = frappe.db.get_value(
                        'Field Collection', {'harvest_delivery_note': batch.name},
                        ['supervisor', 'truck'], as_dict=True
                    )
                    if flr:
                        if flr.supervisor:
                            supervisor_name = frappe.db.get_value('Employee', flr.supervisor, 'employee_name') or flr.supervisor
                        if flr.truck:
                            plate = frappe.db.get_value('Vehicle', flr.truck, 'license_plate')
                            truck_label = plate or flr.truck
                    inspections_count = frappe.db.count('Avocado Quality Inspection', {'harvest_delivery_note': batch.name})
                    released_by_name = ''
                    if alloc.released_by:
                        released_by_name = frappe.db.get_value('User', alloc.released_by, 'full_name') or alloc.released_by
                    frappe.response['message'] = {
                        'crate_id': crate_id,
                        'batch_id': batch.name,
                        'batch_display_id': batch.batch_id,
                        'delivery_note': batch.delivery_note,
                        'farm_code': batch.farm_code,
                        'block': batch.block,
                        'team_id': batch.team_id,
                        'batch_status': batch.status,
                        'grn': batch.grn_number or '',
                        'supervisor': supervisor_name,
                        'truck': truck_label,
                        'inspections_so_far': inspections_count,
                        'is_historical': is_historical,
                        'allocation_status': alloc.status or '',
                        'released_at': str(alloc.released_at) if alloc.released_at else None,
                        'released_by': alloc.released_by or '',
                        'released_by_name': released_by_name,
                    }
    except Exception as e:
        frappe.log_error('scan_crate_for_quality', str(e))
        frappe.response['message'] = {'error': str(e)}
