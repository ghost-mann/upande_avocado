import json

import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock import v15_import

ROW = {
	"name": "ADF-V15-TEST-0001",
	"owner": "v15owner@example.com",
	"creation": "2026-05-20 08:00:00",
	"modified": "2026-05-21 09:00:00",
	"modified_by": "v15owner@example.com",
	"docstatus": 1,
	"no_such_column": "dropped",
}
CHILD = {"name": "v15childrow0001", "parent": ROW["name"], "parenttype": "Avocado Dispatch Form", "parentfield": "pallets", "idx": 1}


class TestV15Import(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("Avocado Post Harvest Settings", "allow_v15_import", 1)
		frappe.db.delete("Avocado Dispatch Pallet", {"parent": ROW["name"]})
		frappe.db.delete("Avocado Dispatch Form", {"name": ROW["name"]})

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _load(self, rows=None, children=None):
		return v15_import.load_rows("Avocado Dispatch Form", json.dumps(rows or [ROW]), json.dumps(children or {"pallets": [CHILD]}))

	def test_keeps_v15_names_dates_owner_and_runs_no_hooks(self):
		dn_before = frappe.db.count("Delivery Note")
		out = self._load()
		self.assertEqual(out["inserted"], 1)
		self.assertEqual(out["children"], {"pallets": 1})
		self.assertIn("no_such_column", out["dropped"])
		row = frappe.db.get_value("Avocado Dispatch Form", ROW["name"], ["owner", "creation", "docstatus"], as_dict=True)
		self.assertEqual((row.owner, str(row.creation), row.docstatus), (ROW["owner"], ROW["creation"], 1))
		self.assertEqual(frappe.db.count("Avocado Dispatch Pallet", {"parent": ROW["name"]}), 1)
		self.assertEqual(frappe.db.count("Delivery Note"), dn_before)  # submit hook did not run

	def test_a_resent_chunk_is_skipped(self):
		self._load()
		out = self._load()
		self.assertEqual((out["inserted"], out["skipped"], out["children"]), (0, 1, {"pallets": 0}))
		self.assertEqual(frappe.db.count("Avocado Dispatch Pallet", {"parent": ROW["name"]}), 1)

	def test_off_unless_the_settings_box_is_ticked(self):
		frappe.db.set_single_value("Avocado Post Harvest Settings", "allow_v15_import", 0)
		self.assertRaises(frappe.ValidationError, self._load)

	def test_system_manager_only(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, self._load)

	def test_only_avocado_doctypes(self):
		self.assertRaises(frappe.ValidationError, v15_import.load_rows, "Item", json.dumps([{"name": "x"}]), "{}")
		self.assertRaises(
			frappe.ValidationError, v15_import.load_rows, "Avocado Dispatch Form", json.dumps([ROW]),
			json.dumps({"no_such_table": [CHILD]}),
		)

	def test_finish_advances_naming_series(self):
		# the site's own series (v15 used ADF-.YYYY.-.#### through a Property Setter)
		series = frappe.get_meta("Avocado Dispatch Form").get_field("naming_series").options.split("\n")[0]
		prefix = series.split(".#")[0].replace(".YYYY.", "2026").replace(".", "")
		self._load(rows=[dict(ROW, name=prefix + "9998")], children={})
		out = v15_import.finish_import()
		self.assertGreaterEqual(frappe.db.sql("select current from tabSeries where name=%s", prefix)[0][0], 9998)
		self.assertIn("Avocado Dispatch Form", out["series"])

	def test_seed_settings_feeds_the_v15_singles(self):
		from unittest.mock import patch

		sources = {"Avocado Stock Settings": {"company": "X"}, "Avocado Export Settings": {}}
		with patch("upande_avocado.stock.settings_seed.ensure_settings") as ensure:
			v15_import.seed_settings(json.dumps(sources))
		ensure.assert_called_once_with(sources=sources, from_dump=True)
		frappe.db.set_single_value("Avocado Post Harvest Settings", "allow_v15_import", 0)
		self.assertRaises(frappe.ValidationError, v15_import.seed_settings, json.dumps(sources))
