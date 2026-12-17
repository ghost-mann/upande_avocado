import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from upande_avocado.stock.entries import batch_qty, entries
from upande_avocado.stock.intake import field_balance
from upande_avocado.stock.packing import post_pallet
from upande_avocado.stock.tests.utils import (
	make_dispatch_form, make_grn_with_hdns, make_hdn, make_pallet, make_sales_order,
)

ROOM1 = "Avocado Cold Room 1 - KL"
FLOOR = "avocado-floor-test@example.com"
OUTSIDER = "avocado-outsider-test@example.com"


def _user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "T", "send_welcome_email": 0,
			"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)


def _call(endpoint, **kw):
	frappe.local.form_dict = frappe._dict(kw)
	frappe.local.response = frappe._dict()
	frappe.db.commit = lambda: None
	try:
		endpoint()
	finally:
		del frappe.db.commit
	return frappe.local.response.get("message") or {}


class TestElevationKeepsSession(IntegrationTestCase):
	def test_session_and_form_dict_untouched(self):
		_user(FLOOR, ["Loading Clerk", "Packhouse Receiver"])
		grn, hdns = make_grn_with_hdns([100])
		frappe.set_user(FLOOR)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.local.session.sid = "cookie-sid-123"
		frappe.local.session.data = frappe._dict(csrf_token="tok", session_expiry="06:00:00")
		session_obj = frappe.local.session
		frappe.local.form_dict = frappe._dict(marker="keep")
		make_pallet(grn, hdns[0], 10, 40, cold_room=ROOM1)
		self.assertIs(frappe.local.session, session_obj)
		self.assertEqual(frappe.session.sid, "cookie-sid-123")
		self.assertEqual(frappe.session.data.get("csrf_token"), "tok")
		self.assertEqual(frappe.session.user, FLOOR)
		self.assertEqual(frappe.local.form_dict.get("marker"), "keep")

	def test_user_without_packhouse_role_refused(self):
		_user(OUTSIDER, ["Blogger"])
		grn, hdns = make_grn_with_hdns([100])
		frappe.set_user(OUTSIDER)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			make_pallet(grn, hdns[0], 10, 40, cold_room=ROOM1)


class TestClosedGrnRefusesWeights(IntegrationTestCase):
	def test_crate_weight_refused_after_close(self):
		from upande_avocado.api.record_crate_weight import record_crate_weight

		grn, hdns = make_grn_with_hdns([100])
		frappe.db.set_value("Goods Receipt Note", grn, "status", "Closed")
		crate = frappe.db.get_value("Crate", {}, "name")
		frappe.get_doc({"doctype": "Crate Allocation", "crate_id": crate, "batch_id_ref": hdns[0],
			"status": "Received"}).insert(ignore_permissions=True)
		msg = _call(record_crate_weight, crate_id=crate, weight_kg=10, grn=grn, batch_id=hdns[0])
		self.assertIn("closed", msg.get("error", ""))

	def test_estimated_weight_refused_after_close(self):
		from upande_avocado.api.accept_estimated_batch_weight import accept_estimated_batch_weight

		grn, hdns = make_grn_with_hdns([100])
		frappe.db.set_value("Goods Receipt Note", grn, "status", "Closed")
		msg = _call(accept_estimated_batch_weight, batch_id=hdns[0], grn=grn)
		self.assertIn("closed", msg.get("error", ""))


class TestDispatchedPallet(IntegrationTestCase):
	def test_repost_of_dispatched_pallet_refused(self):
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		for f in ("custom_consignee", "custom_order_name"):
			if frappe.get_meta("Sales Order").get_field(f):
				make_property_setter("Sales Order", f, "reqd", 0, "Check", validate_fields_for_doctype=False)
		self.addCleanup(frappe.clear_cache, doctype="Sales Order")
		frappe.db.set_single_value("Avocado Post Harvest Settings", "cogs_account", "ECE Factory Inputs - KL")
		grn, hdns = make_grn_with_hdns([1000])
		pid = make_pallet(grn, hdns[0], 10, 40, cold_room=ROOM1)
		make_dispatch_form(make_sales_order({"Hass Avocado 4kg Carton": (10, 7)}), [pid]).submit()
		with self.assertRaisesRegex(frappe.ValidationError, "dispatched"):
			post_pallet(pid)


class TestPackMatchesGrn(IntegrationTestCase):
	def test_grn_change_reposts(self):
		grn_a, hdns_a = make_grn_with_hdns([100])
		grn_b, hdns_b = make_grn_with_hdns([100])
		pid = make_pallet(grn_a, hdns_a[0], 10, 40, cold_room=ROOM1)
		frappe.db.set_value("Pallet Record", pid, {"grn_number": grn_b, "harvest_delivery_note": hdns_b[0]})
		post_pallet(pid)
		self.assertEqual(field_balance(grn_a), 100)
		self.assertEqual(field_balance(grn_b), 60)


class TestDownwardIntakeCorrection(IntegrationTestCase):
	def test_weight_removed_after_packing_does_not_block(self):
		grn, hdns = make_grn_with_hdns([50, 50])
		make_pallet(grn, hdns[0], 20, 90, cold_room=ROOM1)  # 10 kg left
		wr = frappe.get_all("Weight Record", filters={"harvest_delivery_note": hdns[0], "record_type": "Incoming"},
			pluck="name", limit=1)[0]
		frappe.db.delete("Weight Record", {"name": wr})  # intake now 50 < 90 packed
		pid2 = make_pallet(grn, hdns[0], 2, 8, cold_room=ROOM1)  # must not throw
		self.assertTrue(frappe.db.get_value("Pallet Record", pid2, "stock_entry"))


class TestAutoCloseNeedsIntake(IntegrationTestCase):
	def test_unweighed_grn_stays_open(self):
		from upande_avocado.stock.grn_close import auto_close_idle

		frappe.db.set_single_value("Avocado Post Harvest Settings", "go_live_date", add_to_date(now_datetime(), days=-3))
		grn, _ = make_grn_with_hdns([])
		frappe.db.set_value("Goods Receipt Note", grn, "received_at", add_to_date(now_datetime(), hours=-49))
		self.assertNotIn(grn, auto_close_idle())
		self.assertEqual(frappe.db.get_value("Goods Receipt Note", grn, "status"), "Active")


class TestCloseRechecksAfterLock(IntegrationTestCase):
	def test_close_twice_posts_rejects_once(self):
		from upande_avocado.stock.grn_close import close_grn
		from upande_avocado.stock.tests.utils import add_weight

		grn, hdns = make_grn_with_hdns([100])
		add_weight(hdns[0], grn, 10, record_type="Reject")
		close_grn(grn)
		close_grn(grn)
		self.assertEqual(len(entries(grn=grn, purpose="Rejects")), 1)
