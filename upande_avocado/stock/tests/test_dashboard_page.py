import os

import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.api.avocado_dashboard import VIEWS, avocado_dashboard
from upande_avocado.stock.tests.utils import make_grn_with_hdns, make_pallet

ROOM1 = "Avocado Cold Room 1 - KL"
TABS = ["today", "harvest", "intake", "packing", "cold_rooms", "dispatch", "quality", "throughput", "stock"]


class TestAvocadoDashboard(IntegrationTestCase):
	def test_page_requires_login(self):
		from upande_avocado.www import avocado_post_harvest as page

		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.Redirect):
			page.get_context(frappe._dict())

	def test_page_refuses_user_without_avocado_access(self):
		from upande_avocado.www import avocado_post_harvest as page

		user = "avocado-noaccess-test@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "N", "send_welcome_email": 0,
				"roles": [{"role": "Blogger"}]}).insert(ignore_permissions=True)
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			page.get_context(frappe._dict())
		with self.assertRaises(frappe.PermissionError):
			avocado_dashboard(view="today")

	def test_page_renders_for_manager(self):
		from upande_avocado.www import avocado_post_harvest as page

		ctx = frappe._dict()
		page.get_context(ctx)
		self.assertEqual(ctx.tabs, TABS)
		self.assertGreater(ctx.settings["refresh_seconds"], 0)
		html = open(os.path.join(frappe.get_app_path("upande_avocado"), "www", "avocado-post-harvest.html")).read()
		for t in TABS:
			self.assertIn(f'data-view="{t}"', html)

	def test_every_view_runs(self):
		self.assertEqual(list(VIEWS), TABS)
		form = frappe._dict(marker="keep")
		frappe.local.form_dict = form
		for v in TABS:
			out = avocado_dashboard(view=v, from_date="2026-06-01", to_date="2026-12-17")
			self.assertEqual(out["view"], v)
			for key, part in out["parts"].items():
				self.assertNotIn("error", part if isinstance(part, dict) else {}, f"{v}.{key}: {part}")
		self.assertIs(frappe.local.form_dict, form)

	def test_stock_by_stage_shape(self):
		from upande_avocado.api.avocado_stock_by_stage import stock_by_stage

		grn, hdns = make_grn_with_hdns([200])
		make_pallet(grn, hdns[0], 10, 40, cold_room=ROOM1)
		rows = {(r["stage"], r["warehouse"]): r for r in stock_by_stage()["rows"]}
		self.assertIn(("Cold room", ROOM1), rows)
		self.assertGreaterEqual(rows[("Cold room", ROOM1)]["qty"], 10)
		self.assertIn("Field fruit", {s for s, _ in rows})


class TestStickerPageAndRetiredPages(IntegrationTestCase):
	def test_v15_pages_removed(self):
		from upande_avocado.patches.v1_0.retire_v15_avocado_web_pages import ROUTES, execute

		execute()
		self.assertEqual(frappe.get_all("Web Page", filters={"route": ["in", ROUTES]}), [])

	def test_stickers_page_renders(self):
		from frappe.website.serve import get_response_content

		html = get_response_content("avocado-stickers")
		self.assertIn("Sticker tools", html)
		self.assertIn('const TABS=[["stickers","Stickers"]]', html)
		self.assertIn("csrf_token = ", html)

	def test_dashboard_page_renders(self):
		from frappe.website.serve import get_response_content

		html = get_response_content("avocado-post-harvest")
		self.assertIn("window.AVO = {", html)
		self.assertNotIn("{% raw %}", html)
