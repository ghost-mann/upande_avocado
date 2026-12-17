"""Run stock postings with system rights, for packhouse staff only.

Packhouse staff (Loading Clerk, Packhouse Receiver; Accounts User on dispatch) hold no stock
roles, and ERPNext builds Serial and Batch Bundles with its own permission checks even when
the Stock Entry skips them. So the posting runs as Administrator — but only for users holding
one of the posting roles in the settings, and without frappe.set_user(): that call empties the live session
(sid, csrf token, expiry) and form_dict, which would log a cookie user out after the request.
The real user is written into each entry's remarks.
"""

import copy
from functools import wraps

import frappe
from frappe import _

def posting_roles():
	"""Roles from Avocado Post Harvest Settings > Access; System Manager always allowed."""
	from upande_avocado.stock.settings import get_settings
	from upande_avocado.stock.settings_seed import POSTING_ROLES

	return (get_settings().posting_roles or set(POSTING_ROLES)) | {"System Manager"}

_SWAPPED = ("session", "form_dict", "user_perms", "role_permissions", "cache", "new_doc_templates")


def real_user():
	return frappe.flags.get("avocado_real_user") or frappe.session.user


def as_system(fn):
	@wraps(fn)
	def wrapper(*args, **kwargs):
		user = frappe.session.user
		if user == "Administrator":
			return fn(*args, **kwargs)
		if not posting_roles().intersection(frappe.get_roles(user)):
			frappe.throw(_("You are not allowed to post avocado stock"), frappe.PermissionError)
		saved = {k: getattr(frappe.local, k, None) for k in _SWAPPED}
		elevated = frappe._dict(copy.deepcopy(dict(saved["session"] or {})))
		elevated.user = "Administrator"
		frappe.local.session = elevated
		frappe.local.user_perms = None
		frappe.local.role_permissions = {}
		frappe.local.cache = {}
		frappe.local.new_doc_templates = {}
		frappe.flags.avocado_real_user = user
		try:
			return fn(*args, **kwargs)
		finally:
			for k, v in saved.items():
				setattr(frappe.local, k, v)
			frappe.flags.avocado_real_user = None

	return wrapper
