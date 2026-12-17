# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class AvocadoPostHarvestSettings(Document):
	def validate(self):
		codes = [r.carton_code.strip() for r in self.carton_types if r.carton_code]
		if len(codes) != len(set(codes)):
			frappe.throw(_("Each carton type may appear only once"))
		defaults = [r for r in self.carton_types if r.is_default]
		if len(defaults) > 1:
			frappe.throw(_("Tick only one default carton type"))
		if self.carton_types and not defaults:
			self.carton_types[0].is_default = 1
		sizes = [r.size.strip() for r in self.count_sizes if r.size]
		if len(sizes) != len(set(sizes)):
			frappe.throw(_("Each count size may appear only once"))
		for r in self.count_sizes:
			if r.size and not r.label:
				r.label = f"{r.size.strip()}s"

	def on_update(self):
		frappe.clear_document_cache(self.doctype, self.name)
		if not frappe.flags.in_install and not frappe.flags.in_migrate:
			from upande_avocado.desk import ensure_desktop_icon

			ensure_desktop_icon()  # who sees the tile follows the dashboard roles
