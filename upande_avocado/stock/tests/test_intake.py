import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock.intake import field_balance, intake_kg, post_intake_receipt
from upande_avocado.stock.tests.utils import add_weight, make_grn_with_hdns


class TestAvocadoIntake(IntegrationTestCase):
	def test_receipt_posts_intake_kg(self):
		grn, _ = make_grn_with_hdns([18, 19, 20])
		se = post_intake_receipt(grn)
		doc = frappe.get_doc("Stock Entry", se)
		self.assertEqual(doc.docstatus, 1)
		self.assertEqual(doc.stock_entry_type, "Material Receipt")
		self.assertEqual(doc.avocado_purpose, "Intake")
		self.assertEqual(doc.items[0].qty, 57)
		self.assertEqual(doc.items[0].batch_no, grn)
		self.assertEqual(field_balance(grn), 57)

	def test_receipt_counts_all_hdns_of_grn(self):
		grn, hdns = make_grn_with_hdns([18], hdn_count=2)
		add_weight(hdns[1], grn, 22)
		self.assertEqual(intake_kg(grn), 40)

	def test_receipt_requires_weights(self):
		grn, _ = make_grn_with_hdns([])
		with self.assertRaises(frappe.ValidationError):
			post_intake_receipt(grn)

	def test_receipt_reposts_on_change(self):
		grn, hdns = make_grn_with_hdns([18, 19, 20])
		first = post_intake_receipt(grn)
		self.assertEqual(post_intake_receipt(grn), first)  # unchanged -> same entry
		add_weight(hdns[0], grn, 10)
		second = post_intake_receipt(grn)
		self.assertNotEqual(first, second)
		self.assertEqual(frappe.get_doc("Stock Entry", second).items[0].qty, 10)  # only the difference
		self.assertEqual(frappe.db.get_value("Stock Entry", first, "docstatus"), 1)
		self.assertEqual(field_balance(grn), 67)

	def test_crate_weight_endpoint_writes_hdn(self):
		from upande_avocado.api.record_crate_weight import record_crate_weight

		grn, hdns = make_grn_with_hdns([])
		crate = frappe.db.get_value("Crate", {}, "name")
		frappe.get_doc({"doctype": "Crate Allocation", "crate_id": crate, "batch_id_ref": hdns[0],
			"status": "Received"}).insert(ignore_permissions=True)
		frappe.local.form_dict = frappe._dict(crate_id=crate, weight_kg=17.5, grn=grn, batch_id=hdns[0])
		frappe.local.response = frappe._dict()
		frappe.db.commit = lambda: None  # the endpoint commits; keep the test transaction
		try:
			record_crate_weight()
		finally:
			del frappe.db.commit
		self.assertNotIn("error", frappe.local.response.get("message") or {}, frappe.local.response)
		self.assertEqual(frappe.db.get_value("Harvest Delivery Note", hdns[0], "total_incoming_kg"), 17.5)
