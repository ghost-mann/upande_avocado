import frappe

from upande_avocado.stock.health import stock_health


@frappe.whitelist()
def avocado_stock_health():
    frappe.response["message"] = stock_health()
