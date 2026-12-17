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
