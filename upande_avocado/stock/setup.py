"""Idempotent master data for avocado stock: items, warehouses, custom fields, settings."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from upande_avocado.stock.settings import SETTINGS

COMPANY = "Kaitet Ltd."
PARENT_WAREHOUSE = "Lokitela - KL"

ITEMS = [
	# (item_code, uom, has_batch_no, settings field)
	("Hass Avocado Field", "Kg", 1, "field_item"),
	("Hass Avocado 4kg Carton", "Carton", 1, None),
	("Hass Avocado 10kg Carton", "Carton", 1, None),
	("Hass Avocado Reject", "Kg", 0, "reject_item"),
]

# (warehouse to create if none of the preferred ones exist, settings field, preferred existing names)
# Live v16 already has packhouse warehouses (checked 2026-12-17); reuse them instead of duplicating.
WAREHOUSES = [
	("Avocado Intake", "intake_warehouse", ["Avocado Packhouse Receiving"]),
	("Avocado Packed", "packed_warehouse", ["Avocado Packhouse Grading"]),
	("Avocado Rejects", "reject_warehouse", ["Avocado Packhouse Non Export"]),
]

PURPOSES = "Intake\nOver-pack top-up\nPack\nRejects\nShrinkage\nCold room move"

# Export fields moved from Avocado Proforma Invoice onto Sales Order.
SO_FIELDS = [
	("avocado_consignee", "Consignee", "Link", "Avocado Consignee"),
	("avocado_consignee_address", "Consignee address", "Small Text", None),
	("avocado_consignee_vat", "Consignee VAT", "Data", None),
	("avocado_consignee_eori", "Consignee EORI", "Data", None),
	("avocado_notify_name", "Notify party", "Data", None),
	("avocado_notify_address", "Notify address", "Small Text", None),
	("avocado_col_1", None, "Column Break", None),
	("avocado_shipping_line", "Shipping line", "Data", None),
	("avocado_ship_name", "Vessel", "Data", None),
	("avocado_voyage_no", "Voyage no", "Data", None),
	("avocado_booking_no", "Booking no", "Data", None),
	("avocado_container_type", "Container type", "Select", "\n1*40FCLS\n1*20FCLS\n2*20FCLS"),
	("avocado_container_no", "Container no", "Data", None),
	("avocado_etd_msa", "ETD Mombasa", "Date", None),
	("avocado_eta_pod", "ETA port of discharge", "Date", None),
	("avocado_col_2", None, "Column Break", None),
	("avocado_place_of_receipt", "Place of receipt", "Data", None),
	("avocado_port_of_loading", "Port of loading", "Data", None),
	("avocado_port_of_entry", "Port of discharge", "Data", None),
	("avocado_eur1_no", "EUR1 no", "Data", None),
	("avocado_phytosanitary_no", "Phytosanitary no", "Data", None),
	("avocado_customs_tariff_no", "Customs tariff no", "Data", None),
	("avocado_freight_value", "Freight", "Currency", "currency"),
	("avocado_insurance_cost", "Insurance", "Currency", "currency"),
	("avocado_gross_kgs", "Gross kg", "Float", None),
]

PROFORMA_PRINT_FORMAT = "Avocado Proforma (Sales Order)"


def ensure_setup():
	if not frappe.db.exists("Company", COMPANY):
		return  # not a Kaitet site
	_ensure_uom("Carton")
	settings = frappe.get_single(SETTINGS)
	for code, uom, batched, key in ITEMS:
		_ensure_item(code, uom, batched)
		if key and not settings.get(key):
			settings.set(key, code)
	if not settings.carton_types:
		for code, kg in (("4kg", 4), ("10kg", 10)):
			settings.append("carton_types", {"carton_code": code, "kg_per_carton": kg, "is_default": int(code == "4kg"),
				"item": f"Hass Avocado {code} Carton"})
	abbr = frappe.db.get_value("Company", COMPANY, "abbr")
	for wname, key, preferred in WAREHOUSES:
		if settings.get(key):
			continue
		existing = [f"{p} - {abbr}" for p in preferred if frappe.db.exists("Warehouse", f"{p} - {abbr}")]
		settings.set(key, existing[0] if existing else _ensure_warehouse(wname, abbr))
	for code, _uom, _b, _key in ITEMS:
		_ensure_item_default(code, settings.packed_warehouse)
	for row in settings.carton_types:
		_ensure_item_default(row.item, settings.packed_warehouse)
	# A Single never saved picks up the user's default company (e.g. "Kaitet Group"); the
	# settings company must be the one that owns the avocado warehouses.
	if frappe.db.get_value("Warehouse", settings.intake_warehouse, "company") != settings.company:
		settings.company = frappe.db.get_value("Warehouse", settings.intake_warehouse, "company")
	if not settings.auto_close_idle_hours:
		settings.auto_close_idle_hours = 48
	if not settings.shrinkage_account:
		settings.shrinkage_account = frappe.db.get_value("Company", COMPANY, "stock_adjustment_account") or (
			f"Stock Adjustment - {abbr}" if frappe.db.exists("Account", f"Stock Adjustment - {abbr}") else None
		)
	if not settings.cogs_account:
		settings.cogs_account = frappe.db.get_value("Company", COMPANY, "default_expense_account") or None
	if not settings.cost_center:
		abbr_cc = f"Avocado Packhouse - {abbr}"
		settings.cost_center = abbr_cc if frappe.db.exists("Cost Center", abbr_cc) else frappe.db.get_value(
			"Company", COMPANY, "cost_center"
		)
	settings.flags.ignore_permissions = True
	settings.flags.ignore_mandatory = True
	settings.save()
	_ensure_custom_fields()
	_ensure_print_format()


def _ensure_print_format():
	import os

	html = open(os.path.join(os.path.dirname(__file__), "proforma_sales_order.html")).read()
	if frappe.db.exists("Print Format", PROFORMA_PRINT_FORMAT):
		frappe.db.set_value("Print Format", PROFORMA_PRINT_FORMAT, "html", html)
		return
	frappe.get_doc({"doctype": "Print Format", "name": PROFORMA_PRINT_FORMAT, "doc_type": "Sales Order",
		"module": "Upande Avocado", "standard": "No", "custom_format": 1, "print_format_type": "Jinja",
		"html": html, "disabled": 0}).insert(ignore_permissions=True)


def _ensure_uom(name):
	if not frappe.db.exists("UOM", name):
		frappe.get_doc({"doctype": "UOM", "uom_name": name, "must_be_whole_number": 1}).insert(
			ignore_permissions=True
		)


def _ensure_item(code, uom, batched):
	if frappe.db.exists("Item", code):
		return
	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": code,
			"item_group": "Produce" if frappe.db.exists("Item Group", "Produce") else "All Item Groups",
			"stock_uom": uom,
			"is_stock_item": 1,
			"include_item_in_manufacturing": 0,
			"has_batch_no": batched,
			"create_new_batch": 0,
			"valuation_rate": 0,
			"allow_negative_stock": 0,
		}
	).insert(ignore_permissions=True)


def _ensure_item_default(item_code, warehouse):
	"""Sales Order / Delivery Note need a default warehouse per company for new lines."""
	item = frappe.get_doc("Item", item_code)
	if any(d.company == COMPANY for d in item.item_defaults):
		return
	item.append("item_defaults", {"company": COMPANY, "default_warehouse": warehouse})
	item.flags.ignore_permissions = True
	item.save()


def _ensure_warehouse(wname, abbr):
	name = f"{wname} - {abbr}"
	if not frappe.db.exists("Warehouse", name):
		parent = PARENT_WAREHOUSE if frappe.db.exists("Warehouse", PARENT_WAREHOUSE) else None
		doc = frappe.get_doc(
			{"doctype": "Warehouse", "warehouse_name": wname, "company": COMPANY, "parent_warehouse": parent}
		)
		# Sites add mandatory custom fields to Warehouse (Kaitet: custom_farm); inherit them from the parent.
		if parent:
			for df in frappe.get_meta("Warehouse").get("fields", {"reqd": 1}):
				if not doc.get(df.fieldname):
					doc.set(df.fieldname, frappe.db.get_value("Warehouse", parent, df.fieldname))
		doc.insert(ignore_permissions=True)
	return name


def _ensure_custom_fields():
	so = []
	prev = "customer"
	so.append({"fieldname": "avocado_export_section", "label": "Avocado export", "fieldtype": "Section Break",
		"insert_after": "items", "collapsible": 1})
	prev = "avocado_export_section"
	for fieldname, label, ftype, options in SO_FIELDS:
		row = {"fieldname": fieldname, "fieldtype": ftype, "insert_after": prev, "allow_on_submit": 1}
		if label:
			row["label"] = label
		if options:
			row["options"] = options
		so.append(row)
		prev = fieldname

	create_custom_fields(
		{
			"Stock Entry": [
				{"fieldname": "avocado_grn", "label": "Avocado GRN", "fieldtype": "Link",
					"options": "Goods Receipt Note", "insert_after": "stock_entry_type", "read_only": 1},
				{"fieldname": "avocado_pallet", "label": "Avocado pallet", "fieldtype": "Link",
					"options": "Pallet Record", "insert_after": "avocado_grn", "read_only": 1},
				{"fieldname": "avocado_purpose", "label": "Avocado step", "fieldtype": "Select",
					"options": PURPOSES, "insert_after": "avocado_pallet", "read_only": 1},
			],
			"Batch": [
				{"fieldname": "avocado_pallet", "label": "Avocado pallet", "fieldtype": "Link",
					"options": "Pallet Record", "insert_after": "item", "read_only": 1},
				{"fieldname": "avocado_grn", "label": "Avocado GRN", "fieldtype": "Link",
					"options": "Goods Receipt Note", "insert_after": "avocado_pallet", "read_only": 1},
				{"fieldname": "avocado_size", "label": "Count size", "fieldtype": "Data",
					"insert_after": "avocado_grn", "read_only": 1},
				{"fieldname": "avocado_carton_type", "label": "Carton type", "fieldtype": "Data",
					"insert_after": "avocado_size", "read_only": 1},
				{"fieldname": "avocado_dm_pct", "label": "Dry matter %", "fieldtype": "Float",
					"insert_after": "avocado_carton_type", "read_only": 1},
			],
			"Pallet Record": [
				{"fieldname": "stock_entry", "label": "Stock Entry", "fieldtype": "Link",
					"options": "Stock Entry", "insert_after": "cold_room", "read_only": 1},
			],
			"Goods Receipt Note": [
				{"fieldname": "closed_at", "label": "Closed at", "fieldtype": "Datetime",
					"insert_after": "status", "read_only": 1},
			],
			"Avocado Dispatch Form": [
				{"fieldname": "sales_order", "label": "Sales Order (proforma)", "fieldtype": "Link",
					"options": "Sales Order", "insert_after": "proforma_invoice"},
				{"fieldname": "delivery_note", "label": "Delivery Note", "fieldtype": "Link",
					"options": "Delivery Note", "insert_after": "sales_order", "read_only": 1,
					"allow_on_submit": 1, "no_copy": 1},
			],
			"Sales Order": so,
		},
		update=True,
		# Skip re-validating the whole target doctype: a site's unrelated broken fields (kaitet.local's
		# Sales Order links a missing "Consignee" doctype) must not block these simple fields.
		# Migrate/patches already run with this on.
		ignore_validate=True,
	)
	# create_custom_fields does not always add the columns (seen on 16.27); make sure they exist.
	for dt in ("Stock Entry", "Batch", "Pallet Record", "Goods Receipt Note", "Avocado Dispatch Form", "Sales Order"):
		frappe.clear_cache(doctype=dt)
		frappe.db.updatedb(dt)
