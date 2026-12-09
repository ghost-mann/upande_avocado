"""Ported from Server Script 'avocado.add_pallet_to_dispatch' (v15 kaitet-group, modified 2026-05-15)."""

import frappe


@frappe.whitelist()
def add_pallet_to_dispatch():
    try:
        data = frappe.request.get_json() or {}
        form_name = str(data.get('dispatch_form') or '').strip()
        pallet_id = str(data.get('pallet_id') or '').strip()
        if not form_name or not pallet_id:
            frappe.response.http_status_code = 400
            frappe.response['message'] = {'error': 'dispatch_form and pallet_id are required'}
        else:
            rows = frappe.db.sql(
                "SELECT name, size, carton_type, box_count, net_weight_kg, packing_code, grn_number, status "
                "FROM `tabPallet Record` WHERE name = %s OR pallet_id = %s LIMIT 1",
                (pallet_id, pallet_id), as_dict=True
            )
            pallet = rows[0] if rows else None
            if not pallet:
                frappe.response.http_status_code = 404
                frappe.response['message'] = {'error': 'Pallet ' + pallet_id + ' not found'}
            elif pallet.status != 'In Storage':
                frappe.response.http_status_code = 400
                frappe.response['message'] = {'error': 'Pallet ' + pallet_id + ' is ' + str(pallet.status or '?') + ', not In Storage'}
            elif not frappe.db.exists('Avocado Dispatch Form', form_name):
                frappe.response.http_status_code = 404
                frappe.response['message'] = {'error': 'Dispatch form ' + form_name + ' not found'}
            else:
                alloc_rows = frappe.db.sql(
                    "SELECT pa.name AS allocation, pa.consignee, pa.notes, pa.status "
                    "FROM `tabPallet Allocation Item` pai "
                    "JOIN `tabPallet Allocation` pa ON pa.name = pai.parent "
                    "WHERE pai.pallet = %s AND IFNULL(pa.status,'') != 'Cancelled' "
                    "ORDER BY pa.allocated_at DESC LIMIT 1",
                    (pallet.name,), as_dict=True
                )
                if not alloc_rows:
                    frappe.response.http_status_code = 400
                    frappe.response['message'] = {'error': 'Pallet ' + pallet_id + ' has not been allocated to a consignee. Create a Pallet Allocation first.'}
                else:
                    alloc = alloc_rows[0]
                    alloc_container = ''
                    notes = str(alloc.notes or '')
                    for line in notes.split('\n'):
                        stripped = line.strip()
                        if stripped[:10].lower() == 'container:':
                            alloc_container = stripped[10:].strip()
                            break
                    form_container = str(frappe.db.get_value('Avocado Dispatch Form', form_name, 'container_no') or '').strip()
                    if alloc_container and form_container and alloc_container != form_container:
                        frappe.response.http_status_code = 400
                        frappe.response['message'] = {'error': 'Pallet ' + pallet_id + ' is allocated to container ' + alloc_container + ' (on ' + alloc.allocation + '), but this dispatch form is loading container ' + form_container + '.'}
                    else:
                        dup = frappe.db.sql(
                            "SELECT name FROM `tabAvocado Dispatch Pallet` WHERE parent = %s AND pallet = %s LIMIT 1",
                            (form_name, pallet.name)
                        )
                        if dup:
                            frappe.response.http_status_code = 409
                            frappe.response['message'] = {'error': 'Pallet ' + pallet_id + ' is already on this dispatch form'}
                        else:
                            form_doc = frappe.get_doc('Avocado Dispatch Form', form_name)
                            row = form_doc.append('pallets', {})
                            row.pallet = pallet.name
                            row.carton_kg_type = pallet.carton_type or ''
                            row.count_size = pallet.size or ''
                            row.cartons = int(pallet.box_count or 0)
                            row.net_weight_kg = float(pallet.net_weight_kg or 0)
                            row.packing_code = pallet.packing_code or pallet.grn_number or ''
                            form_doc.save(ignore_permissions=True)
                            frappe.db.set_value('Pallet Record', pallet.name, 'status', 'Dispatched')
                            frappe.db.commit()
                            frappe.response['message'] = {
                                'ok': True,
                                'pallet': pallet.name,
                                'size': pallet.size,
                                'carton_type': pallet.carton_type,
                                'cartons': int(pallet.box_count or 0),
                                'net_weight_kg': float(pallet.net_weight_kg or 0),
                                'packing_code': pallet.packing_code or pallet.grn_number or '',
                                'form': form_name,
                                'allocation': alloc.allocation,
                                'consignee': alloc.consignee,
                                'allocated_container': alloc_container
                            }
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('add_pallet_to_dispatch', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
