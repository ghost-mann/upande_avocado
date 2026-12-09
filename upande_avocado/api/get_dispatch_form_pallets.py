"""Ported from Server Script 'avocado.get_dispatch_form_pallets' (v15 kaitet-group, modified 2026-05-14)."""

import frappe


@frappe.whitelist()
def get_dispatch_form_pallets():
    try:
        data = frappe.request.get_json() or {}
        form_name = str(data.get('dispatch_form') or '').strip()
        if not form_name:
            frappe.response.http_status_code = 400
            frappe.response['message'] = {'error': 'dispatch_form is required'}
        else:
            rows = frappe.db.sql(
                "SELECT pallet, net_weight_kg, packing_code "
                "FROM `tabAvocado Dispatch Pallet` WHERE parent=%s ORDER BY idx",
                form_name, as_dict=True
            )
            total_cartons = 0
            total_kg = 0.0
            out = []
            for r in rows:
                c = int(r.cartons or 0)
                w = float(r.net_weight_kg or 0)
                total_cartons = total_cartons + c
                total_kg = total_kg + w
                out.append({
                    'pallet': r.pallet,
                    'size': r.size,
                    # 'carton_type': r.carton_type,
                    # 'cartons': c,
                    'net_weight_kg': round(w, 2),
                    'packing_code': r.packing_code
                })
            frappe.response['message'] = {
                'form': form_name,
                'pallets': out,
                'totals': {
                    'pallet_count': len(out),
                    'cartons': total_cartons,
                    'net_weight_kg': round(total_kg, 2)
                }
            }
    except Exception as e:
        frappe.log_error('get_dispatch_form_pallets', str(e))
        frappe.response.http_status_code = 500
        frappe.response['message'] = {'error': str(e)}
