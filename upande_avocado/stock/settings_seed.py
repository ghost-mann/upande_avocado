"""Fill Avocado Post Harvest Settings on install, migrate and after the v15 data load.

Each value is filled only while it is empty, so a manager's change is never overwritten.
Sources, in order: the old settings singles (Avocado Stock Settings, Sticker Calculation Settings),
the first Avocado Export Settings record, then the avocado data already on the site.
"""

import re

import frappe
from frappe.utils import cint

from upande_avocado.stock.settings import DEFAULT_SIZES, EXPORT_FIELDS, GENERIC_ROLES, SETTINGS

OLD_STOCK, OLD_STICKER = "Avocado Stock Settings", "Sticker Calculation Settings"

POSTING_ROLES = ["Loading Clerk", "Packhouse Receiver", "Packhouse inspector", "Assistant Packhouse Manager",
	"Accounts User", "Accounts Manager", "Stock User", "Stock Manager", "System Manager"]

# the planting-year rules the v15 overview had written in its code
PLANTING_YEARS = [("BLOCK", 0, "2018"), ("BONDENI", 0, "2022"), ("WESA", 0, "2022"), ("KINYORO", 0, "2022"),
	("AIRSTRIP", 0, "2024"), ("DAIRY", 0, "2023"), ("DAIRY", 5, "2024"), ("MIMA", 0, "2023"), ("MIMA", 9, "2024"),
	("MLIMA", 0, "2023"), ("MUHAMMED", 0, "2023")]

CARTON_KG = {"4kg": 4, "10kg": 10}


def clean_sizes(values):
	"""Plain whole-number sizes only ("20"); pallet data also holds "12, 16" and "24+"."""
	out = {str(v).strip() for v in values if v is not None and re.fullmatch(r"\d+", str(v).strip())}
	return sorted(out, key=int)


def _old_single(doctype):
	rows = frappe.db.sql("SELECT field, value FROM `tabSingles` WHERE doctype=%s", doctype)
	d = {f: v for f, v in rows}
	if doctype == OLD_STICKER and frappe.db.table_exists("Sticker Box Allocation"):
		d["box_sizes"] = frappe.get_all("Sticker Box Allocation", filters={"parent": OLD_STICKER},
			fields=["label", "box_weight_kg", "allocation_pct", "notes"], order_by="idx")
	return d


def _old_export():
	if not frappe.db.table_exists("Avocado Export Settings"):
		return {}
	name = frappe.db.get_value("Avocado Export Settings", {}, "name", order_by="creation asc")
	return frappe.db.get_value("Avocado Export Settings", name, list(EXPORT_FIELDS), as_dict=True) or {} if name else {}


def _distinct(sql):
	try:
		return [r[0] for r in frappe.db.sql(sql) if r[0]]
	except Exception:
		return []


def after_migrate():
	"""Hook wrapper: a bad settings value must never stop the whole site's migrate."""
	try:
		ensure_settings()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Avocado: could not fill Avocado Post Harvest Settings")


def ensure_settings(sources=None, from_dump=False):
	"""sources: {doctype: doc dict} to read instead of the site (load.py passes the v15 dump).
	from_dump: the one-time v15 data load; its values replace the install defaults."""
	if not frappe.db.exists("DocType", SETTINGS):
		return
	sources = sources if sources is not None else {
		OLD_STOCK: _old_single(OLD_STOCK), OLD_STICKER: _old_single(OLD_STICKER), "Avocado Export Settings": _old_export()}
	stock, sticker = sources.get(OLD_STOCK) or {}, sources.get(OLD_STICKER) or {}
	export = sources.get("Avocado Export Settings") or {}
	# never saved yet: field defaults (48 h, 18 kg ...) are not a manager's choice, so old values win
	fresh = from_dump or not frappe.db.sql("SELECT 1 FROM `tabSingles` WHERE doctype=%s LIMIT 1", SETTINGS)
	s = frappe.get_single(SETTINGS)
	meta = frappe.get_meta(SETTINGS)
	before = frappe.as_json(s.as_dict(no_default_fields=True))

	def usable(field, v):
		if v in (None, ""):
			return False
		df = meta.get_field(field)
		# a link whose target is gone (merged account, renamed warehouse) is skipped, not saved
		return not (df and df.fieldtype == "Link" and not frappe.db.exists(df.options, v))

	def fill(field, *values, source=False):
		# 0 counts as empty only before the first save: after that a 0 is the manager's choice
		if s.get(field) in (None, "") or (fresh and s.get(field) == 0) or (
				fresh and source and values and usable(field, values[0])):
			for v in values:
				if usable(field, v):
					s.set(field, v)
					return

	for f in ("company", "go_live_date", "field_item", "reject_item", "intake_warehouse", "packed_warehouse",
			"reject_warehouse", "shrinkage_account", "cost_center", "cogs_account"):
		fill(f, stock.get(f), source=True)
	fill("auto_close_idle_hours", cint(stock.get("auto_close_idle_hours")) or None, 48, source=True)
	fill("avg_crate_weight_kg", sticker.get("avg_crate_weight_kg"), 18, source=True)
	fill("reject_pct", sticker.get("reject_pct"), 20, source=True)
	for f in EXPORT_FIELDS:
		fill(f, export.get(f), source=True)
	fill("business_unit", "Lokitela Orchards")
	fill("farm", "Lokitela" if frappe.db.exists("Farm", "Lokitela") else None)
	for k, p, n in (("crate", "CR", 5), ("pallet", "PAL", 5), ("bay", "BAY", 4)):
		fill(f"{k}_prefix", p)
		fill(f"{k}_pad", n)
	fill("refresh_seconds", 60)
	fill("cold_room_warn_pct", 85)

	if not s.carton_types:
		default = stock.get("default_carton_type") or "4kg"
		pairs = [(c, stock.get(f"carton_item_{c}")) for c in ("4kg", "10kg")]
		if not any(i for _, i in pairs):
			pairs = [(c, frappe.db.exists("Item", f"Hass Avocado {c} Carton")) for c in
				(_distinct("SELECT DISTINCT carton_type FROM `tabPallet Record`") or ["4kg", "10kg"])]
		for code, item in pairs:
			if item and frappe.db.exists("Item", item):
				s.append("carton_types", {"carton_code": code, "item": item, "is_default": int(code == default),
					"kg_per_carton": CARTON_KG.get(code) or cint(re.sub(r"\D", "", code)) or 1})
	# no pallets yet (install before the data load): leave sizes empty so they seed from the data later;
	# get_settings falls back to DEFAULT_SIZES meanwhile
	if not s.count_sizes:
		for z in clean_sizes(_distinct("SELECT DISTINCT size FROM `tabPallet Record`")):
			s.append("count_sizes", {"size": z, "label": f"{z}s", "active": 1})
	if not s.cold_rooms:
		rooms = _distinct("SELECT DISTINCT cold_room FROM `tabPallet Record`") + _distinct("SELECT DISTINCT cold_room FROM `tabBay`") \
			+ _distinct("SELECT name FROM `tabWarehouse` WHERE warehouse_type='Cold Room' AND name LIKE '%%Avocado%%' AND is_group=0")
		for w in sorted(set(rooms)):
			if frappe.db.exists("Warehouse", w):
				s.append("cold_rooms", {"warehouse": w, "label": w.replace("Avocado ", "").replace(" - KL", "")})
	if not s.planting_years:
		for p, n, y in PLANTING_YEARS:
			s.append("planting_years", {"block_prefix": p, "from_block_no": n, "planting_year": y})
	if not s.posting_roles:
		for r in POSTING_ROLES:
			if frappe.db.exists("Role", r):
				s.append("posting_roles", {"role": r})
	if not s.get("dashboard_roles"):
		for r in POSTING_ROLES:
			if r not in GENERIC_ROLES and frappe.db.exists("Role", r):
				s.append("dashboard_roles", {"role": r})
	if not s.box_sizes:
		for b in sticker.get("box_sizes") or []:
			s.append("box_sizes", {k: b.get(k) for k in ("label", "box_weight_kg", "allocation_pct", "notes")})

	if not fresh and frappe.as_json(s.as_dict(no_default_fields=True)) == before:
		return  # nothing filled: no save, no new version on every migrate
	s.flags.ignore_permissions = True
	s.flags.ignore_mandatory = True
	s.save()
