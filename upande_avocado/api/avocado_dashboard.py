"""Data for /avocado-post-harvest: one call per tab, built from the app's existing endpoints."""

import importlib

import frappe
from frappe import _

from upande_avocado.stock.settings import get_settings

# tab -> parts: (key, module in upande_avocado.api, extra args)
VIEWS = {
	"today": [("ops", "dashboard_today_ops", {}), ("floor", "dashboard", {}), ("season", "post_harvest_dashboard", {"tab": "overview"})],
	"harvest": [("harvest", "post_harvest_dashboard", {"tab": "harvesting"})],
	"intake": [("dns", "post_harvest_dashboard", {"tab": "delivery_notes"}), ("grns", "post_harvest_dashboard", {"tab": "receiving"}),
		("batches", "dashboard_batches", {})],
	"packing": [("floor", "dashboard", {}), ("sizes", "get_size_demand", {}), ("pallets", "post_harvest_dashboard", {"tab": "pallets"})],
	"cold_rooms": [("floor", "dashboard", {}), ("pallets", "post_harvest_dashboard", {"tab": "pallets"})],
	"dispatch": [("dispatch", "post_harvest_dashboard", {"tab": "dispatch"}), ("proforma", "post_harvest_dashboard", {"tab": "proforma"}),
		("alloc", "post_harvest_dashboard", {"tab": "pallet_allocation"})],
	"quality": [("quality", "post_harvest_dashboard", {"tab": "quality"}), ("checks", "dashboard_quality", {})],
	"throughput": [("throughput", "dashboard_throughput", {})],
	"stock": [("stock", "avocado_stock_by_stage", {}), ("health", "avocado_stock_health", {})],
}

FUNCS = {"avocado_stock_by_stage": "stock_by_stage"}


def can_view(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	return bool(roles & (get_settings().posting_roles | {"System Manager"})) or frappe.has_permission(
		"Pallet Record", "read", user=user)


def _run(module, args):
	saved_form, saved_resp = frappe.local.form_dict, frappe.local.response
	frappe.local.form_dict = frappe._dict(args)
	frappe.local.response = frappe._dict()
	try:
		fn = getattr(importlib.import_module(f"upande_avocado.api.{module}"), FUNCS.get(module, module))
		out = fn()
		return out if out is not None else frappe.local.response.get("message")
	except Exception as e:
		frappe.log_error(title=f"avocado dashboard: {module}")
		return {"error": str(e)}
	finally:
		frappe.local.form_dict, frappe.local.response = saved_form, saved_resp


@frappe.whitelist()
def avocado_dashboard(view="today", from_date=None, to_date=None, farm=None, period=None):
	if not can_view():
		frappe.throw(_("You need avocado access to open this dashboard"), frappe.PermissionError)
	if view not in VIEWS:
		frappe.throw(_("Unknown view {0}").format(view))
	base = {k: v for k, v in {"from_date": from_date, "to_date": to_date, "farm": farm}.items() if v}
	if period:
		base["period"] = period
	elif from_date or to_date:
		base["period"] = "custom"
	parts = {key: _run(module, {**base, **extra}) for key, module, extra in VIEWS[view]}
	return {"view": view, "parts": parts}
