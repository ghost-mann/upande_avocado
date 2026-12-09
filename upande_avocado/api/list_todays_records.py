"""Ported from Server Script 'avocado.list_todays_records' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def list_todays_records():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        date_str = str(data.get('date') or '').strip()
        if not date_str:
            date_str = str(frappe.utils.nowdate())

        grns_raw = frappe.db.sql('''
            SELECT name, grn_number, harvest_delivery_note, consolidated_delivery_note,
                   crate_count, received_at, creation, status, vehicle, farm, block
            FROM `tabGoods Receipt Note`
            WHERE DATE(creation) = %s
            ORDER BY creation DESC
        ''', (date_str,), as_dict=True)

        grn_to_hdns = {}
        for g in grns_raw:
            hdns = []
            if g.harvest_delivery_note:
                hdns.append(g.harvest_delivery_note)
            if g.consolidated_delivery_note:
                cdn_rows = frappe.db.sql('''
                    SELECT harvest_delivery_note FROM `tabAvocado Consolidated DN Item`
                    WHERE parent = %s AND IFNULL(harvest_delivery_note, '') != ''
                ''', (g.consolidated_delivery_note,), as_dict=True)
                for r in cdn_rows:
                    if r.harvest_delivery_note and r.harvest_delivery_note not in hdns:
                        hdns.append(r.harvest_delivery_note)
            grn_to_hdns[g.name] = hdns

        hdn_to_grn = {}
        for grn_name, hdns in grn_to_hdns.items():
            for h in hdns:
                hdn_to_grn[h] = grn_name

        grns_out = []
        for g in grns_raw:
            hdns = grn_to_hdns[g.name]
            unreleased = 0
            total_kg = 0.0
            if hdns:
                placeholders = ', '.join(['%s'] * len(hdns))
                urel = frappe.db.sql(
                    'SELECT COUNT(*) FROM `tabCrate Allocation` WHERE batch_id_ref IN (' + placeholders + ") AND status = 'Received'",
                    tuple(hdns)
                )
                if urel and urel[0]:
                    unreleased = urel[0][0] or 0
                kg_rows = frappe.db.sql(
                    'SELECT COALESCE(SUM(weight_kg), 0) FROM `tabWeight Record` WHERE batch_id IN (' + placeholders + ") AND record_type = 'Incoming'",
                    tuple(hdns)
                )
                if kg_rows and kg_rows[0] and kg_rows[0][0] is not None:
                    total_kg = float(kg_rows[0][0])
            grns_out.append({
                'name': g.name,
                'grn_number': g.grn_number or g.name,
                'dn_count': len(hdns),
                'crate_count': g.crate_count or 0,
                'total_kg': total_kg,
                'unreleased_count': unreleased,
                'created_at': str(g.creation) if g.creation else None,
                'received_at': str(g.received_at) if g.received_at else None,
                'status': g.status or '',
                'farm': g.farm or '',
                'block': g.block or '',
            })

        dns_raw = frappe.db.sql('''
            SELECT fc.name AS dn, fc.harvest_delivery_note, fc.truck, fc.crate_count,
                   fc.status, fc.departed_at, fc.creation,
                   v.license_plate, hdn.team_id, hdn.block, hdn.farm_code
            FROM `tabField Collection` fc
            LEFT JOIN `tabVehicle` v ON v.name = fc.truck
            LEFT JOIN `tabHarvest Delivery Note` hdn ON hdn.name = fc.harvest_delivery_note
            WHERE DATE(fc.creation) = %s
            ORDER BY fc.creation DESC
        ''', (date_str,), as_dict=True)

        dns_out = []
        in_transit_count = 0
        received_unreleased = 0
        for d in dns_raw:
            if d.status == 'In Transit':
                in_transit_count = in_transit_count + 1
            unreleased = 0
            if d.harvest_delivery_note:
                urel = frappe.db.sql(
                    'SELECT COUNT(*) FROM `tabCrate Allocation` WHERE batch_id_ref = %s AND status = %s',
                    (d.harvest_delivery_note, 'Received')
                )
                if urel and urel[0]:
                    unreleased = urel[0][0] or 0
            received_unreleased = received_unreleased + unreleased
            dns_out.append({
                'dn': d.dn,
                'harvest_delivery_note': d.harvest_delivery_note or '',
                'truck': d.truck or '',
                'license_plate': d.license_plate or d.truck or '',
                'crate_count': d.crate_count or 0,
                'status': d.status or '',
                'departed_at': str(d.departed_at) if d.departed_at else None,
                'created_at': str(d.creation) if d.creation else None,
                'team': d.team_id or '',
                'block': d.block or '',
                'grn': hdn_to_grn.get(d.harvest_delivery_note or '', ''),
                'unreleased_count': unreleased,
            })

        total_crates = 0
        for d in dns_out:
            total_crates = total_crates + (d['crate_count'] or 0)
        total_kg = 0.0
        for g in grns_out:
            total_kg = total_kg + (g['total_kg'] or 0)

        frappe.response['message'] = {
            'date': date_str,
            'kpis': {
                'dn_count': len(dns_out),
                'grn_count': len(grns_out),
                'in_transit_count': in_transit_count,
                'received_unreleased_count': received_unreleased,
                'total_crates': total_crates,
                'total_kg': total_kg,
            },
            'grns': grns_out,
            'dns': dns_out,
        }
    except Exception as e:
        frappe.log_error('avocado.list_todays_records', str(e))
        frappe.response['message'] = {'error': str(e)}
