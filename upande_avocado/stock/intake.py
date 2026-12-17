"""Field fruit received at the packhouse: one Material Receipt per GRN (batch = GRN)."""

import frappe
from frappe import _
from frappe.utils import flt

from upande_avocado.stock.entries import batch_qty, ensure_batch, make_entry
from upande_avocado.stock.elevate import as_system
from upande_avocado.stock.settings import get_settings


def grn_hdns(grn):
	return frappe.get_all("Harvest Delivery Note", filters={"grn_number": grn}, pluck="name")


def _weights(grn, record_type):
	hdns = grn_hdns(grn)
	cond = "grn_number = %(grn)s"
	if hdns:
		cond = "(grn_number = %(grn)s OR harvest_delivery_note IN %(hdns)s)"
	return flt(
		frappe.db.sql(
			f"SELECT COALESCE(SUM(weight_kg), 0) FROM `tabWeight Record` WHERE record_type = %(t)s AND {cond}",
			{"grn": grn, "hdns": tuple(hdns) or ("",), "t": record_type},
		)[0][0],
		3,
	)


def intake_kg(grn):
	return _weights(grn, "Incoming")


def ensure_field_batch(grn):
	return ensure_batch(grn, get_settings().field_item, avocado_grn=grn)


def received_kg(grn):
	"""Net kg already posted as Intake for this GRN (receipts minus correcting issues)."""
	field_item = get_settings().field_item
	return flt(
		frappe.db.sql(
			"""SELECT COALESCE(SUM(CASE WHEN se.stock_entry_type = 'Material Issue' THEN -d.qty ELSE d.qty END), 0)
			FROM `tabStock Entry` se JOIN `tabStock Entry Detail` d ON d.parent = se.name
			WHERE se.docstatus = 1 AND se.avocado_grn = %s AND se.avocado_purpose = 'Intake'
			AND d.item_code = %s""",
			(grn, field_item),
		)[0][0],
		3,
	)


def has_intake(grn):
	return received_kg(grn) > 0


@as_system
def post_intake_receipt(grn):
	"""Bring the GRN's posted intake in line with its Incoming weights.

	First call posts a Material Receipt of all weighed kg. Later calls post only the
	difference (receipt for more, issue for less), so corrections work even after
	pallets have used the fruit. Returns the latest Intake entry.
	"""
	s = get_settings()
	frappe.db.get_value("Goods Receipt Note", grn, "name", for_update=True)  # serialise per GRN
	weighed = intake_kg(grn)
	if weighed <= 0:
		frappe.throw(_("No intake weights recorded for {0}").format(grn), frappe.ValidationError)
	delta = flt(weighed - received_kg(grn), 3)
	if delta < 0:
		# Weights went down after fruit was packed: issue only what is still in the GRN's batch;
		# the GRN close nets out the rest (it shows as gain), so packing is never blocked.
		delta = -min(abs(delta), field_balance(grn))
	if abs(delta) < 0.001:
		latest = frappe.get_all(
			"Stock Entry",
			filters={"docstatus": 1, "avocado_grn": grn, "avocado_purpose": "Intake"},
			pluck="name", order_by="creation desc", limit=1,
		)
		return latest[0]
	batch = ensure_field_batch(grn)
	row = {"item_code": s.field_item, "qty": abs(delta), "batch_no": batch}
	if delta > 0:
		row["t_warehouse"] = s.intake_warehouse
		return make_entry("Material Receipt", [row], avocado_purpose="Intake", grn=grn)
	row["s_warehouse"] = s.intake_warehouse
	row["expense_account"] = s.shrinkage_account
	return make_entry("Material Issue", [row], avocado_purpose="Intake", grn=grn,
		remarks=f"Avocado intake correction — {grn}")


def sync_intake(grn):
	"""Post intake if weights exist; silently skip a GRN that has none yet."""
	if intake_kg(grn) > 0:
		return post_intake_receipt(grn)


def field_balance(grn):
	s = get_settings()
	if not frappe.db.exists("Batch", grn):
		return 0.0
	return batch_qty(grn, s.intake_warehouse, s.field_item)
