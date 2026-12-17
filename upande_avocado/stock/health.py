"""Floor records from the stock go-live date on that have no matching ERP stock document."""

import frappe

from upande_avocado.stock.settings import get_settings


def stock_health():
	go_live = get_settings().go_live_date
	out = {"go_live_date": str(go_live or ""), "grns_without_intake": [], "pallets_without_entry": [],
		"forms_without_dn": []}
	if not go_live:
		return out
	out["grns_without_intake"] = frappe.db.sql(
		"""SELECT g.name, g.received_at AS since FROM `tabGoods Receipt Note` g
		WHERE g.status = 'Active' AND g.received_at >= %(d)s
		AND EXISTS (SELECT 1 FROM `tabWeight Record` w WHERE w.record_type = 'Incoming'
			AND (w.grn_number = g.name OR w.harvest_delivery_note IN
				(SELECT h.name FROM `tabHarvest Delivery Note` h WHERE h.grn_number = g.name)))
		AND NOT EXISTS (SELECT 1 FROM `tabStock Entry` se WHERE se.docstatus = 1
			AND se.avocado_grn = g.name AND se.avocado_purpose = 'Intake')
		ORDER BY g.received_at""",
		{"d": go_live}, as_dict=True,
	)
	out["pallets_without_entry"] = frappe.db.sql(
		"""SELECT name, packed_at AS since FROM `tabPallet Record`
		WHERE packed_at >= %(d)s AND IFNULL(stock_entry, '') = ''
		AND status IN ('Closed', 'In Storage', 'Dispatched') ORDER BY packed_at""",
		{"d": go_live}, as_dict=True,
	)
	out["forms_without_dn"] = frappe.db.sql(
		"""SELECT name, issue_date AS since FROM `tabAvocado Dispatch Form`
		WHERE docstatus = 1 AND issue_date >= %(d)s AND IFNULL(delivery_note, '') = ''
		ORDER BY issue_date""",
		{"d": go_live}, as_dict=True,
	)
	for rows in (out["grns_without_intake"], out["pallets_without_entry"], out["forms_without_dn"]):
		for r in rows:
			r["since"] = str(r["since"] or "")
	return out
