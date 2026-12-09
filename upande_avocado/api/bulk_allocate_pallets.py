"""Ported from Server Script 'avocado.bulk_allocate_pallets' (v15 kaitet-group, modified 2026-06-03)."""

import frappe


@frappe.whitelist()
def bulk_allocate_pallets():
    try:
        data = {}
        try:
            data = frappe.request.get_json(silent=True) or {}
        except Exception:
            data = {}
        if not data:
            data = dict(frappe.form_dict or {})
        consignee = str(data.get('consignee') or '').strip()
        pallets_csv = str(data.get('pallets_csv') or data.get('pallets') or '').strip()
        pallet_names = []
        if pallets_csv:
            cleaned = pallets_csv.replace('[', '').replace(']', '').replace('"', '').replace("'", '')
            for piece in cleaned.split(','):
                v = piece.strip()
                if v:
                    pallet_names.append(v)
        use_selected_raw = data.get('use_selected')
        use_selected = str(use_selected_raw or '').lower() in ('1', 'true', 'yes')
        if not consignee:
            frappe.response.http_status_code = 400
            frappe.response['message'] = {'error': 'consignee is required'}
        elif not frappe.db.exists('Customer', consignee):
            frappe.response.http_status_code = 404
            frappe.response['message'] = {'error': 'Consignee ' + consignee + ' not found'}
        else:
            doc = frappe.get_doc('Pallet Allocation', 'Pallet Allocation')
            now = frappe.utils.now_datetime()
            target_set = set()
            for p in pallet_names:
                v = str(p or '').strip()
                if v:
                    target_set.add(v)
            applied = 0
            for row in (doc.pallets or []):
                hit = False
                if use_selected and row.selected:
                    hit = True
                if str(row.pallet or '') in target_set:
                    hit = True
                if hit:
                    row.custom_consignee = consignee
                    # row.allocated_at = now                     # add custom field custom_allocated_at to enable
                    # row.allocated_by = frappe.session.user     # add custom field custom_allocated_by to enable
                    row.selected = 0
                    applied = applied + 1
            if applied == 0:
                frappe.response.http_status_code = 400
                frappe.response['message'] = {'error': 'No matching pallets in stock list. Refresh the page and try again.'}
            else:
                doc.staging_consignee = None
                doc.save(ignore_permissions=True)
                frappe.db.commit()
                frappe.response['message'] = {'ok': True, 'allocated': applied, 'consignee': consignee}
    except Exception as e:
        frappe.db.rollback()
        frappe.log_error('bulk_allocate_pallets', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
