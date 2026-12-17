import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock.tests.utils import make_grn_with_hdns, make_pallet

FLOOR_USER = "avocado-floor-test@example.com"


class TestFloorUserPosts(IntegrationTestCase):
	"""Packhouse staff (Loading Clerk / Packhouse Receiver) have no stock roles; posting must still work."""

	def setUp(self):
		if not frappe.db.exists("User", FLOOR_USER):
			frappe.get_doc({"doctype": "User", "email": FLOOR_USER, "first_name": "Floor", "send_welcome_email": 0,
				"roles": [{"role": "Loading Clerk"}, {"role": "Packhouse Receiver"}]}).insert(ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_floor_user_packs_and_closes(self):
		from upande_avocado.stock.grn_close import close_grn

		grn, hdns = make_grn_with_hdns([100])
		frappe.set_user(FLOOR_USER)
		pid = make_pallet(grn, hdns[0], 10, 40, cold_room="Avocado Cold Room 1 - KL")
		self.assertEqual(frappe.session.user, FLOOR_USER)  # user restored after posting
		close_grn(grn)
		frappe.set_user("Administrator")
		se = frappe.db.get_value("Pallet Record", pid, "stock_entry")
		self.assertIn(FLOOR_USER, frappe.db.get_value("Stock Entry", se, "remarks"))
		self.assertEqual(frappe.db.get_value("Goods Receipt Note", grn, "status"), "Closed")
