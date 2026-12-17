"""Read Avocado Stock Settings as one plain dict."""

import frappe


def get_settings():
	s = frappe.get_single("Avocado Stock Settings")
	return frappe._dict(
		company=s.company,
		go_live_date=s.go_live_date,
		field_item=s.field_item,
		carton_items={"4kg": s.carton_item_4kg, "10kg": s.carton_item_10kg},
		reject_item=s.reject_item,
		default_carton_type=s.default_carton_type or "4kg",
		intake_warehouse=s.intake_warehouse,
		packed_warehouse=s.packed_warehouse,
		reject_warehouse=s.reject_warehouse,
		auto_close_idle_hours=int(s.auto_close_idle_hours or 48),
		shrinkage_account=s.shrinkage_account,
		cost_center=s.cost_center,
		cogs_account=s.cogs_account,
	)
