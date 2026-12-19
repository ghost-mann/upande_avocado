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
		icons = frappe.get_all("Desktop Icon", filters={"label": "Avocado"},
			fields=["link", "app", "logo_url", "link_type", "link_to"])
		self.assertEqual(len(icons), 1)
		# an External link opens in a new browser tab; a sidebar link opens the workspace in place
		self.assertEqual((icons[0].link_type, icons[0].link_to), ("Workspace Sidebar", "Avocado"))
		self.assertEqual(icons[0].logo_url, desk.LOGO)

	def test_tile_opens_the_workspace_directly(self):
		"""An App tile with child icons opens a popup; the Avocado tile has none, and the sidebar is
		named like the tile so its header still shows the logo."""
		# the state left by the earlier version: the workspace's Link icon visible under the tile
		name = frappe.db.get_value("Desktop Icon", {"label": "Avocado Post Harvest", "icon_type": "Link"})
		if name:
			frappe.db.set_value("Desktop Icon", name, {"hidden": 0, "parent_icon": "Avocado"})
		else:
			old = frappe.get_doc({"doctype": "Desktop Icon", "label": "Avocado Post Harvest", "icon_type": "Link",
				"link_type": "Workspace Sidebar", "link_to": "Avocado Post Harvest", "app": desk.APP,
				"parent_icon": "Avocado", "hidden": 0, "standard": 0})
			old.flags.ignore_links = True
			old.insert(ignore_permissions=True)
		desk.ensure_desktop_icon()
		self.assertEqual(frappe.get_all("Desktop Icon", filters={"parent_icon": "Avocado", "hidden": 0}), [])
		# Frappe re-creates a Link icon per workspace when none exists, so it is kept but hidden
		self.assertFalse(frappe.db.exists("Desktop Icon", {"label": "Avocado Post Harvest", "hidden": 0}))
		self.assertTrue(frappe.db.exists("Workspace Sidebar", "Avocado"))
		self.assertFalse(frappe.db.exists("Workspace Sidebar", "Avocado Post Harvest"))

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
		# an old sub-icon saved under the tile is taken out of the layout
		layout[[e["label"] for e in layout].index("Avocado")].update(link_type="External", link_to=None)
		layout[[e["label"] for e in layout].index("Avocado")]["child_icons"] = [
			{"label": "Avocado Post Harvest", "app": desk.APP, "icon_type": "Link"}]
		frappe.db.set_value("Desktop Layout", user, "layout", json.dumps(layout))
		desk.ensure_desktop_icon()
		layout = json.loads(frappe.db.get_value("Desktop Layout", user, "layout"))
		tile = layout[[e["label"] for e in layout].index("Avocado")]
		self.assertEqual(tile.get("child_icons") or [], [])
		self.assertEqual((tile.get("link_type"), tile.get("link_to")), ("Workspace Sidebar", "Avocado"))
		desk.ensure_desktop_icon()
		layout = json.loads(frappe.db.get_value("Desktop Layout", user, "layout"))
		self.assertEqual([e["label"] for e in layout].count("Avocado"), 1)

	def test_sidebar_links_resolve(self):
		sb = json.load(open(os.path.join(APP, "workspace_sidebar", "avocado.json")))
		for it in sb["items"]:
			if it.get("type") != "Link":
				continue
			kind = it["link_type"]
			if kind in ("DocType", "Workspace", "Report"):
				self.assertTrue(frappe.db.exists(kind, it["link_to"]), f"{kind} {it['link_to']}")
		self.assertTrue(frappe.db.exists("Workspace Sidebar", "Avocado"))
		self.assertTrue(frappe.db.exists("Workspace", "Avocado Post Harvest"))
		self.assertFalse(frappe.db.exists("Workspace", "Avocado Harvest & Post Harvest"))
