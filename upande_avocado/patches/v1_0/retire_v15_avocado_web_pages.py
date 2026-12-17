"""The app now ships /avocado-post-harvest (dashboard) and /avocado-stickers (sticker tools);
the 12 v15 avocado Web Pages are removed (their HTML stays in the v15 backup)."""

import frappe

ROUTES = ["avocado-batches", "avocado-operations-room", "avocado-overview", "avocado-overview-main", "avocado-overview-v3",
	"avocado-overview3", "avocado-packhouse-dashboard", "avocado-pallets", "avocado-post-harvest", "avocado-process-simulation",
	"avocado-quality", "avocado-throughput"]


def execute():
	for name in frappe.get_all("Web Page", filters={"route": ["in", ROUTES]}, pluck="name"):
		frappe.delete_doc("Web Page", name, ignore_permissions=True, force=True)
	frappe.clear_cache()
