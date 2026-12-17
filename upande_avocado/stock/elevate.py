"""Run stock postings with system rights.

Packhouse staff (Loading Clerk, Packhouse Receiver, Accounts User on dispatch) do not hold
stock roles, and ERPNext builds Serial and Batch Bundles with its own permission checks even
when the Stock Entry skips them. The floor endpoint already decided the action is allowed, so
the posting itself runs as Administrator; the real user is written into each entry's remarks.
"""

from functools import wraps

import frappe


def real_user():
	return frappe.flags.get("avocado_real_user") or frappe.session.user


def as_system(fn):
	@wraps(fn)
	def wrapper(*args, **kwargs):
		user = frappe.session.user
		if user == "Administrator":
			return fn(*args, **kwargs)
		frappe.flags.avocado_real_user = user
		frappe.set_user("Administrator")
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user(user)
			frappe.flags.avocado_real_user = None

	return wrapper
