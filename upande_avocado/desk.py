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
WORKSPACE = "Avocado Post Harvest"
# saved layouts that have been given the tile once: a user who then removes it keeps it removed
GIVEN_KEY = "upande_avocado_tile_given"


def desk_roles():
	"""Who sees the tile and workspace: the dashboard roles in the settings, plus System Manager."""
	from upande_avocado.stock.settings import GENERIC_ROLES, get_settings
	from upande_avocado.stock.settings_seed import POSTING_ROLES

	roles = get_settings().dashboard_roles or (set(POSTING_ROLES) - GENERIC_ROLES)
	return {r for r in roles | {"System Manager"} if frappe.db.exists("Role", r)}


def ensure_desktop_icon():
	try:
		icon = _icon()
		if icon:
			roles = desk_roles()
			_set_roles("Desktop Icon", icon.name, roles)
			_set_roles("Workspace", WORKSPACE, roles)
			_add_to_saved_layouts(icon, roles)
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


def _set_roles(parenttype, parent, roles):
	"""Write the Has Role rows directly: saving the standard workspace would export it to JSON in
	developer mode. A later JSON re-sync resets them and the next migrate writes them again."""
	if not frappe.db.exists(parenttype, parent):
		return
	have = set(frappe.get_all("Has Role", filters={"parenttype": parenttype, "parent": parent, "parentfield": "roles"},
		pluck="role"))
	if have == roles:
		return
	frappe.db.delete("Has Role", {"parenttype": parenttype, "parent": parent, "parentfield": "roles"})
	for i, role in enumerate(sorted(roles), 1):
		frappe.get_doc({"doctype": "Has Role", "parenttype": parenttype, "parent": parent, "parentfield": "roles",
			"role": role, "idx": i}).db_insert()


def _icon():
	name = frappe.db.get_value("Desktop Icon", {"label": LABEL})
	if name:
		icon = frappe.get_doc("Desktop Icon", name)
		if icon.app != APP:
			# another app's "Avocado" icon: never take it over
			frappe.log_error(title=f"Avocado: desk icon '{LABEL}' belongs to {icon.app}; avocado tile not set up")
			return None
		if icon.logo_url != LOGO or icon.link != LINK:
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


def _given():
	try:
		return set(json.loads(frappe.db.get_default(GIVEN_KEY) or "[]") or [])
	except (TypeError, ValueError):
		return set()


def _add_to_saved_layouts(icon, roles):
	"""Put the tile into the saved layout of each user with an avocado role, once; take this app's
	tile out of the layouts of users without one. Where it is already there only the logo is refreshed."""
	if not frappe.db.exists("DocType", "Desktop Layout"):
		return
	entry = {k: icon.get(k) for k in ("label", "icon_type", "link_type", "link", "link_to", "logo_url", "app",
		"standard", "icon", "bg_color")}
	entry.update(name=icon.name, idx=0, restrict_removal=0, icon_image=None, parent_icon=None, hidden=0, child_icons=[])
	given = _given()
	for row in frappe.get_all("Desktop Layout", fields=["name", "user", "layout"]):
		try:
			layout = json.loads(row.layout or "[]")
		except ValueError:
			continue
		if not isinstance(layout, list):
			continue
		user = row.user or row.name
		allowed = user == "Administrator" or bool(roles & set(frappe.get_roles(user)))
		mine = _find(layout, icon.label)
		if not allowed:
			if not _remove_mine(layout, icon.label):
				continue
		elif mine is None:
			if row.name in given:
				continue  # the user took it off their desk
			layout.append(entry)
			given.add(row.name)
		else:
			given.add(row.name)
			if mine.get("app") != APP or mine.get("logo_url") == LOGO:
				continue
			mine["logo_url"] = LOGO
		frappe.db.set_value("Desktop Layout", row.name, "layout", json.dumps(layout), update_modified=False)
		frappe.cache.hdel("desktop_icons", row.name)
		frappe.cache.hdel("bootinfo", row.name)
	frappe.db.set_default(GIVEN_KEY, json.dumps(sorted(given)))


def _remove_mine(entries, label):
	"""Drop this app's tile from a layout (nested folders too); True if something was removed."""
	removed = False
	for e in list(entries or []):
		if not isinstance(e, dict):
			continue
		if e.get("label") == label and e.get("app") == APP:
			entries.remove(e)
			removed = True
		elif _remove_mine(e.get("child_icons"), label):
			removed = True
	return removed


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
