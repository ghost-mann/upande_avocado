import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock.entries import batch_qty, entries
from upande_avocado.stock.intake import field_balance
from upande_avocado.stock.packing import move_pallet, post_pallet
from upande_avocado.stock.tests.utils import make_grn_with_hdns, make_pallet

C4 = "Hass Avocado 4kg Carton"
C10 = "Hass Avocado 10kg Carton"
ROOM1 = "Avocado Cold Room 1 - KL"
ROOM2 = "Avocado Cold Room 2 - KL"
PACKED = "Avocado Packed - KL"


class TestAvocadoPacking(IntegrationTestCase):
	def test_pack_moves_kg_to_cartons(self):
		grn, hdns = make_grn_with_hdns([500, 500])
		pid = make_pallet(grn, hdns[0], 264, 990, cold_room=ROOM1)
		self.assertEqual(field_balance(grn), 10)
		self.assertEqual(batch_qty(pid, ROOM1, C4), 264)
		se = frappe.db.get_value("Pallet Record", pid, "stock_entry")
		self.assertEqual(frappe.db.get_value("Stock Entry", se, "avocado_purpose"), "Pack")
		self.assertEqual(frappe.db.get_value("Batch", pid, "avocado_size"), "20")

	def test_overpack_tops_up(self):
		grn, hdns = make_grn_with_hdns([500])
		make_pallet(grn, hdns[0], 130, 520, cold_room=ROOM1)
		tops = entries(grn=grn, purpose="Over-pack top-up")
		self.assertEqual(len(tops), 1)
		self.assertEqual(frappe.get_doc("Stock Entry", tops[0]).items[0].qty, 20)
		self.assertEqual(field_balance(grn), 0)

	def test_rerecord_pallet_idempotent(self):
		grn, hdns = make_grn_with_hdns([1000])
		pid = make_pallet(grn, hdns[0], 100, 400, cold_room=ROOM1)
		first = frappe.db.get_value("Pallet Record", pid, "stock_entry")
		self.assertEqual(post_pallet(pid), first)
		self.assertEqual(len(entries(pallet=pid, purpose="Pack")), 1)
		frappe.db.set_value("Pallet Record", pid, {"box_count": 120, "net_weight_kg": 480})
		second = post_pallet(pid)
		self.assertNotEqual(first, second)
		self.assertEqual(frappe.db.get_value("Stock Entry", first, "docstatus"), 2)
		self.assertEqual(batch_qty(pid, ROOM1, C4), 120)
		self.assertEqual(field_balance(grn), 520)

	def test_pack_refused_without_intake(self):
		grn, hdns = make_grn_with_hdns([])
		with self.assertRaisesRegex(frappe.ValidationError, "Weigh intake"):
			make_pallet(grn, hdns[0], 10, 40, cold_room=ROOM1)

	def test_pack_refused_on_closed_grn(self):
		grn, hdns = make_grn_with_hdns([100])
		frappe.db.set_value("Goods Receipt Note", grn, "status", "Closed")
		with self.assertRaisesRegex(frappe.ValidationError, "is closed"):
			make_pallet(grn, hdns[0], 10, 40, cold_room=ROOM1)

	def test_move_pallet(self):
		grn, hdns = make_grn_with_hdns([1000])
		pid = make_pallet(grn, hdns[0], 50, 200)
		self.assertEqual(batch_qty(pid, PACKED, C4), 50)
		move_pallet(pid, ROOM2)
		self.assertEqual(batch_qty(pid, PACKED, C4), 0)
		self.assertEqual(batch_qty(pid, ROOM2, C4), 50)
		self.assertIsNone(move_pallet(pid, ROOM2))  # already there

	def test_default_and_10kg_carton_type(self):
		grn, hdns = make_grn_with_hdns([1000])
		pid = make_pallet(grn, hdns[0], 20, 80, cold_room=ROOM1, carton_type=None)
		self.assertEqual(batch_qty(pid, ROOM1, C4), 20)
		pid10 = make_pallet(grn, hdns[0], 10, 100, cold_room=ROOM1, carton_type="10kg")
		self.assertEqual(batch_qty(pid10, ROOM1, C10), 10)


class TestPackedPalletEndpoint(IntegrationTestCase):
	def test_stock_failure_saves_nothing(self):
		from upande_avocado.api.record_packed_pallet import record_packed_pallet
		from upande_avocado.stock.tests.utils import uid

		grn, hdns = make_grn_with_hdns([])  # no intake weights -> stock must refuse
		frappe.db.commit = lambda: None  # keep the test transaction intact
		pid = uid("PAL")
		frappe.local.form_dict = frappe._dict(pallet_id=pid, size="20", box_count=10, weight_kg=40,
			cold_room=ROOM1, grn=grn, batch_id=hdns[0])
		frappe.local.response = frappe._dict()
		try:
			frappe.db.savepoint("before_call")
			orig_rollback = frappe.db.rollback
			frappe.db.rollback = lambda **kw: orig_rollback(save_point="before_call")
			record_packed_pallet()
		finally:
			frappe.db.rollback = orig_rollback
			del frappe.db.commit
		self.assertIn("Weigh intake", frappe.local.response["message"]["error"])
		self.assertFalse(frappe.db.exists("Pallet Record", pid))
