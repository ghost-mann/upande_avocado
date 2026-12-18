"""One-time copy of the v15 avocado records into a v16 site that has no bench shell (Frappe Cloud).

Rows go straight into the tables, like backups/avocado-v15-2026-12-09/load.py does locally: v15
names, owners, dates and docstatus are kept, and no controller, hook or stock posting runs.
System Manager only, and only while Avocado Post Harvest Settings > Allow the one-time v15 data
import is ticked. A chunk sent twice is skipped, so a failed push can simply be re-run.
"""

import json
import re

import frappe
from frappe import _

MODULE = "Upande Avocado"
SETTINGS = "Avocado Post Harvest Settings"


def _allowed():
	frappe.only_for("System Manager")
	if not frappe.db.get_single_value(SETTINGS, "allow_v15_import"):
		frappe.throw(_("Tick 'Allow the one-time v15 data import' in {0} first").format(SETTINGS))


def _check(doctype):
	_allowed()
	meta = frappe.get_meta(doctype)
	if meta.module != MODULE or meta.istable or meta.issingle:
		frappe.throw(_("{0} is not an avocado record").format(doctype))
	return meta


def _parse(value, default):
	if not value:
		return default
	return json.loads(value) if isinstance(value, str) else value


def _insert(doctype, rows, dropped):
	if not rows:
		return 0
	cols = set(frappe.db.get_table_columns(doctype))
	keys = sorted({k for r in rows for k in r})
	dropped.update(k for k in keys if k not in cols and k != "doctype")
	fields = [k for k in keys if k in cols]
	frappe.db.bulk_insert(doctype, fields, [[r.get(c) for c in fields] for r in rows], chunk_size=2000)
	return len(rows)


@frappe.whitelist(methods=["POST"])
def load_rows(doctype, rows, children=None):
	"""Insert v15 rows of one avocado doctype, with their child rows ({parentfield: [rows]})."""
	meta = _check(doctype)
	rows, children = _parse(rows, []), _parse(children, {})
	tables = {f.fieldname: f.options for f in meta.get_table_fields()}
	unknown = set(children) - set(tables)
	if unknown:
		frappe.throw(_("{0} has no child tables {1}").format(doctype, ", ".join(sorted(unknown))))

	names = [r["name"] for r in rows]
	existing = set(frappe.get_all(doctype, filters={"name": ["in", names]}, pluck="name")) if names else set()
	new = [r for r in rows if r["name"] not in existing]
	new_names = {r["name"] for r in new}
	dropped = set()
	out = {"inserted": _insert(doctype, new, dropped), "skipped": len(rows) - len(new), "children": {}}
	for fieldname, child_rows in children.items():
		mine = [r for r in child_rows if r.get("parent") in new_names]
		out["children"][fieldname] = _insert(tables[fieldname], mine, dropped)
	out["dropped"] = sorted(dropped)
	return out


@frappe.whitelist(methods=["POST"])
def seed_settings(sources):
	"""Fill empty settings values from the v15 settings records ({doctype: values})."""
	_allowed()
	from upande_avocado.stock import settings_seed

	settings_seed.ensure_settings(sources=_parse(sources, {}), from_dump=True)


def _patterns(meta):
	autoname = meta.autoname or ""
	if autoname.startswith("naming_series:"):
		field = meta.get_field("naming_series")
		return [p for p in (field.options or "").split("\n") if p.strip()] if field else []
	if ".#" in autoname and not autoname.startswith(("field:", "format:", "hash", "Prompt")):
		return [autoname]
	return []


@frappe.whitelist(methods=["POST"])
def finish_import():
	"""Move every avocado naming-series counter past the highest loaded name, so new
	records don't collide with v15 ones."""
	frappe.only_for("System Manager")
	from frappe.model.naming import NamingSeries

	done = {}
	for doctype in frappe.get_all("DocType", filters={"module": MODULE, "istable": 0, "issingle": 0}, pluck="name"):
		patterns = _patterns(frappe.get_meta(doctype))
		if not patterns:
			continue
		names = frappe.get_all(doctype, pluck="name")
		for pattern in patterns:
			m = re.match(r"^(.*?)\.?(#+)$", pattern)
			if not m:
				continue
			template, hashes = m.group(1), m.group(2)
			rx = re.escape(template.replace(".", ""))
			for token, digits in (("YYYY", r"\d{4}"), ("YY", r"\d{2}"), ("MM", r"\d{2}"), ("DD", r"\d{2}")):
				rx = rx.replace(token, digits)
			best = {}
			for name in names:
				mm = re.match(f"^({rx})(\\d+)$", name)
				if mm:
					best[mm.group(1)] = max(best.get(mm.group(1), 0), int(mm.group(2)))
			for prefix, n in best.items():
				current = frappe.db.sql("select current from tabSeries where name=%s", prefix)
				if n > int((current[0][0] if current else 0) or 0):
					NamingSeries(prefix + "." + hashes).update_counter(n)
					done.setdefault(doctype, {})[prefix] = n
	frappe.clear_cache()
	return {"series": done}
