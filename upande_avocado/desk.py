# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""The Avocado tile on the v16 desk (same approach as upande_coffee_production/desk.py).

Frappe's own icon generation can abort part-way because of another app's icon, so the tile is
made here. Frappe also draws each user's desk from their saved Desktop Layout and adds nothing
to it for apps installed later, so the tile is put into every saved layout too.
"""

import json

import frappe

APP = "upande_avocado"
LABEL = "Avocado"
LINK = "/app/avocado-post-harvest"
LOGO = "/assets/upande_avocado/images/upande-avocado-logo.svg"
# the workspace sidebar's own "Link" desk icon, nested under the Avocado tile
SUB_AREAS = ["Avocado Post Harvest"]


def ensure_desktop_icon():
	try:
		icon = _icon()
		_add_to_saved_layouts(icon)
		_sub_area_icons(icon)
	except Exception:
		frappe.log_error(title="Avocado: could not set up the desk tile")
	# Frappe caches each user's desk tiles; clear them all so everyone sees the tile
	frappe.cache.delete_key("desktop_icons")
	frappe.cache.delete_key("bootinfo")


def _sub_area_icons(app_icon):
	"""The sidebar header draws the logo of the visible desk icon named after the sidebar. Frappe makes
	that "Link" icon for each workspace (its generation can abort, so it is made here if missing) and
	nests it under the app's tile, so it shows in the header but not as a tile of its own."""
	for area in SUB_AREAS:
		if not frappe.db.exists("Desktop Icon", {"label": area, "icon_type": "Link"}):
			frappe.get_doc({"doctype": "Desktop Icon", "label": area, "icon_type": "Link", "link_type": "Workspace Sidebar",
				"link_to": area, "app": APP, "logo_url": LOGO, "hidden": 0, "standard": 0, "icon": "leaf",
				"parent_icon": app_icon.name}).insert(ignore_permissions=True, ignore_if_duplicate=True)
	for name in frappe.get_all("Desktop Icon", filters={"icon_type": "Link", "link_to": ("in", SUB_AREAS)}, pluck="name"):
		frappe.db.set_value("Desktop Icon", name, {"hidden": 0, "logo_url": LOGO, "parent_icon": app_icon.name},
			update_modified=False)


def _icon():
	name = frappe.db.get_value("Desktop Icon", {"label": LABEL})
	if name:
		icon = frappe.get_doc("Desktop Icon", name)
		if icon.app == APP and (icon.logo_url != LOGO or icon.link != LINK):
			icon.db_set({"logo_url": LOGO, "link": LINK}, update_modified=False)
		return icon
	icon = frappe.get_doc({
		"doctype": "Desktop Icon", "label": LABEL, "icon_type": "App", "link_type": "External", "link": LINK,
		"app": APP, "logo_url": LOGO, "bg_color": "gray",
		# not standard: a standard icon saved in developer mode is exported back into the app as JSON
		"standard": 0, "hidden": 0,
	})
	icon.insert(ignore_permissions=True)
	return icon


def _add_to_saved_layouts(icon):
	"""Append the tile to every saved layout that lacks it; where it is already there only this
	app's logo is refreshed (the user may have moved or hidden it)."""
	if not frappe.db.exists("DocType", "Desktop Layout"):
		return
	entry = {k: icon.get(k) for k in ("label", "icon_type", "link_type", "link", "link_to", "logo_url", "app",
		"standard", "icon", "bg_color")}
	entry.update(name=icon.name, idx=0, restrict_removal=0, icon_image=None, parent_icon=None, hidden=0, child_icons=[])
	for row in frappe.get_all("Desktop Layout", fields=["name", "layout"]):
		try:
			layout = json.loads(row.layout or "[]")
		except ValueError:
			continue
		if not isinstance(layout, list):
			continue
		mine = _find(layout, icon.label)
		if mine is None:
			layout.append(entry)
		elif mine.get("app") == APP and mine.get("logo_url") != LOGO:
			mine["logo_url"] = LOGO
		else:
			continue
		frappe.db.set_value("Desktop Layout", row.name, "layout", json.dumps(layout), update_modified=False)
		frappe.cache.hdel("desktop_icons", row.name)
		frappe.cache.hdel("bootinfo", row.name)


def _find(entries, label):
	for e in entries or []:
		if not isinstance(e, dict):
			continue
		if e.get("label") == label:
			return e
		found = _find(e.get("child_icons"), label)
		if found is not None:
			return found
	return None
