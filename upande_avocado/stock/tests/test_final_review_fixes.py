"""Fixes from the final whole-branch review of the settings + dashboard work."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock import settings_seed
from upande_avocado.stock.settings import get_settings
from upande_avocado.stock.settings import DEFAULT_SIZES
from upande_avocado.stock.settings_seed import ensure_settings
from upande_avocado.stock.tests.test_settings import OLD_STICKER, OLD_STOCK, S, _clear


def _user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "T", "send_welcome_email": 0,
			"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
	return email


class TestFinalReviewFixes(IntegrationTestCase):
	def test_role_tables_are_system_manager_only(self):
		meta = frappe.get_meta(S)
		for f in ("posting_roles", "dashboard_roles"):
			self.assertGreaterEqual(meta.get_field(f).permlevel, 1, f)
		level1 = {p.role for p in meta.permissions if p.permlevel == 1 and p.write}
		self.assertEqual(level1, {"System Manager"})

	def test_sizes_seed_from_data_after_load(self):
		_clear()
		real = settings_seed._distinct
		# install on an empty site: no pallets yet
		with patch.object(settings_seed, "_distinct", lambda sql: [] if "Pallet Record" in sql else real(sql)):
			ensure_settings(sources={})
		self.assertEqual([z["size"] for z in get_settings().sizes], DEFAULT_SIZES)
		# the data load: pallets now exist and the dump's values win over the install defaults
		ensure_settings(sources={"Avocado Stock Settings": OLD_STOCK, "Sticker Calculation Settings": OLD_STICKER},
			from_dump=True)
		s = get_settings()
		sizes = [z["size"] for z in s.sizes]
		self.assertIn("12", sizes)
		self.assertIn("14", sizes)
		self.assertEqual(s.avg_crate_weight_kg, 17.5)
		self.assertEqual(s.auto_close_idle_hours, 36)

	def test_stale_link_is_skipped_not_fatal(self):
		_clear()
		ensure_settings(sources={"Avocado Stock Settings": {**OLD_STOCK, "cost_center": "No Such Centre - XX"}})
		self.assertFalse(frappe.db.get_single_value(S, "cost_center"))
		self.assertEqual(frappe.db.get_single_value(S, "company"), "Kaitet Ltd.")

	def test_migrate_hook_never_raises(self):
		with patch.object(settings_seed, "ensure_settings", side_effect=frappe.LinkValidationError("boom")):
			settings_seed.after_migrate()  # logs, does not stop the site's migrate

	def test_generic_erpnext_roles_cannot_open_dashboard(self):
		from upande_avocado.api.avocado_dashboard import can_view

		self.assertFalse(can_view(_user("avocado-stockuser-test@example.com", ["Stock User", "Accounts User"])))
		self.assertTrue(can_view(_user("avocado-apm-test@example.com", ["Assistant Packhouse Manager"])))

	def test_batches_follow_the_date_range(self):
		from upande_avocado.api.avocado_dashboard import _run

		day = frappe.db.sql("SELECT DATE(creation) FROM `tabHarvest Delivery Note` GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1")[0][0]
		n = frappe.db.count("Harvest Delivery Note", {"creation": ("between", [f"{day} 00:00:00", f"{day} 23:59:59.999999"])})
		out = _run("dashboard_batches", {"from_date": str(day), "to_date": str(day)})
		self.assertEqual(len(out["batches"]), n)

	def test_failing_part_logs_once_and_hides_sql(self):
		from upande_avocado.api import avocado_dashboard as dash

		frappe.cache.delete_value("avocado_dash_err:dashboard_quality")
		before = frappe.db.count("Error Log")
		with patch("upande_avocado.api.dashboard_quality.dashboard_quality", side_effect=Exception("SELECT secret FROM x")):
			a = dash._run("dashboard_quality", {})
			b = dash._run("dashboard_quality", {})
		self.assertEqual(frappe.db.count("Error Log"), before + 1)
		self.assertNotIn("SELECT", a["error"])
		self.assertEqual(a, b)
