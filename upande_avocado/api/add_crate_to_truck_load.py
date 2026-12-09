"""Ported from Server Script 'avocado.add_crate_to_truck_load' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def add_crate_to_truck_load():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        crate_id = str(data.get('crate_id') or '').strip()
        truck_load = str(data.get('truck_load') or '').strip()
        if not crate_id:
            frappe.response['message'] = {'error': 'crate_id is required'}
        elif not truck_load:
            frappe.response['message'] = {'error': 'truck_load is required'}
        else:
            tl = frappe.db.get_value('Avocado Truck Load', truck_load,
                ['status', 'crate_count', 'target_crate_count', 'truck'], as_dict=True)
            if not tl:
                frappe.response['message'] = {'error': 'Truck load not found'}
            elif tl.status != 'Open':
                frappe.response['message'] = {'error': 'This truck load is ' + str(tl.status)}
            elif (tl.crate_count or 0) >= (tl.target_crate_count or 0):
                frappe.response['message'] = {'error': 'Truck is full (' + str(tl.crate_count) + '/' + str(tl.target_crate_count) + ')'}
            else:
                rows = frappe.db.sql('''
                    SELECT name, team_id, block_ref, status, batch_id_ref, truck_load
                    FROM `tabCrate Allocation`
                    WHERE crate_id = %s
                      AND IFNULL(batch_id_ref, '') = ''
                      AND status IN ('Filling', 'Full', 'Ready for Collection')
                    ORDER BY creation DESC
                    LIMIT 1
                ''', (crate_id,), as_dict=True)
                if not rows:
                    latest = frappe.db.sql('''
                        SELECT status, batch_id_ref FROM `tabCrate Allocation`
                        WHERE crate_id = %s ORDER BY creation DESC LIMIT 1
                    ''', (crate_id,), as_dict=True)
                    if not latest:
                        frappe.response['message'] = {'error': crate_id + ' has not been scanned in field'}
                    elif latest[0].batch_id_ref:
                        frappe.response['message'] = {'error': crate_id + ' already collected on ' + str(latest[0].batch_id_ref)}
                    else:
                        frappe.response['message'] = {'error': crate_id + ' status is ' + str(latest[0].status)}
                else:
                    row = rows[0]
                    if row.truck_load and row.truck_load != truck_load:
                        frappe.response['message'] = {'error': crate_id + ' is already on truck load ' + str(row.truck_load)}
                    elif row.truck_load == truck_load:
                        frappe.response['message'] = {'error': crate_id + ' is already on this truck'}
                    else:
                        frappe.db.set_value('Crate Allocation', row.name, {
                            'truck_load': truck_load,
                            'truck': tl.truck
                        })
                        new_count = (tl.crate_count or 0) + 1
                        frappe.db.set_value('Avocado Truck Load', truck_load, 'crate_count', new_count)
                        frappe.db.commit()
                        frappe.response['message'] = {
                            'crate_id': crate_id,
                            'truck_load': truck_load,
                            'crate_count': new_count,
                            'target_crate_count': tl.target_crate_count or 0,
                            'is_full': new_count >= (tl.target_crate_count or 0),
                            'team': row.team_id or '',
                            'block': row.block_ref or ''
                        }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.add_crate_to_truck_load', str(e))
        frappe.response['message'] = {'error': str(e)}
