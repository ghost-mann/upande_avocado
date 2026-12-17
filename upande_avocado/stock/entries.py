"""Low-level helpers that build and submit avocado Stock Entries."""

import frappe
from frappe.utils import flt

from upande_avocado.stock.settings import get_settings


def make_entry(stock_entry_type, rows, *, avocado_purpose, grn=None, pallet=None, remarks=None):
	"""Insert and submit a Stock Entry tagged with the avocado step; returns its name.

	rows: dicts with item_code, qty, s_warehouse, t_warehouse, batch_no, is_finished_item,
	expense_account. Avocado stock is tracked by quantity only, so every row carries
	a zero rate with zero valuation allowed.
	"""
	s = get_settings()
	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = stock_entry_type
	se.company = s.company
	se.avocado_grn = grn
	se.avocado_pallet = pallet
	se.avocado_purpose = avocado_purpose
	from upande_avocado.stock.elevate import real_user

	se.remarks = (remarks or f"Avocado {avocado_purpose}" + (f" — {grn}" if grn else "") + (
		f" — pallet {pallet}" if pallet else ""
	)) + f" (by {real_user()})"
	for r in rows:
		se.append(
			"items",
			{
				"item_code": r["item_code"],
				"qty": flt(r["qty"], 3),
				"s_warehouse": r.get("s_warehouse"),
				"t_warehouse": r.get("t_warehouse"),
				"batch_no": r.get("batch_no"),
				"use_serial_batch_fields": 1 if r.get("batch_no") else 0,
				"is_finished_item": r.get("is_finished_item", 0),
				"expense_account": r.get("expense_account"),
				"cost_center": s.cost_center,
				"allow_zero_valuation_rate": 1,
				"basic_rate": 0,
				"set_basic_rate_manually": 1,
			},
		)
	_fill_dimensions(se)
	se.flags.ignore_permissions = True
	se.insert()
	se.submit()
	return se.name


def entries(**filters):
	"""Submitted avocado Stock Entries matching avocado_* filters, oldest first."""
	f = {"docstatus": 1}
	f.update({f"avocado_{k}": v for k, v in filters.items()})
	return frappe.get_all("Stock Entry", filters=f, pluck="name", order_by="creation asc")


def cancel_entries(**filters):
	"""Cancel submitted avocado Stock Entries matching avocado_* filters, newest first."""
	names = list(reversed(entries(**filters)))
	for name in names:
		doc = frappe.get_doc("Stock Entry", name)
		doc.flags.ignore_permissions = True
		doc.cancel()
	return names


def ensure_batch(batch_id, item_code, **fields):
	if frappe.db.exists("Batch", batch_id):
		if fields:
			frappe.db.set_value("Batch", batch_id, fields, update_modified=False)
		return batch_id
	doc = frappe.get_doc({"doctype": "Batch", "batch_id": batch_id, "item": item_code, **fields})
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def batch_qty(batch_no, warehouse, item_code):
	from erpnext.stock.doctype.batch.batch import get_batch_qty

	return flt(get_batch_qty(batch_no=batch_no, warehouse=warehouse, item_code=item_code) or 0, 3)


def _fill_dimensions(se):
	"""Copy accounting dimensions (Kaitet: Farm) from each row's warehouse when the site has them."""
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import get_accounting_dimensions

	wh_meta = frappe.get_meta("Warehouse")
	for dim in get_accounting_dimensions():
		if not wh_meta.has_field(f"custom_{dim}"):
			continue
		for row in se.items:
			wh = row.t_warehouse or row.s_warehouse
			if wh and not row.get(dim):
				row.set(dim, frappe.db.get_value("Warehouse", wh, f"custom_{dim}"))
