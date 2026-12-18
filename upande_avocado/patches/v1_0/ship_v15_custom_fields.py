"""The app now ships four fields v15 kept as Custom Fields. Drop those Custom Field records before
the doctypes sync, so each field is defined once. The columns and their data stay."""

import frappe

SHIPPED = [
	("Crop Estimate", "harvest_start_date"),
	("Pallet Allocation Item", "custom_consignee"),
	("Avocado Proforma Invoice", "custom_currency"),
	("Avocado Proforma Invoice Item", "custom_item"),
]


def execute():
	for dt, fieldname in SHIPPED:
		# a direct delete: Custom Field.on_trash would drop the column with the data in it
		frappe.db.delete("Custom Field", {"dt": dt, "fieldname": fieldname})
		frappe.clear_cache(doctype=dt)
