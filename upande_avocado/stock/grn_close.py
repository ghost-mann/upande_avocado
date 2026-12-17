"""Closing a GRN: rejects become stock, leftover field kg is shrinkage, top-ups are the gain."""

import frappe
from frappe.utils import add_to_date, flt, get_datetime, getdate, now_datetime

from upande_avocado.stock.entries import entries, make_entry
from upande_avocado.stock.intake import (
	ensure_field_batch, field_balance, grn_hdns, has_intake, intake_kg, sync_intake,
)
from upande_avocado.stock.elevate import as_system
from upande_avocado.stock.settings import get_settings


def reject_kg(grn):
	from upande_avocado.stock.intake import _weights

	return _weights(grn, "Reject")


def is_stocked_grn(grn):
	"""GRNs received before the stock go-live date are history: they never post stock."""
	go_live = get_settings().go_live_date
	if not go_live:
		return True
	received = frappe.db.get_value("Goods Receipt Note", grn, ["received_at", "creation"])
	when = received[0] or received[1]
	return getdate(when) >= getdate(go_live)


def _qty(names):
	return flt(sum(frappe.get_doc("Stock Entry", n).items[0].qty for n in names), 3)


def _result(grn):
	rejects = entries(grn=grn, purpose="Rejects")
	shrink = entries(grn=grn, purpose="Shrinkage")
	tops = entries(grn=grn, purpose="Over-pack top-up")
	return {
		"grn": grn,
		"rejects_entry": rejects[-1] if rejects else None,
		"variance_entry": shrink[-1] if shrink else None,
		"variance_kg": flt(_qty(tops) - _qty(shrink), 3),
	}


@as_system
def close_grn(grn):
	# Lock the GRN, then re-check: a supervisor close, a floor retry and the hourly job may overlap.
	if frappe.db.get_value("Goods Receipt Note", grn, "status", for_update=True) == "Closed":
		return _result(grn)
	if is_stocked_grn(grn):
		_post_close(grn)
	frappe.db.set_value("Goods Receipt Note", grn, {"status": "Closed", "closed_at": now_datetime()})
	return _result(grn)


def _post_close(grn):
	s = get_settings()
	sync_intake(grn)
	ensure_field_batch(grn)
	rej = reject_kg(grn)
	if rej > 0:
		short = flt(rej - field_balance(grn), 3)
		if short > 0:
			make_entry(
				"Material Receipt",
				[{"item_code": s.field_item, "qty": short, "t_warehouse": s.intake_warehouse, "batch_no": grn}],
				avocado_purpose="Over-pack top-up", grn=grn,
			)
		make_entry(
			"Repack",
			[
				{"item_code": s.field_item, "qty": rej, "s_warehouse": s.intake_warehouse, "batch_no": grn},
				{"item_code": s.reject_item, "qty": rej, "t_warehouse": s.reject_warehouse, "is_finished_item": 1},
			],
			avocado_purpose="Rejects", grn=grn,
		)
	left = field_balance(grn)
	if left > 0:
		make_entry(
			"Material Issue",
			[{"item_code": s.field_item, "qty": left, "s_warehouse": s.intake_warehouse, "batch_no": grn,
				"expense_account": s.shrinkage_account}],
			avocado_purpose="Shrinkage", grn=grn,
		)


def last_activity(grn):
	hdns = grn_hdns(grn) or [""]
	row = frappe.db.sql(
		"""SELECT GREATEST(
			COALESCE((SELECT received_at FROM `tabGoods Receipt Note` WHERE name = %(g)s), '2000-01-01'),
			COALESCE((SELECT MAX(recorded_at) FROM `tabWeight Record`
				WHERE grn_number = %(g)s OR harvest_delivery_note IN %(h)s), '2000-01-01'),
			COALESCE((SELECT MAX(packed_at) FROM `tabPallet Record`
				WHERE grn_number = %(g)s OR harvest_delivery_note IN %(h)s), '2000-01-01'))""",
		{"g": grn, "h": tuple(hdns)},
	)
	return get_datetime(row[0][0])


def auto_close_idle():
	"""Hourly job: close stocked GRNs idle for `auto_close_idle_hours`. Needs go_live_date set."""
	s = get_settings()
	if not s.go_live_date:
		return []
	cutoff = add_to_date(now_datetime(), hours=-s.auto_close_idle_hours)
	closed = []
	for grn in frappe.get_all("Goods Receipt Note",
			filters={"status": "Active", "received_at": [">=", s.go_live_date]}, pluck="name"):
		if last_activity(grn) > cutoff:
			continue
		if not has_intake(grn) and intake_kg(grn) <= 0:
			continue  # never weighed: leave it open so the stock-health panel keeps showing it
		try:
			close_grn(grn)
			closed.append(grn)
			if not frappe.in_test:
				frappe.db.commit()
		except Exception:
			if not frappe.in_test:
				frappe.db.rollback()
			frappe.log_error(f"Avocado auto-close {grn}", frappe.get_traceback())
	return closed
