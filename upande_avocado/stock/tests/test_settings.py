import frappe
from frappe.tests import IntegrationTestCase

from upande_avocado.stock.settings import get_settings
from upande_avocado.stock.settings_seed import clean_sizes, ensure_settings

S = "Avocado Post Harvest Settings"


def _clear():
	frappe.db.delete("Singles", {"doctype": S})
	for child in ("Avocado Carton Type", "Avocado Count Size", "Avocado Cold Room Setting",
			"Avocado Block Planting Year", "Avocado Posting Role", "Sticker Box Allocation"):
		frappe.db.delete(child, {"parent": S})
	frappe.clear_document_cache(S, S)


OLD_STOCK = {"company": "Kaitet Ltd.", "cogs_account": "ECE Factory Inputs - KL",
	"carton_item_4kg": "Hass Avocado 4kg Carton", "carton_item_10kg": "Hass Avocado 10kg Carton",
	"default_carton_type": "10kg", "field_item": "Hass Avocado Field", "auto_close_idle_hours": 36}
OLD_STICKER = {"avg_crate_weight_kg": 17.5, "reject_pct": 15,
	"box_sizes": [{"label": "4kg Export Box", "box_weight_kg": 4, "allocation_pct": 90}]}


class TestAvocadoSettings(IntegrationTestCase):
	def test_seed_copies_old_singles(self):
		_clear()
		ensure_settings(sources={"Avocado Stock Settings": OLD_STOCK, "Sticker Calculation Settings": OLD_STICKER})
		s = get_settings()
		self.assertEqual(s.cogs_account, "ECE Factory Inputs - KL")
		self.assertEqual(s.auto_close_idle_hours, 36)
		self.assertEqual(s.carton_items, {"4kg": "Hass Avocado 4kg Carton", "10kg": "Hass Avocado 10kg Carton"})
		self.assertEqual(s.default_carton_type, "10kg")
		self.assertEqual(s.avg_crate_weight_kg, 17.5)
		self.assertEqual([b.label for b in s.box_sizes], ["4kg Export Box"])
		self.assertIn("DAIRY", [r.prefix for r in s.planting_years])
		self.assertEqual(s.prefixes["pallet"], ("PAL", 5))

	def test_seed_never_overwrites(self):
		_clear()
		ensure_settings(sources={"Avocado Stock Settings": OLD_STOCK})
		frappe.db.set_single_value(S, "cogs_account", "Stock Adjustment - KL")
		ensure_settings(sources={"Avocado Stock Settings": OLD_STOCK})
		self.assertEqual(get_settings().cogs_account, "Stock Adjustment - KL")

	def test_clean_sizes(self):
		self.assertEqual(clean_sizes(["20", "12, 16", "24+", " 18 ", None, "20", "8"]), ["8", "18", "20"])

	def test_carton_type_needs_item(self):
		doc = frappe.get_single(S)
		doc.append("carton_types", {"carton_code": "6kg", "kg_per_carton": 6})
		with self.assertRaises(frappe.ValidationError):
			doc.save()

	def test_get_settings_shape(self):
		ensure_settings()
		s = get_settings()
		self.assertIsInstance(s.posting_roles, set)
		self.assertIn("Loading Clerk", s.posting_roles)
		self.assertTrue(all(isinstance(z, dict) and z["label"].endswith("s") for z in s.sizes))
		self.assertIn(s.default_carton_type, s.carton_items)
