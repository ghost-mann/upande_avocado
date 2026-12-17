import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from upande_avocado.stock.health import stock_health
from upande_avocado.stock.intake import post_intake_receipt
from upande_avocado.stock.tests.utils import make_grn_with_hdns


class TestAvocadoStockHealth(IntegrationTestCase):
	def setUp(self):
		frappe.db.set_single_value("Avocado Post Harvest Settings", "go_live_date", add_days(today(), -3))

	def test_health_lists_grn_without_intake(self):
		grn, _ = make_grn_with_hdns([100])
		self.assertIn(grn, [r["name"] for r in stock_health()["grns_without_intake"]])
		post_intake_receipt(grn)
		self.assertNotIn(grn, [r["name"] for r in stock_health()["grns_without_intake"]])

	def test_health_lists_pallet_without_entry(self):
		from upande_avocado.stock.tests.utils import uid

		pid = uid("PAL")
		frappe.get_doc({"doctype": "Pallet Record", "pallet_id": pid, "box_count": 10, "net_weight_kg": 40,
			"status": "In Storage", "packed_at": frappe.utils.now_datetime()}).insert(ignore_permissions=True)
		self.assertIn(pid, [r["name"] for r in stock_health()["pallets_without_entry"]])

	def test_health_empty_without_go_live(self):
		frappe.db.set_single_value("Avocado Post Harvest Settings", "go_live_date", None)
		make_grn_with_hdns([100])
		self.assertEqual(stock_health()["grns_without_intake"], [])


class TestDashboardInvoices(IntegrationTestCase):
	def test_multi_line_invoice_counted_once(self):
		from upande_avocado.api.post_harvest_dashboard import post_harvest_dashboard

		def kpis():
			frappe.local.form_dict = frappe._dict(tab="non_export_invoices")
			frappe.local.response = frappe._dict()
			post_harvest_dashboard()
			return frappe.local.response["message"]["kpis"]

		before = kpis()
		si = frappe.get_doc({"doctype": "Sales Invoice", "company": "Kaitet Ltd.", "customer": "Avoil Industries Ltd",
			"posting_date": frappe.utils.today(), "due_date": frappe.utils.today(), "update_stock": 0,
			"items": [{"item_code": "Hass Avocado 4kg Carton", "qty": 10, "rate": 7, "uom": "Carton", "cost_center": "Avocado Packhouse - KL"},
				{"item_code": "Hass Avocado 4kg Carton", "qty": 5, "rate": 7, "uom": "Carton", "cost_center": "Avocado Packhouse - KL"},
				{"item_code": "Hass Avocado 10kg Carton", "qty": 2, "rate": 12, "uom": "Carton", "cost_center": "Avocado Packhouse - KL"}]})
		si.flags.ignore_mandatory = True
		si.insert(ignore_permissions=True)
		after = kpis()
		self.assertEqual(after["invoices"] - before["invoices"], 1)
		self.assertAlmostEqual(after["total_amount"] - before["total_amount"], si.grand_total, places=2)
