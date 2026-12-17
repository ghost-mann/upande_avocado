import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock.entries import batch_qty
from upande_avocado.stock.tests.utils import make_dispatch_form, make_grn_with_hdns, make_pallet, make_sales_order, uid

C4 = "Hass Avocado 4kg Carton"
C10 = "Hass Avocado 10kg Carton"
ROOM1 = "Avocado Cold Room 1 - KL"


class TestAvocadoDispatch(IntegrationTestCase):
	def setUp(self):
		# kaitet.local still has flower-order fields mandatory on Sales Order (live v16 does not);
		# relax them for the test only — the property setters roll back with the test.
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		for f in ("custom_consignee", "custom_order_name"):
			if frappe.get_meta("Sales Order").get_field(f):
				make_property_setter("Sales Order", f, "reqd", 0, "Check", validate_fields_for_doctype=False)
		self.addCleanup(frappe.clear_cache, doctype="Sales Order")
		frappe.db.set_single_value("Avocado Post Harvest Settings", "cogs_account", "ECE Factory Inputs - KL")
		self.grn, hdns = make_grn_with_hdns([1000])
		self.p1 = make_pallet(self.grn, hdns[0], 60, 240, cold_room=ROOM1)
		self.p2 = make_pallet(self.grn, hdns[0], 50, 200, cold_room=ROOM1)
		self.so = make_sales_order({C4: (100, 7)})

	def test_submit_makes_dn_and_adjusts_so(self):
		form = make_dispatch_form(self.so, [self.p1, self.p2])
		form.submit()
		self.assertEqual(frappe.db.get_value("Sales Order Item", {"parent": self.so, "item_code": C4}, "qty"), 110)
		dn = frappe.get_doc("Delivery Note", form.delivery_note)
		self.assertEqual(dn.docstatus, 1)
		self.assertEqual(sorted(r.batch_no for r in dn.items), sorted([self.p1, self.p2]))
		self.assertEqual(sum(r.qty for r in dn.items), 110)
		self.assertTrue(all(r.against_sales_order == self.so and r.rate == 7 for r in dn.items))
		self.assertEqual(batch_qty(self.p1, ROOM1, C4), 0)

	def test_cancel_form_cancels_dn(self):
		form = make_dispatch_form(self.so, [self.p1])
		form.submit()
		dn = form.delivery_note
		form.reload()
		form.cancel()
		self.assertEqual(frappe.db.get_value("Delivery Note", dn, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Pallet Record", self.p1, "status"), "In Storage")
		self.assertEqual(batch_qty(self.p1, ROOM1, C4), 60)

	def test_submit_fails_for_unstocked_pallet(self):
		form = make_dispatch_form(self.so, [self.p1])
		frappe.db.set_value("Pallet Record", self.p1, "stock_entry", None)
		with self.assertRaisesRegex(frappe.ValidationError, self.p1):
			form.submit()

	def test_historic_pallet_refused(self):
		old = uid("PAL")
		frappe.get_doc({"doctype": "Pallet Record", "pallet_id": old, "box_count": 10, "net_weight_kg": 40,
			"carton_type": "4kg", "status": "In Storage"}).insert(ignore_permissions=True)
		form = make_dispatch_form(self.so, [self.p1, old])
		with self.assertRaisesRegex(frappe.ValidationError, "historic"):
			form.submit()

	def test_unpriced_carton_type_refused(self):
		grn, hdns = make_grn_with_hdns([500])
		p10 = make_pallet(grn, hdns[0], 20, 200, cold_room=ROOM1, carton_type="10kg")
		form = make_dispatch_form(self.so, [self.p1, p10])
		with self.assertRaisesRegex(frappe.ValidationError, "no price line for Hass Avocado 10kg Carton"):
			form.submit()

	def test_two_carton_types(self):
		so = make_sales_order({C4: (60, 7), C10: (20, 12)})
		grn, hdns = make_grn_with_hdns([500])
		p10 = make_pallet(grn, hdns[0], 20, 200, cold_room=ROOM1, carton_type="10kg")
		form = make_dispatch_form(so, [self.p1, p10])
		form.submit()
		dn = frappe.get_doc("Delivery Note", form.delivery_note)
		self.assertEqual({r.item_code: r.rate for r in dn.items}, {C4: 7, C10: 12})

	def test_create_invoice_from_dn(self):
		from upande_avocado.api.create_invoice import create_invoice

		form = make_dispatch_form(self.so, [self.p1, self.p2])
		form.submit()
		frappe.local.form_dict = frappe._dict(dispatch_form=form.name)
		frappe.local.response = frappe._dict()
		frappe.db.commit = lambda: None
		try:
			create_invoice()
		finally:
			del frappe.db.commit
		msg = frappe.local.response["message"]
		self.assertNotIn("error", msg, msg)
		si = frappe.get_doc("Sales Invoice", msg["invoice_id"])
		self.assertEqual(si.docstatus, 0)
		self.assertEqual(sum(r.qty for r in si.items), 110)
		self.assertEqual(si.update_stock, 0)


class TestProformaPrint(IntegrationTestCase):
	def test_proforma_renders_from_sales_order(self):
		from upande_avocado.stock.setup import PROFORMA_PRINT_FORMAT

		frappe.db.set_single_value("Avocado Post Harvest Settings", "cogs_account", "ECE Factory Inputs - KL")
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		for f in ("custom_consignee", "custom_order_name"):
			if frappe.get_meta("Sales Order").get_field(f):
				make_property_setter("Sales Order", f, "reqd", 0, "Check", validate_fields_for_doctype=False)
		self.addCleanup(frappe.clear_cache, doctype="Sales Order")
		so = make_sales_order({C4: (5124, 7), C10: (108, 12)})
		frappe.db.set_value("Sales Order", so, {"avocado_container_no": "MSKU1234567", "avocado_voyage_no": "V42"})
		html = frappe.get_print("Sales Order", so, PROFORMA_PRINT_FORMAT)
		self.assertIn("MSKU1234567", html)
		self.assertIn("V42", html)
		self.assertIn("5124", html.replace(",", ""))
		self.assertIn("10Kg", html)
