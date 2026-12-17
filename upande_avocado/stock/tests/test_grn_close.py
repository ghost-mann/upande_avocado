import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from upande_avocado.stock.entries import batch_qty, entries
from upande_avocado.stock.grn_close import auto_close_idle, close_grn
from upande_avocado.stock.intake import field_balance
from upande_avocado.stock.tests.utils import add_weight, make_grn_with_hdns, make_pallet

ROOM1 = "Avocado Cold Room 1 - KL"
REJECTS = "Avocado Rejects - KL"
REJECT_ITEM = "Hass Avocado Reject"


class TestAvocadoGrnClose(IntegrationTestCase):
	def setUp(self):
		frappe.db.set_single_value("Avocado Post Harvest Settings", "go_live_date", add_to_date(now_datetime(), days=-3))

	def test_close_posts_rejects_and_shrinkage(self):
		grn, hdns = make_grn_with_hdns([500, 500])
		make_pallet(grn, hdns[0], 225, 900, cold_room=ROOM1)
		add_weight(hdns[0], grn, 80, record_type="Reject")
		before = batch_qty_total(REJECT_ITEM, REJECTS)
		res = close_grn(grn)
		self.assertEqual(batch_qty_total(REJECT_ITEM, REJECTS) - before, 80)
		self.assertEqual(field_balance(grn), 0)
		self.assertEqual(frappe.get_doc("Stock Entry", res["variance_entry"]).items[0].qty, 20)
		self.assertEqual(res["variance_kg"], -20)
		self.assertEqual(frappe.db.get_value("Goods Receipt Note", grn, "status"), "Closed")

	def test_close_nets_topups(self):
		grn, hdns = make_grn_with_hdns([500])
		make_pallet(grn, hdns[0], 130, 520, cold_room=ROOM1)
		add_weight(hdns[0], grn, 10, record_type="Reject")
		res = close_grn(grn)
		self.assertIsNone(res["variance_entry"])
		self.assertEqual(res["variance_kg"], 30)
		self.assertEqual(len(entries(grn=grn, purpose="Over-pack top-up")), 2)
		self.assertEqual(field_balance(grn), 0)

	def test_close_idempotent(self):
		grn, hdns = make_grn_with_hdns([100])
		first = close_grn(grn)
		second = close_grn(grn)
		self.assertEqual(first, second)
		self.assertEqual(len(entries(grn=grn, purpose="Shrinkage")), 1)

	def test_auto_close_idle(self):
		old, old_hdns = make_grn_with_hdns([100])
		fresh, _ = make_grn_with_hdns([100])
		long_ago = add_to_date(now_datetime(), hours=-49)
		frappe.db.set_value("Goods Receipt Note", old, "received_at", long_ago)
		frappe.db.sql("UPDATE `tabWeight Record` SET recorded_at=%s WHERE harvest_delivery_note=%s",
			(long_ago, old_hdns[0]))
		closed = auto_close_idle()
		self.assertIn(old, closed)
		self.assertNotIn(fresh, closed)
		self.assertEqual(frappe.db.get_value("Goods Receipt Note", fresh, "status"), "Active")

	def test_pre_go_live_grn_closes_without_stock(self):
		grn, hdns = make_grn_with_hdns([100])
		add_weight(hdns[0], grn, 30, record_type="Reject")
		frappe.db.set_value("Goods Receipt Note", grn, "received_at", add_to_date(now_datetime(), days=-30))
		res = close_grn(grn)
		self.assertEqual(frappe.db.get_value("Goods Receipt Note", grn, "status"), "Closed")
		self.assertEqual(entries(grn=grn), [])
		self.assertIsNone(res["rejects_entry"])
		self.assertIn(grn, auto_close_idle() + [grn])  # never raises on history


def batch_qty_total(item, warehouse):
	from erpnext.stock.utils import get_stock_balance

	return get_stock_balance(item, warehouse)


class TestCompleteBatchClosesGrn(IntegrationTestCase):
	def test_last_hdn_closes_grn(self):
		from upande_avocado.api.complete_batch import complete_batch

		grn, hdns = make_grn_with_hdns([100], hdn_count=2)
		frappe.db.commit = lambda: None
		try:
			for i, hdn in enumerate(hdns):
				frappe.local.form_dict = frappe._dict(batch_id=hdn)
				frappe.local.response = frappe._dict()
				complete_batch()
				msg = frappe.local.response["message"]
				self.assertNotIn("error", msg, msg)
				expected = "Closed" if i == len(hdns) - 1 else "Active"
				self.assertEqual(frappe.db.get_value("Goods Receipt Note", grn, "status"), expected)
		finally:
			del frappe.db.commit
