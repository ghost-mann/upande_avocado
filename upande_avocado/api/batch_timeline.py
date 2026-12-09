"""Ported from Server Script 'Avocado Batch Timeline' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def batch_timeline():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        batch = str(data.get('batch') or '').strip()
        if not batch:
            frappe.response['message'] = {'error': 'batch is required'}
        else:
            hdn = frappe.db.get_value('Harvest Delivery Note', batch,
                ['name', 'batch_id', 'delivery_note', 'team_id', 'block', 'farm_code',
                 'status', 'grn_number', 'creation'], as_dict=True)
            if not hdn:
                frappe.response['message'] = {'error': 'Batch not found'}
            else:
                events = []

                tl_name = frappe.db.sql(
                    'SELECT DISTINCT truck_load FROM `tabCrate Allocation` '
                    "WHERE batch_id_ref = %s AND IFNULL(truck_load, '') != '' LIMIT 1",
                    (hdn.name,)
                )
                tl_id = tl_name[0][0] if tl_name and tl_name[0] else None

                if tl_id:
                    tl = frappe.db.get_value('Avocado Truck Load', tl_id,
                        ['name', 'truck', 'target_crate_count', 'started_by', 'started_at',
                         'finalized_by', 'finalized_at'], as_dict=True)
                    if tl:
                        starter_name = ''
                        if tl.started_by:
                            starter_name = frappe.db.get_value('User', tl.started_by, 'full_name') or tl.started_by
                        if tl.started_at:
                            events.append({
                                'at': str(tl.started_at),
                                'icon': 'truck',
                                'text': 'Truck Load ' + tl.name + ' opened (target ' + str(tl.target_crate_count or 0) + ' crates) by ' + starter_name
                            })
                        finalizer = ''
                        if tl.finalized_by:
                            finalizer = frappe.db.get_value('User', tl.finalized_by, 'full_name') or tl.finalized_by
                        if tl.finalized_at:
                            events.append({
                                'at': str(tl.finalized_at),
                                'icon': 'check',
                                'text': 'Delivery Note ' + (hdn.delivery_note or '') + ' created by ' + finalizer
                            })

                scan_rows = frappe.db.sql(
                    'SELECT ca.crate_id, ca.modified, ca.loaded_by, u.full_name '
                    'FROM `tabCrate Allocation` ca '
                    'LEFT JOIN `tabUser` u ON u.name = ca.loaded_by '
                    'WHERE ca.batch_id_ref = %s '
                    'ORDER BY ca.modified ASC',
                    (hdn.name,), as_dict=True
                )
                loader_groups = {}
                for s in scan_rows:
                    loader = s.full_name or s.loaded_by or 'unknown'
                    if loader not in loader_groups:
                        loader_groups[loader] = {'count': 0, 'first_at': s.modified, 'last_at': s.modified}
                    loader_groups[loader]['count'] = loader_groups[loader]['count'] + 1
                    loader_groups[loader]['last_at'] = s.modified
                for loader, info in loader_groups.items():
                    events.append({
                        'at': str(info['first_at']) if info['first_at'] else None,
                        'icon': 'scan',
                        'text': loader + ' scanned ' + str(info['count']) + ' crate' + ('' if info['count'] == 1 else 's') + ' onto the truck'
                    })

                fc = frappe.db.get_value('Field Collection', {'harvest_delivery_note': hdn.name},
                    ['name', 'truck', 'departed_at', 'crate_count', 'supervisor'], as_dict=True)
                if fc and fc.departed_at:
                    truck_label = fc.truck or ''
                    if fc.truck:
                        plate = frappe.db.get_value('Vehicle', fc.truck, 'license_plate')
                        truck_label = plate or fc.truck
                    events.append({
                        'at': str(fc.departed_at),
                        'icon': 'depart',
                        'text': 'Departed field on ' + truck_label
                    })

                grn = frappe.db.get_value('Goods Receipt Note', {'harvest_delivery_note': hdn.name},
                    ['name', 'grn_number', 'received_at', 'received_by', 'consolidated_delivery_note'], as_dict=True)
                if grn:
                    if grn.received_at:
                        events.append({
                            'at': str(grn.received_at),
                            'icon': 'arrive',
                            'text': 'Arrived at packhouse'
                        })
                    events.append({
                        'at': str(grn.received_at) if grn.received_at else str(hdn.creation),
                        'icon': 'grn',
                        'text': 'GRN ' + (grn.grn_number or grn.name) + ' created' + (' (consolidated DN)' if grn.consolidated_delivery_note else '')
                    })

                kg_rows = frappe.db.sql(
                    'SELECT COALESCE(SUM(weight_kg), 0) AS kg, MIN(recorded_at) AS first_at, MAX(recorded_at) AS last_at, COUNT(*) AS cnt '
                    "FROM `tabWeight Record` WHERE batch_id = %s AND record_type = 'Incoming'",
                    (hdn.name,), as_dict=True
                )
                if kg_rows and kg_rows[0] and kg_rows[0].cnt and kg_rows[0].cnt > 0:
                    kr = kg_rows[0]
                    events.append({
                        'at': str(kr.last_at) if kr.last_at else None,
                        'icon': 'weigh',
                        'text': 'Incoming weight recorded: ' + str(round(float(kr.kg or 0), 1)) + ' kg across ' + str(kr.cnt) + ' weight record' + ('' if kr.cnt == 1 else 's')
                    })

                qi_rows = frappe.db.sql(
                    'SELECT name, creation FROM `tabAvocado Quality Inspection` '
                    'WHERE harvest_delivery_note = %s ORDER BY creation ASC',
                    (hdn.name,), as_dict=True
                )
                for qi in qi_rows:
                    events.append({
                        'at': str(qi.creation) if qi.creation else None,
                        'icon': 'quality',
                        'text': 'Quality inspection ' + qi.name + ' recorded'
                    })

                release_rows = frappe.db.sql(
                    'SELECT released_at, released_by, u.full_name, COUNT(*) AS cnt '
                    'FROM `tabCrate Allocation` ca '
                    'LEFT JOIN `tabUser` u ON u.name = ca.released_by '
                    "WHERE ca.batch_id_ref = %s AND ca.status = 'Returned' "
                    'GROUP BY released_at, released_by, u.full_name '
                    'ORDER BY released_at ASC',
                    (hdn.name,), as_dict=True
                )
                for rr in release_rows:
                    releaser = rr.full_name or rr.released_by or 'unknown'
                    events.append({
                        'at': str(rr.released_at) if rr.released_at else None,
                        'icon': 'release',
                        'text': str(rr.cnt) + ' crate' + ('' if rr.cnt == 1 else 's') + ' released back to field by ' + releaser
                    })

                sortable = []
                for e in events:
                    key = e['at'] or '0000-00-00 00:00:00'
                    sortable.append((key, e))
                sortable.sort(key=lambda x: x[0])
                ordered = []
                for k, e in sortable:
                    ordered.append(e)

                frappe.response['message'] = {
                    'batch': {
                        'name': hdn.name,
                        'batch_id': hdn.batch_id or hdn.name,
                        'delivery_note': hdn.delivery_note or '',
                        'team': hdn.team_id or '',
                        'block': hdn.block or '',
                        'farm_code': hdn.farm_code or '',
                        'status': hdn.status or '',
                        'grn': hdn.grn_number or (grn.grn_number if grn else ''),
                    },
                    'events': ordered
                }
    except Exception as e:
        frappe.log_error('avocado.batch_timeline', str(e))
        frappe.response['message'] = {'error': str(e)}
