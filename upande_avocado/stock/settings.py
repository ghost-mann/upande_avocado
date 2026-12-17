"""Read Avocado Post Harvest Settings as one plain dict: the only place avocado code reads settings."""

import frappe
from frappe.utils import cint, flt

SETTINGS = "Avocado Post Harvest Settings"

EXPORT_FIELDS = (
	"company_display_name", "incorporated_in", "pin_no", "vat_no", "exporter_code", "customs_no", "po_box",
	"city", "country", "phone", "email", "affa_hcd_license", "certification_status", "ggn", "authorized_by",
	"customer_vat_field", "customer_eori_field", "default_customs_tariff", "default_place_of_receipt",
	"default_port_of_loading", "default_port_of_entry",
)


DEFAULT_SIZES = ["16", "18", "20", "22", "24", "26", "28", "30", "32"]
GENERIC_ROLES = {"Accounts User", "Accounts Manager", "Stock User", "Stock Manager", "System Manager"}


def get_settings():
	s = frappe.get_single(SETTINGS)
	cartons = [frappe._dict(code=r.carton_code, kg=flt(r.kg_per_carton), item=r.item, default=cint(r.is_default))
		for r in s.carton_types if r.carton_code and r.item]
	default = next((c.code for c in cartons if c.default), cartons[0].code if cartons else None)
	return frappe._dict(
		company=s.company,
		farm=s.farm,
		business_unit=s.business_unit,
		go_live_date=s.go_live_date,
		field_item=s.field_item,
		reject_item=s.reject_item,
		carton_types=cartons,
		carton_items={c.code: c.item for c in cartons},
		default_carton_type=default,
		intake_warehouse=s.intake_warehouse,
		packed_warehouse=s.packed_warehouse,
		reject_warehouse=s.reject_warehouse,
		auto_close_idle_hours=cint(s.auto_close_idle_hours) or 48,
		shrinkage_account=s.shrinkage_account,
		cost_center=s.cost_center,
		cogs_account=s.cogs_account,
		sizes=[{"size": r.size.strip(), "label": r.label or f"{r.size.strip()}s"} for r in s.count_sizes
			if r.size and cint(r.active)] or [{"size": z, "label": f"{z}s"} for z in DEFAULT_SIZES],
		cold_rooms=[frappe._dict(warehouse=r.warehouse, label=r.label or r.warehouse,
			capacity=cint(r.pallet_capacity)) for r in s.cold_rooms if r.warehouse],
		planting_years=[frappe._dict(prefix=(r.block_prefix or "").strip().upper(), from_block_no=cint(r.from_block_no),
			year=r.planting_year) for r in s.planting_years if r.block_prefix],
		posting_roles={r.role for r in s.posting_roles if r.role},
		dashboard_roles={r.role for r in s.get("dashboard_roles") or [] if r.role},
		prefixes={k: ((s.get(f"{k}_prefix") or d[0]).strip().upper(), cint(s.get(f"{k}_pad")) or d[1])
			for k, d in {"crate": ("CR", 5), "pallet": ("PAL", 5), "bay": ("BAY", 4)}.items()},
		avg_crate_weight_kg=flt(s.avg_crate_weight_kg) or 18.0,
		reject_pct=flt(s.reject_pct),
		box_sizes=list(s.box_sizes),
		export=frappe._dict({f: s.get(f) for f in EXPORT_FIELDS}),
		refresh_seconds=cint(s.refresh_seconds) or 60,
		cold_room_warn_pct=flt(s.cold_room_warn_pct) or 85,
		daily_crate_target=cint(s.daily_crate_target),
		daily_kg_target=flt(s.daily_kg_target),
	)
