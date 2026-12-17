import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock.settings import SETTINGS
from upande_avocado.stock.tests.utils import uid


def _call(fn, **kw):
	frappe.local.form_dict = frappe._dict(kw)
	frappe.local.response = frappe._dict()
	fn()
	return frappe.local.response.get("message")


def _set_sizes(sizes):
	s = frappe.get_single(SETTINGS)
	s.set("count_sizes", [{"size": z, "label": f"{z}s", "active": 1} for z in sizes])
	s.flags.ignore_mandatory = True
	s.save()


class TestDynamicLists(IntegrationTestCase):
	def test_size_demand_uses_settings(self):
		from upande_avocado.api.get_size_demand import get_size_demand

		_set_sizes(["97"])
		frappe.db.sql("INSERT INTO `tabPallet Record` (name, pallet_id, size, status, net_weight_kg, creation, modified)"
			" VALUES (%s, %s, '97', 'Closed', 100, NOW(), NOW())", (uid("PT"),) * 2)
		out = _call(get_size_demand)
		self.assertEqual([(r["size"], r["label"], r["available_kg"]) for r in out], [("97", "97s", 100.0)])

	def test_packing_context_and_dashboard_sizes(self):
		from upande_avocado.api import dashboard as dash

		_set_sizes(["96", "98"])
		self.assertEqual([z["size"] for z in dash.size_list()], ["96", "98"])

	def test_sticker_prefix_from_settings(self):
		from upande_avocado.api.preview_next_sticker_id import preview_next_sticker_id

		frappe.db.set_single_value(SETTINGS, {"pallet_prefix": "ZQX", "pallet_pad": 3})
		out = _call(preview_next_sticker_id, sticker_type="pallet")
		self.assertEqual(out["next_id"], "ZQX-001")

	def test_planting_year_from_settings(self):
		from upande_avocado.api.avocado_overview import planting_year

		rules = [frappe._dict(prefix="DAIRY", from_block_no=0, year="2023"),
			frappe._dict(prefix="DAIRY", from_block_no=5, year="2024"), frappe._dict(prefix="WESA", from_block_no=0, year="2022")]
		self.assertEqual(planting_year("DAIRY BLK 6 - KL", rules), "2024")
		self.assertEqual(planting_year("DAIRY BLK 2 - KL", rules), "2023")
		self.assertEqual(planting_year("WESA - KL", rules), "2022")
		self.assertEqual(planting_year("UNKNOWN BLK 1", rules), "unclassified")

	def test_cold_rooms_from_settings(self):
		from upande_avocado.api import dashboard as dash

		s = frappe.get_single(SETTINGS)
		s.set("cold_rooms", [{"warehouse": "Avocado Cold Room 1 - KL", "label": "CR1", "pallet_capacity": 50}])
		s.flags.ignore_mandatory = True
		s.save()
		rooms = dash.cold_room_cards()
		self.assertEqual([(r["name"], r["room_name"], r["max"]) for r in rooms][0][:2], ("Avocado Cold Room 1 - KL", "CR1"))
		self.assertEqual(len(rooms), 1)
