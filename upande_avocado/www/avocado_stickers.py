import frappe

from upande_avocado.api.avocado_dashboard import can_view

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/avocado-stickers"
		raise frappe.Redirect
	if not can_view():
		frappe.throw("You need avocado access to open the sticker tools.", frappe.PermissionError)
	context.no_cache = 1
	context.csrf_token = frappe.sessions.get_csrf_token()
