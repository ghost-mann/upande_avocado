import json
import os
import re
import xml.etree.ElementTree as ET

import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado import desk

APP = frappe.get_app_path("upande_avocado")


class TestAvocadoDesk(IntegrationTestCase):
	def test_logo_is_xml(self):
		path = os.path.join(APP, "public", "images", "upande-avocado-logo.svg")
		ET.parse(path)
		text = open(path).read()
		self.assertIn("<style>", text)
		self.assertIn("prefers-reduced-motion", text)
		self.assertNotIn("<script", text)
		for comment in re.findall(r"<!--(.*?)-->", text, re.S):
			self.assertNotIn("--", comment)

	def test_icon_created_once(self):
		desk.ensure_desktop_icon()
		desk.ensure_desktop_icon()
		icons = frappe.get_all("Desktop Icon", filters={"label": "Avocado"}, fields=["link", "app", "logo_url"])
		self.assertEqual(len(icons), 1)
		self.assertEqual(icons[0].link, "/app/avocado-post-harvest")
		self.assertEqual(icons[0].logo_url, desk.LOGO)
		side = frappe.get_all("Desktop Icon", filters={"label": "Avocado Post Harvest", "icon_type": "Link"},
			fields=["hidden", "logo_url", "parent_icon"])
		self.assertEqual([(i.hidden, i.logo_url, i.parent_icon) for i in side], [(0, desk.LOGO, "Avocado")])

	def test_icon_in_saved_layout(self):
		user = "avocado-desk-test@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "D", "send_welcome_email": 0,
				"roles": [{"role": "Packhouse Receiver"}]}).insert(ignore_permissions=True)
		frappe.db.delete("Desktop Layout", {"name": user})
		frappe.get_doc("User", user).add_roles("Packhouse Receiver")
		frappe.db.set_default(desk.GIVEN_KEY, None)
		frappe.get_doc({"doctype": "Desktop Layout", "user": user, "name": user,
			"layout": json.dumps([{"label": "Something else"}])}).db_insert()
		desk.ensure_desktop_icon()
		layout = json.loads(frappe.db.get_value("Desktop Layout", user, "layout"))
		self.assertEqual([e["label"] for e in layout].count("Avocado"), 1)
		desk.ensure_desktop_icon()
		layout = json.loads(frappe.db.get_value("Desktop Layout", user, "layout"))
		self.assertEqual([e["label"] for e in layout].count("Avocado"), 1)

	def test_sidebar_links_resolve(self):
		sb = json.load(open(os.path.join(APP, "workspace_sidebar", "avocado_post_harvest.json")))
		for it in sb["items"]:
			if it.get("type") != "Link":
				continue
			kind = it["link_type"]
			if kind in ("DocType", "Workspace", "Report"):
				self.assertTrue(frappe.db.exists(kind, it["link_to"]), f"{kind} {it['link_to']}")
		self.assertTrue(frappe.db.exists("Workspace Sidebar", "Avocado Post Harvest"))
		self.assertTrue(frappe.db.exists("Workspace", "Avocado Post Harvest"))
		self.assertFalse(frappe.db.exists("Workspace", "Avocado Harvest & Post Harvest"))
