"""Ported from Server Script 'avocado.finalize_truck_load' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def finalize_truck_load():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        truck_load = str(data.get('truck_load') or '').strip()
        user_dn = str(data.get('delivery_note_number') or '').strip()
        user = frappe.session.user
        role_rows = frappe.db.sql('SELECT role FROM `tabHas Role` WHERE parent = %s', (user,))
        roles = []
        for r in role_rows:
            if r and r[0]:
                roles.append(r[0])
        is_clerk = 'Loading Clerk' in roles
        if not is_clerk:
            frappe.response['message'] = {'error': 'Only Loading Clerks can create the delivery note'}
        elif not truck_load:
            frappe.response['message'] = {'error': 'truck_load is required'}
        elif not user_dn:
            frappe.response['message'] = {'error': 'delivery_note_number is required'}
        elif frappe.db.exists('Field Collection', user_dn):
            frappe.response['message'] = {'error': "Delivery Note '" + user_dn + "' already exists"}
        else:
            tl = frappe.db.get_value('Avocado Truck Load', truck_load,
                ['truck', 'status', 'target_crate_count', 'crate_count'], as_dict=True)
            if not tl:
                frappe.response['message'] = {'error': 'Truck load not found'}
            elif tl.status != 'Open':
                frappe.response['message'] = {'error': 'This truck load is already ' + str(tl.status)}
            else:
                allocs = frappe.db.sql('''
                    SELECT name, crate_id, team_id, block_ref, status
                    FROM `tabCrate Allocation`
                    WHERE truck_load = %s AND IFNULL(batch_id_ref, '') = ''
                ''', (truck_load,), as_dict=True)
                if not allocs:
                    frappe.response['message'] = {'error': 'No crates loaded onto this truck'}
                else:
                    block_counts = {}
                    team_counts = {}
                    for a in allocs:
                        if a.block_ref:
                            block_counts[a.block_ref] = block_counts.get(a.block_ref, 0) + 1
                        if a.team_id:
                            team_counts[a.team_id] = team_counts.get(a.team_id, 0) + 1
                    first = allocs[0]
                    primary_team_doc = max(team_counts.items(), key=lambda x: x[1])[0] if team_counts else first.team_id
                    primary_block = max(block_counts.items(), key=lambda x: x[1])[0] if block_counts else (first.block_ref or '')
                    team_number = ''
                    farm_code = ''
                    if primary_team_doc:
                        tn = frappe.db.get_value('Harvest Team', primary_team_doc, 'team_number')
                        if tn:
                            team_number = tn
                    if primary_block:
                        farm_code = frappe.db.get_value('Warehouse', primary_block, 'custom_farm') or ''
                    now = frappe.utils.now_datetime()
                    day_code = str(now.weekday() + 1).zfill(2)
                    week_no = str(now.isocalendar()[1])
                    dn_suffix = user_dn.replace('DN-', 'DN') if user_dn.startswith('DN-') else user_dn
                    batch_id = (str(farm_code) + '-' + str(primary_block) + '-' + dn_suffix + '-' + day_code + '-' + week_no + '-T' + str(team_number))
                    batch = frappe.new_doc('Harvest Delivery Note')
                    batch.batch_id = batch_id
                    batch.team_id = team_number
                    batch.farm_code = farm_code
                    batch.block = primary_block
                    batch.delivery_note = user_dn
                    batch.status = 'In Transit'
                    batch.insert(ignore_permissions=True)
                    load_doc = frappe.new_doc('Field Collection')
                    load_doc.name = user_dn
                    load_doc.harvest_delivery_note = batch.name
                    load_doc.team_id = team_number
                    load_doc.truck = tl.truck
                    load_doc.crate_count = len(allocs)
                    load_doc.delivery_note = user_dn
                    load_doc.status = 'In Transit'
                    load_doc.departed_at = now
                    load_doc.insert(ignore_permissions=True)
                    for a in allocs:
                        frappe.db.set_value('Crate Allocation', a.name, {
                            'status': 'In Transit',
                            'batch_id_ref': batch.name
                        })
                    frappe.db.set_value('Avocado Truck Load', truck_load, {
                        'status': 'Finalized',
                        'finalized_by': user,
                        'finalized_at': now,
                        'field_collection': user_dn,
                        'harvest_delivery_note': batch.name
                    })
                    frappe.db.commit()
                    blocks_summary = []
                    for b, c in block_counts.items():
                        blocks_summary.append({'block': b, 'crate_count': c})
                    teams_summary = []
                    for t, c in team_counts.items():
                        tn = frappe.db.get_value('Harvest Team', t, 'team_number') or t
                        teams_summary.append({'team': tn, 'team_doc': t, 'crate_count': c})
                    frappe.response['message'] = {
                        'delivery_note': user_dn,
                        'batch_id': batch.name,
                        'batch_display_id': batch_id,
                        'status': 'in_transit',
                        'crate_count': len(allocs),
                        'primary_block': primary_block,
                        'primary_team': team_number,
                        'blocks': blocks_summary,
                        'teams': teams_summary,
                        'mixed_blocks': len(block_counts) > 1,
                        'mixed_teams': len(team_counts) > 1,
                        'truck': tl.truck or None,
                        'truck_load': truck_load
                    }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('avocado.finalize_truck_load', str(e))
        frappe.response['message'] = {'error': str(e)}
