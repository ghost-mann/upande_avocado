import frappe
from frappe.tests import IntegrationTestCase


class TestAvocadoStockSetup(IntegrationTestCase):
	def test_ensure_setup_idempotent(self):
		from upande_avocado.stock.setup import ensure_setup
		from upande_avocado.stock.settings import get_settings

		ensure_setup()
		ensure_setup()

		uoms = {
			"Hass Avocado Field": "Kg",
			"Hass Avocado 4kg Carton": "Carton",
			"Hass Avocado 10kg Carton": "Carton",
			"Hass Avocado Reject": "Kg",
		}
		for item, uom in uoms.items():
			self.assertEqual(frappe.db.get_value("Item", item, "stock_uom"), uom)
		for item in ("Hass Avocado Field", "Hass Avocado 4kg Carton", "Hass Avocado 10kg Carton"):
			self.assertEqual(frappe.db.get_value("Item", item, "has_batch_no"), 1)
		for wh in ("Avocado Intake - KL", "Avocado Packed - KL", "Avocado Rejects - KL"):
			self.assertEqual(frappe.db.get_value("Warehouse", wh, "company"), "Kaitet Ltd.")
		self.assertTrue(frappe.get_meta("Stock Entry").has_field("avocado_purpose"))
		self.assertTrue(frappe.get_meta("Pallet Record").has_field("stock_entry"))
		self.assertTrue(frappe.get_meta("Avocado Dispatch Form").has_field("delivery_note"))

		s = get_settings()
		self.assertEqual(s.carton_items["4kg"], "Hass Avocado 4kg Carton")
		self.assertEqual(s.carton_items["10kg"], "Hass Avocado 10kg Carton")
		self.assertEqual(s.auto_close_idle_hours, 48)
		self.assertEqual(s.company, "Kaitet Ltd.")
