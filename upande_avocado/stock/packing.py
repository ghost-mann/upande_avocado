"""Packed pallets: one Repack per pallet (field kg -> cartons, batch = pallet ID)."""

import frappe
from frappe import _
from frappe.utils import flt

from upande_avocado.stock.entries import cancel_entries, ensure_batch, make_entry
from upande_avocado.stock.intake import ensure_field_batch, field_balance, has_intake, sync_intake
from upande_avocado.stock.elevate import as_system
from upande_avocado.stock.settings import get_settings


def assert_grn_open(grn):
	"""Lock the GRN row for this transaction (two packing lines, retries, the hourly close) and
	check it is still open after the lock is held."""
	if not grn or not frappe.db.exists("Goods Receipt Note", grn):
		frappe.throw(_("Pallet has no valid GRN ({0})").format(grn or "blank"), frappe.ValidationError)
	if frappe.db.get_value("Goods Receipt Note", grn, "status", for_update=True) == "Closed":
		frappe.throw(_("{0} is closed").format(grn), frappe.ValidationError)


def assert_not_dispatched(pallet_name):
	dn = frappe.db.sql(
		"""SELECT dni.parent FROM `tabDelivery Note Item` dni WHERE dni.batch_no = %s AND dni.docstatus = 1
		LIMIT 1""",
		pallet_name,
	)
	if dn:
		frappe.throw(_("Pallet {0} is dispatched (Delivery Note {1})").format(pallet_name, dn[0][0]),
			frappe.ValidationError)


def normalise_carton_type(value):
	return str(value or "").strip().lower().replace(" ", "")


def carton_item(pallet):
	s = get_settings()
	ctype = normalise_carton_type(pallet.carton_type)
	if ctype not in s.carton_items:
		ctype = s.default_carton_type
	if not ctype or ctype not in s.carton_items:
		frappe.throw(_("Add carton types in Avocado Post Harvest Settings first"), frappe.ValidationError)
	return ctype, s.carton_items[ctype]


def pallet_grn(pallet):
	if pallet.grn_number:
		return pallet.grn_number
	if pallet.harvest_delivery_note:
		return frappe.db.get_value("Harvest Delivery Note", pallet.harvest_delivery_note, "grn_number")


def current_location(batch_no, item_code):
	"""(warehouse, qty) where the pallet's cartons are now, or (None, 0)."""
	from erpnext.stock.doctype.batch.batch import get_batch_qty

	for row in get_batch_qty(batch_no=batch_no, item_code=item_code) or []:
		if flt(row.get("qty")) > 0:
			return row.get("warehouse"), flt(row.get("qty"))
	return None, 0


def _pack_matches(se_name, item, boxes, kg, grn):
	if not se_name or frappe.db.get_value("Stock Entry", se_name, "docstatus") != 1:
		return False
	rows = frappe.get_all("Stock Entry Detail", filters={"parent": se_name},
		fields=["item_code", "qty", "is_finished_item", "batch_no"])
	fin = [r for r in rows if r.is_finished_item]
	src = [r for r in rows if not r.is_finished_item]
	return (
		len(fin) == 1 and len(src) == 1
		and fin[0].item_code == item and flt(fin[0].qty) == flt(boxes)
		and flt(src[0].qty, 3) == flt(kg, 3)
		and src[0].batch_no == grn
	)


@as_system
def post_pallet(pallet_name):
	"""Post (or re-post after a change) the pallet's Repack. Returns the Pack entry name."""
	s = get_settings()
	frappe.db.get_value("Pallet Record", pallet_name, "name", for_update=True)
	p = frappe.get_doc("Pallet Record", pallet_name)
	assert_not_dispatched(p.name)
	grn = pallet_grn(p)
	assert_grn_open(grn)
	sync_intake(grn)
	if not has_intake(grn):
		frappe.throw(_("Weigh intake for {0} first").format(grn), frappe.ValidationError)
	if flt(p.box_count) <= 0 or flt(p.net_weight_kg) <= 0:
		frappe.throw(_("Pallet {0} needs cartons and net kg").format(p.name), frappe.ValidationError)

	ctype, item = carton_item(p)
	target = p.cold_room or s.packed_warehouse

	if _pack_matches(p.stock_entry, item, p.box_count, p.net_weight_kg, grn):
		move_pallet(p.name, target)
		return p.stock_entry
	# Changed (or first time): undo everything this pallet posted, newest first, then post fresh.
	cancel_entries(pallet=p.name)

	ensure_field_batch(grn)
	ensure_batch(
		p.name, item,
		avocado_pallet=p.name, avocado_grn=grn, avocado_size=p.size,
		avocado_carton_type=ctype, avocado_dm_pct=p.dry_matter_pct,
	)
	kg = flt(p.net_weight_kg, 3)
	shortfall = flt(kg - field_balance(grn), 3)
	if shortfall > 0:
		make_entry(
			"Material Receipt",
			[{"item_code": s.field_item, "qty": shortfall, "t_warehouse": s.intake_warehouse, "batch_no": grn}],
			avocado_purpose="Over-pack top-up", grn=grn, pallet=p.name,
		)
	se = make_entry(
		"Repack",
		[
			{"item_code": s.field_item, "qty": kg, "s_warehouse": s.intake_warehouse, "batch_no": grn},
			{"item_code": item, "qty": p.box_count, "t_warehouse": target, "batch_no": p.name,
				"is_finished_item": 1},
		],
		avocado_purpose="Pack", grn=grn, pallet=p.name,
	)
	frappe.db.set_value("Pallet Record", p.name, {"stock_entry": se, "carton_type": ctype,
		"grn_number": grn}, update_modified=False)
	return se


@as_system
def move_pallet(pallet_name, cold_room):
	"""Transfer the pallet's cartons into `cold_room`. None when nothing to move."""
	if not cold_room or not frappe.db.get_value("Pallet Record", pallet_name, "stock_entry", for_update=True):
		return None
	assert_not_dispatched(pallet_name)
	p = frappe.get_doc("Pallet Record", pallet_name)
	_, item = carton_item(p)
	wh, qty = current_location(p.name, item)
	if not wh or wh == cold_room:
		return None
	return make_entry(
		"Material Transfer",
		[{"item_code": item, "qty": qty, "s_warehouse": wh, "t_warehouse": cold_room, "batch_no": p.name}],
		avocado_purpose="Cold room move", grn=pallet_grn(p), pallet=p.name,
	)
