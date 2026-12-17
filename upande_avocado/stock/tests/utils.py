"""Fixtures for avocado stock tests. Everything is created inside the test transaction."""

import frappe


def uid(prefix):
	return f"{prefix}-T{frappe.generate_hash(length=8).upper()}"


def make_hdn(grn=None):
	name = uid("HDN")
	frappe.get_doc(
		{"doctype": "Harvest Delivery Note", "batch_id": name, "farm_code": "Lokitela", "block": "B1",
			"status": "Received", "grn_number": grn}
	).insert(ignore_permissions=True)
	return name


def add_weight(hdn, grn, kg, record_type="Incoming", ref=None, recorded_at=None):
	doc = frappe.get_doc(
		{"doctype": "Weight Record", "harvest_delivery_note": hdn, "grn_number": grn,
			"record_type": record_type, "reference_id": ref or uid("CR"), "weight_kg": kg,
			"recorded_at": recorded_at or frappe.utils.now_datetime()}
	).insert(ignore_permissions=True)
	return doc.name


def make_grn_with_hdns(crate_kgs, hdn_count=1):
	"""A GRN with `hdn_count` HDNs; crate weights spread over the first HDN."""
	grn = uid("GRN")
	hdns = [make_hdn(grn) for _ in range(hdn_count)]
	frappe.get_doc(
		{"doctype": "Goods Receipt Note", "grn_number": grn, "harvest_delivery_note": hdns[0],
			"status": "Active", "received_at": frappe.utils.now_datetime()}
	).insert(ignore_permissions=True)
	for kg in crate_kgs:
		add_weight(hdns[0], grn, kg)
	return grn, hdns


def make_pallet(grn, hdn, box_count, kg, cold_room=None, carton_type="4kg", size="20"):
	from upande_avocado.stock.packing import post_pallet

	pid = uid("PAL")
	frappe.get_doc(
		{"doctype": "Pallet Record", "pallet_id": pid, "harvest_delivery_note": hdn, "grn_number": grn,
			"size": size, "carton_type": carton_type, "box_count": box_count, "net_weight_kg": kg,
			"status": "In Storage" if cold_room else "Closed", "cold_room": cold_room,
			"packed_at": frappe.utils.now_datetime(), "grower": "Lokitela", "cultivar": "Hass"}
	).insert(ignore_permissions=True)
	post_pallet(pid)
	return pid


def make_sales_order(lines, customer="Avoil Industries Ltd"):
	"""lines: {item_code: (qty, rate)}; one submitted Sales Order (the proforma)."""
	so = frappe.get_doc(
		{"doctype": "Sales Order", "company": "Kaitet Ltd.", "customer": customer,
			"transaction_date": frappe.utils.today(), "delivery_date": frappe.utils.add_days(frappe.utils.today(), 7),
			"items": [{"item_code": code, "qty": qty, "rate": rate, "uom": "Carton",
				"warehouse": "Avocado Cold Room 1 - KL"} for code, (qty, rate) in lines.items()]}
	)
	so.custom_sales_order_type = "Avocados"
	so.custom_business_unit = "Lokitela Orchards"
	so.custom_farm = "Lokitela"
	# kaitet.local still marks flower-order fields (Consignee, Number of Boxes...) mandatory;
	# live v16 does not (checked 2026-12-17), so the test skips that stale rule.
	so.flags.ignore_mandatory = True
	so.insert(ignore_permissions=True)
	so.submit()
	return so.name


def make_dispatch_form(sales_order, pallet_ids):
	rows = []
	for pid in pallet_ids:
		p = frappe.db.get_value("Pallet Record", pid, ["box_count", "net_weight_kg", "carton_type", "size"], as_dict=True)
		rows.append({"pallet": pid, "cartons": p.box_count, "net_weight_kg": p.net_weight_kg,
			"carton_kg_type": p.carton_type, "count_size": p.size})
		frappe.db.set_value("Pallet Record", pid, "status", "Dispatched")
	req = {f: "T" for f in ("commercial_invoice_no", "shipping_booking_no", "importer", "container_no",
		"port_of_discharge", "destination", "cultivar", "ggn_no", "genset_no", "seal_no", "vehicle_no", "trailer_no")}
	doc = frappe.get_doc(
		{"doctype": "Avocado Dispatch Form", "naming_series": "PHF-.YYYY.-.####", "issue_date": frappe.utils.today(),
			"dm_smartfresh_tier": frappe.get_meta("Avocado Dispatch Form").get_field("dm_smartfresh_tier").options.split("\n")[1],
			"set_point": 5, "stepdown_1": 5, "stepdown_2": 5, "oxygen_pct": 5, "co2_pct": 5,
			"sales_order": sales_order, "pallets": rows, **req}
	)
	doc.insert(ignore_permissions=True)
	return doc
