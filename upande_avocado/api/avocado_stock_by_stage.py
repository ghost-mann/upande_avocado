"""Avocado stock by stage, straight from the stock ledger bins (zero-valued: quantities only)."""

import frappe
from frappe.utils import getdate

from upande_avocado.stock.settings import get_settings


def stock_by_stage():
	s = get_settings()
	items = {s.field_item: ("Field fruit", "kg"), s.reject_item: ("Rejects", "kg")}
	for c in s.carton_types:
		items[c.item] = (f"Cartons {c.code}", "cartons")
	items.pop(None, None)
	rooms = {r.warehouse: r.label for r in s.cold_rooms}
	rows = []
	if items:
		bins = frappe.get_all("Bin", filters={"item_code": ["in", list(items)], "actual_qty": ["!=", 0]},
			fields=["item_code", "warehouse", "actual_qty"], order_by="warehouse asc")
		for b in bins:
			what, unit = items[b.item_code]
			stage = what if not what.startswith("Cartons") else ("Cold room" if b.warehouse in rooms else "Packed, not stored")
			rows.append({"stage": stage, "item": b.item_code, "what": what, "warehouse": b.warehouse,
				"label": rooms.get(b.warehouse, b.warehouse), "qty": b.actual_qty, "unit": unit})
	open_grns = []
	if s.go_live_date:
		from upande_avocado.stock.intake import field_balance

		for g in frappe.get_all("Goods Receipt Note", filters={"status": "Active"},
				fields=["name", "received_at", "creation"], order_by="creation desc", limit=60):
			if getdate(g.received_at or g.creation) < getdate(s.go_live_date):
				continue
			open_grns.append({"grn": g.name, "field_kg": field_balance(g.name), "since": str(g.received_at or g.creation)})
	return {"rows": rows, "open_grns": open_grns, "go_live_date": str(s.go_live_date or "")}
