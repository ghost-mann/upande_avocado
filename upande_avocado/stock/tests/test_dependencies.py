import glob
import json
import re

import frappe
from frappe.tests import IntegrationTestCase

ROOT = frappe.get_app_path("upande_avocado")


def _app_of(doctype):
	module = frappe.db.get_value("DocType", doctype, "module")
	return frappe.db.get_value("Module Def", module, "app_name") if module else None


class TestDeclaredDependencies(IntegrationTestCase):
	def test_required_apps_cover_every_link(self):
		"""Every doctype the app links to comes from frappe, this app or an app in required_apps."""
		declared = set(frappe.get_hooks("required_apps", app_name="upande_avocado")) | {"frappe", "upande_avocado"}
		self.assertTrue({"erpnext", "upande_core"} <= declared)
		std = {"Vehicle": "erpnext"}  # ERPNext ships Vehicle; another app on a site may take its module over
		missing = {}
		for path in glob.glob(f"{ROOT}/upande_avocado/doctype/*/*.json"):
			for f in json.load(open(path)).get("fields", []):
				if f.get("fieldtype") in ("Link", "Table", "Table MultiSelect") and f.get("options"):
					app = std.get(f["options"]) or _app_of(f["options"])
					if app not in declared:
						missing[f["options"]] = app
		self.assertEqual(missing, {})

	def test_pyproject_pins_v16(self):
		text = open(f"{ROOT}/../pyproject.toml").read()
		section = text.split("[tool.bench.frappe-dependencies]", 1)[1].split("\n[", 1)[0]
		self.assertRegex(section, r'frappe = ">=16\.0\.0,<17\.0\.0"')
		self.assertRegex(section, r'erpnext = ">=16\.0\.0,<17\.0\.0"')
