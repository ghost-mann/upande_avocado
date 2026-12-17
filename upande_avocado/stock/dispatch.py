"""Dispatch Form submit: adjust the container's Sales Order to what was loaded, then a Delivery Note."""

import json

import frappe
from frappe import _
from frappe.utils import flt

from upande_avocado.stock.packing import carton_item, current_location
from upande_avocado.stock.elevate import as_system
from upande_avocado.stock.settings import get_settings


def _loaded_pallets(doc):
	"""[(pallet doc, carton item, warehouse, cartons)] for the form's rows; refuses pallets not in stock."""
	out = []
	for row in doc.pallets:
		p = frappe.get_doc("Pallet Record", row.pallet)
		if not p.stock_entry:
			frappe.throw(
				_("Pallet {0} is historic, not in ERP stock — it can't go on a Delivery Note").format(p.name),
				frappe.ValidationError,
			)
		_ctype, item = carton_item(p)
		cartons = flt(row.cartons or p.box_count)
		wh, qty = current_location(p.name, item)
		if not wh or qty < cartons:
			frappe.throw(
				_("Pallet {0} has {1} cartons in stock, the form loads {2}").format(p.name, qty, cartons),
				frappe.ValidationError,
			)
		out.append((p, item, wh, cartons))
	return out


def _is_legacy_form(doc):
	"""No Sales Order and every pallet pre-dates ERP stock: the pre-go-live path, no DN."""
	return not doc.sales_order and all(
		not frappe.db.get_value("Pallet Record", r.pallet, "stock_entry") for r in doc.pallets
	)


def _adjust_sales_order(so_name, loaded):
	from erpnext.controllers.accounts_controller import update_child_qty_rate

	so = frappe.get_doc("Sales Order", so_name)
	if so.docstatus != 1 or so.status in ("Closed", "Completed"):
		frappe.throw(_("Sales Order {0} must be submitted and open").format(so_name), frappe.ValidationError)
	by_item = {}
	for _p, item, _wh, cartons in loaded:
		by_item[item] = by_item.get(item, 0) + cartons
	rows, seen = [], set()
	for it in so.items:
		qty = by_item.get(it.item_code, 0) if it.item_code not in seen else 0
		seen.add(it.item_code)
		qty = max(qty, flt(it.delivered_qty))
		rows.append({"docname": it.name, "item_code": it.item_code, "qty": qty, "rate": it.rate,
			"uom": it.uom, "conversion_factor": it.conversion_factor, "delivery_date": it.delivery_date})
	missing = [item for item in by_item if item not in seen]
	if missing:
		frappe.throw(
			_("Sales Order {0} has no price line for {1}. Add it (with its price per carton) before dispatch.")
			.format(so_name, ", ".join(missing)),
			frappe.ValidationError,
		)
	# A carton type that was quoted but not loaded drops out of the order (ERPNext refuses qty 0 rows).
	rows = [r for r in rows if r["qty"] > 0]
	update_child_qty_rate("Sales Order", json.dumps(rows, default=str), so_name)


@as_system
def on_submit(doc, method=None):
	if _is_legacy_form(doc):
		return
	if not doc.sales_order:
		frappe.throw(_("Link the Sales Order (proforma) before submitting the dispatch form"),
			frappe.ValidationError)
	if not get_settings().cogs_account:
		frappe.throw(_("Set the cost of sales account in Avocado Post Harvest Settings before dispatching"),
			frappe.ValidationError)
	loaded = _loaded_pallets(doc)
	_adjust_sales_order(doc.sales_order, loaded)

	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	dn = make_delivery_note(doc.sales_order)
	templates = {r.item_code: r.as_dict() for r in dn.items}
	dn.items = []
	for p, item, wh, cartons in loaded:
		row = dict(templates[item])
		for k in ("name", "idx", "parent", "serial_and_batch_bundle"):
			row.pop(k, None)
		row.update({"qty": cartons, "stock_qty": cartons, "warehouse": wh, "batch_no": p.name,
			"use_serial_batch_fields": 1, "allow_zero_valuation_rate": 1,
			"expense_account": get_settings().cogs_account, "cost_center": get_settings().cost_center})
		dn.append("items", row)
	dn.flags.ignore_permissions = True
	dn.flags.ignore_mandatory = True  # header fields come from the Sales Order as mapped
	dn.insert()
	dn.submit()
	doc.db_set("delivery_note", dn.name)
	for p, *_ in loaded:
		frappe.db.set_value("Pallet Record", p.name, "status", "Dispatched", update_modified=False)


@as_system
def on_cancel(doc, method=None):
	if doc.delivery_note and frappe.db.get_value("Delivery Note", doc.delivery_note, "docstatus") == 1:
		dn = frappe.get_doc("Delivery Note", doc.delivery_note)
		dn.flags.ignore_permissions = True
		dn.cancel()
	for row in doc.pallets:
		frappe.db.set_value("Pallet Record", row.pallet, "status", "In Storage", update_modified=False)
