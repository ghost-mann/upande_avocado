import frappe

from upande_avocado.api.avocado_dashboard import VIEWS, can_view
from upande_avocado.stock.settings import get_settings

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/avocado-post-harvest"
		raise frappe.Redirect
	if not can_view():
		frappe.throw("You need avocado access to open the avocado dashboard.", frappe.PermissionError)
	s = get_settings()
	context.no_cache = 1
	context.tabs = list(VIEWS)
	context.settings = {
		"refresh_seconds": s.refresh_seconds, "cold_room_warn_pct": s.cold_room_warn_pct,
		"daily_crate_target": s.daily_crate_target, "daily_kg_target": s.daily_kg_target,
		"farm": s.farm or "", "go_live_date": str(s.go_live_date or ""),
		"cartons": [c.code for c in s.carton_types], "sizes": [z["label"] for z in s.sizes],
	}
	context.farms = frappe.get_all("Farm", pluck="name", order_by="name") if frappe.db.table_exists("Farm") else []
	context.csrf_token = frappe.sessions.get_csrf_token()
	if getattr(frappe.local, "response_headers", None) is not None:
		frappe.local.response_headers["Cache-Control"] = "no-store, must-revalidate"
