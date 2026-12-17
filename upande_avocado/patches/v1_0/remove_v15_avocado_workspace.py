"""The app ships its own workspace and sidebar; drop the v15 workspace and its HTML block."""

import frappe


def execute():
	for dt, name in (("Workspace", "Avocado Harvest & Post Harvest"), ("Custom HTML Block", "Avocado Harvest & Packhouse")):
		if frappe.db.exists(dt, name):
			frappe.delete_doc(dt, name, ignore_permissions=True, force=True)
