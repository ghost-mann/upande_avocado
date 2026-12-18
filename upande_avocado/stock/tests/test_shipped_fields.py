import json

import frappe
from frappe.tests import IntegrationTestCase

ROOT = frappe.get_app_path("upande_avocado")

# Fields v15 kept as Custom Fields that this app's code or v15 data use. A fresh site has no
# Custom Fields, so the app must ship them itself (staging: "Unknown column 'harvest_start_date'").
SHIPPED = {
	"Crop Estimate": ("harvest_start_date", "Date"),
	"Pallet Allocation Item": ("custom_consignee", "Link"),
	"Avocado Proforma Invoice": ("custom_currency", "Link"),
	"Avocado Proforma Invoice Item": ("custom_item", "Link"),
}


def _json(doctype):
	folder = frappe.scrub(doctype)
	return json.load(open(f"{ROOT}/upande_avocado/doctype/{folder}/{folder}.json"))


class TestShippedFields(IntegrationTestCase):
	def test_app_json_ships_the_v15_custom_fields(self):
		for doctype, (fieldname, fieldtype) in SHIPPED.items():
			d = _json(doctype)
			fields = {f["fieldname"]: f for f in d["fields"]}
			self.assertIn(fieldname, fields, doctype)
			self.assertEqual(fields[fieldname]["fieldtype"], fieldtype, doctype)
			self.assertIn(fieldname, d["field_order"], doctype)

	def test_no_custom_field_duplicates_a_shipped_field(self):
		for doctype, (fieldname, _) in SHIPPED.items():
			self.assertFalse(frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": fieldname}), doctype)
			self.assertTrue(frappe.db.has_column(doctype, fieldname), doctype)


class TestCleanSiteDashboard(IntegrationTestCase):
	"""Run on a site with only erpnext, upande_core and this app (like staging): kaitet.local still
	holds tables and columns of older app versions that hide a broken query."""

	def test_every_dashboard_part_loads(self):
		from upande_avocado.api import avocado_dashboard as ad

		frappe.set_user("Administrator")
		failed = {}
		for view in ad.VIEWS:
			frappe.cache.delete_keys("avocado_dash_err")
			for key, part in ad.avocado_dashboard(view=view)["parts"].items():
				if isinstance(part, dict) and (part.get("error") or part.get("success") is False):
					failed[f"{view}.{key}"] = part.get("error")
		self.assertEqual(failed, {})
