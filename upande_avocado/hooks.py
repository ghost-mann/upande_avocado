app_name = "upande_avocado"
app_title = "Upande Avocado"
app_logo_url = "/assets/upande_avocado/images/upande-avocado-logo.svg"
app_publisher = "dev@upande.com"
app_description = "Harvesting to dispatch of avocado"
app_email = "dev@upande.com"
app_license = "mit"

# Apps
# ------------------

# Farm comes from upande_core; Item, Warehouse, Stock Entry, Sales Order, Delivery Note from ERPNext
required_apps = ["erpnext", "upande_core"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "upande_avocado",
# 		"logo": "/assets/upande_avocado/logo.png",
# 		"title": "Upande Avocado",
# 		"route": "/upande_avocado",
# 		"has_permission": "upande_avocado.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/upande_avocado/css/upande_avocado.css"
# app_include_js = "/assets/upande_avocado/js/upande_avocado.js"

# include js, css files in header of web template
# web_include_css = "/assets/upande_avocado/css/upande_avocado.css"
# web_include_js = "/assets/upande_avocado/js/upande_avocado.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "upande_avocado/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "upande_avocado/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "upande_avocado.utils.jinja_methods",
# 	"filters": "upande_avocado.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "upande_avocado.install.before_install"
after_install = [
	"upande_avocado.stock.settings_seed.ensure_settings",
	"upande_avocado.stock.setup.ensure_setup",
	"upande_avocado.desk.ensure_desktop_icon",
]
after_migrate = [
	"upande_avocado.stock.settings_seed.after_migrate",
	"upande_avocado.stock.setup.ensure_setup",
	"upande_avocado.desk.ensure_desktop_icon",
]

# Uninstallation
# ------------

# before_uninstall = "upande_avocado.uninstall.before_uninstall"
# after_uninstall = "upande_avocado.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "upande_avocado.utils.before_app_install"
# after_app_install = "upande_avocado.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "upande_avocado.utils.before_app_uninstall"
# after_app_uninstall = "upande_avocado.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "upande_avocado.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"upande_avocado.tasks.all"
# 	],
# 	"daily": [
# 		"upande_avocado.tasks.daily"
# 	],
# 	"hourly": [
# 		"upande_avocado.tasks.hourly"
# 	],
# 	"weekly": [
# 		"upande_avocado.tasks.weekly"
# 	],
# 	"monthly": [
# 		"upande_avocado.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "upande_avocado.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "upande_avocado.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "upande_avocado.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["upande_avocado.utils.before_request"]
# after_request = ["upande_avocado.utils.after_request"]

# Job Events
# ----------
# before_job = ["upande_avocado.utils.before_job"]
# after_job = ["upande_avocado.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"upande_avocado.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# --- ported avocado Server Scripts (generated by port_server_scripts.py) ---
override_whitelisted_methods = {
 "avocado_overview": "upande_avocado.api.avocado_overview.avocado_overview",
 "upande_avocado._probe_clearcache": "upande_avocado.api.probe_clearcache.probe_clearcache",
 "upande_avocado.accept_batch": "upande_avocado.api.accept_batch.accept_batch",
 "upande_avocado.accept_estimated_batch_weight": "upande_avocado.api.accept_estimated_batch_weight.accept_estimated_batch_weight",
 "upande_avocado.add_crate_to_truck_load": "upande_avocado.api.add_crate_to_truck_load.add_crate_to_truck_load",
 "upande_avocado.add_pallet_to_dispatch": "upande_avocado.api.add_pallet_to_dispatch.add_pallet_to_dispatch",
 "upande_avocado.assign_line_to_size": "upande_avocado.api.assign_line_to_size.assign_line_to_size",
 "upande_avocado.assign_lines_bulk": "upande_avocado.api.assign_lines_bulk.assign_lines_bulk",
 "upande_avocado.batch_timeline": "upande_avocado.api.batch_timeline.batch_timeline",
 "upande_avocado.bulk_allocate_pallets": "upande_avocado.api.bulk_allocate_pallets.bulk_allocate_pallets",
 "upande_avocado.bulk_create_bays": "upande_avocado.api.bulk_create_bays.bulk_create_bays",
 "upande_avocado.bulk_create_crates": "upande_avocado.api.bulk_create_crates.bulk_create_crates",
 "upande_avocado.bulk_create_pallets": "upande_avocado.api.bulk_create_pallets.bulk_create_pallets",
 "upande_avocado.bulk_update_methods": "upande_avocado.api.bulk_update_methods.bulk_update_methods",
 "upande_avocado.collect_crates_bulk": "upande_avocado.api.collect_crates_bulk.collect_crates_bulk",
 "upande_avocado.complete_batch": "upande_avocado.api.complete_batch.complete_batch",
 "upande_avocado.crate_trace": "upande_avocado.api.crate_trace.crate_trace",
 "upande_avocado.create_grn_from_dns": "upande_avocado.api.create_grn_from_dns.create_grn_from_dns",
 "upande_avocado.create_invoice": "upande_avocado.api.create_invoice.create_invoice",
 "upande_avocado.create_truck_load": "upande_avocado.api.create_truck_load.create_truck_load",
 "upande_avocado.dashboard": "upande_avocado.api.dashboard.dashboard",
 "upande_avocado.dashboard_batches": "upande_avocado.api.dashboard_batches.dashboard_batches",
 "upande_avocado.dashboard_quality": "upande_avocado.api.dashboard_quality.dashboard_quality",
 "upande_avocado.dashboard_throughput": "upande_avocado.api.dashboard_throughput.dashboard_throughput",
 "upande_avocado.dashboard_today": "upande_avocado.api.dashboard_today.dashboard_today",
 "upande_avocado.dashboard_today2": "upande_avocado.api.dashboard_today2.dashboard_today2",
 "upande_avocado.dashboard_today_ops": "upande_avocado.api.dashboard_today_ops.dashboard_today_ops",
 "upande_avocado.farm_manager_report": "upande_avocado.api.farm_manager_report.farm_manager_report",
 "upande_avocado.fetch_pallets_for_allocation": "upande_avocado.api.fetch_pallets_for_allocation.fetch_pallets_for_allocation",
 "upande_avocado.finalize_truck_load": "upande_avocado.api.finalize_truck_load.finalize_truck_load",
 "upande_avocado.get_active_batch": "upande_avocado.api.get_active_batch.get_active_batch",
 "upande_avocado.get_active_lines": "upande_avocado.api.get_active_lines.get_active_lines",
 "upande_avocado.get_batch_detail": "upande_avocado.api.get_batch_detail.get_batch_detail",
 "upande_avocado.get_batch_list": "upande_avocado.api.get_batch_list.get_batch_list",
 "upande_avocado.get_batch_rejects": "upande_avocado.api.get_batch_rejects.get_batch_rejects",
 "upande_avocado.get_batch_sticker_plan": "upande_avocado.api.get_batch_sticker_plan.get_batch_sticker_plan",
 "upande_avocado.get_bays": "upande_avocado.api.get_bays.get_bays",
 "upande_avocado.get_blocks": "upande_avocado.api.get_blocks.get_blocks",
 "upande_avocado.get_cold_rooms": "upande_avocado.api.get_cold_rooms.get_cold_rooms",
 "upande_avocado.get_crate_info": "upande_avocado.api.get_crate_info.get_crate_info",
 "upande_avocado.get_dispatch_form_pallets": "upande_avocado.api.get_dispatch_form_pallets.get_dispatch_form_pallets",
 "upande_avocado.get_farms": "upande_avocado.api.get_farms.get_farms",
 "upande_avocado.get_harvest_kpis": "upande_avocado.api.get_harvest_kpis.get_harvest_kpis",
 "upande_avocado.get_harvesting_state": "upande_avocado.api.get_harvesting_state.get_harvesting_state",
 "upande_avocado.get_harvestors": "upande_avocado.api.get_harvestors.get_harvestors",
 "upande_avocado.get_inbound_vehicles": "upande_avocado.api.get_inbound_vehicles.get_inbound_vehicles",
 "upande_avocado.get_loading_plan": "upande_avocado.api.get_loading_plan.get_loading_plan",
 "upande_avocado.get_mass_balance": "upande_avocado.api.get_mass_balance.get_mass_balance",
 "upande_avocado.get_packable_batches": "upande_avocado.api.get_packable_batches.get_packable_batches",
 "upande_avocado.get_packing_context": "upande_avocado.api.get_packing_context.get_packing_context",
 "upande_avocado.get_pallet_info": "upande_avocado.api.get_pallet_info.get_pallet_info",
 "upande_avocado.get_pending_collections_by_block": "upande_avocado.api.get_pending_collections_by_block.get_pending_collections_by_block",
 "upande_avocado.get_qc_dashboard": "upande_avocado.api.get_qc_dashboard.get_qc_dashboard",
 "upande_avocado.get_quality_parameters": "upande_avocado.api.get_quality_parameters.get_quality_parameters",
 "upande_avocado.get_sections": "upande_avocado.api.get_sections.get_sections",
 "upande_avocado.get_session_info": "upande_avocado.api.get_session_info.get_session_info",
 "upande_avocado.get_size_demand": "upande_avocado.api.get_size_demand.get_size_demand",
 "upande_avocado.get_sticker_settings": "upande_avocado.api.get_sticker_settings.get_sticker_settings",
 "upande_avocado.get_team_harvest_today": "upande_avocado.api.get_team_harvest_today.get_team_harvest_today",
 "upande_avocado.get_team_leaders": "upande_avocado.api.get_team_leaders.get_team_leaders",
 "upande_avocado.get_truck_load_state": "upande_avocado.api.get_truck_load_state.get_truck_load_state",
 "upande_avocado.get_vehicles": "upande_avocado.api.get_vehicles.get_vehicles",
 "upande_avocado.harvest_to_receive": "upande_avocado.api.harvest_to_receive.harvest_to_receive",
 "upande_avocado.list_active_grns": "upande_avocado.api.list_active_grns.list_active_grns",
 "upande_avocado.list_assets_for_stickers": "upande_avocado.api.list_assets_for_stickers.list_assets_for_stickers",
 "upande_avocado.list_batches_for_stickers": "upande_avocado.api.list_batches_for_stickers.list_batches_for_stickers",
 "upande_avocado.list_draft_dispatch_forms": "upande_avocado.api.list_draft_dispatch_forms.list_draft_dispatch_forms",
 "upande_avocado.list_export_stock": "upande_avocado.api.list_export_stock.list_export_stock",
 "upande_avocado.list_non_export_stock": "upande_avocado.api.list_non_export_stock.list_non_export_stock",
 "upande_avocado.list_open_truck_loads": "upande_avocado.api.list_open_truck_loads.list_open_truck_loads",
 "upande_avocado.list_pending_delivery_notes": "upande_avocado.api.list_pending_delivery_notes.list_pending_delivery_notes",
 "upande_avocado.list_sticker_history": "upande_avocado.api.list_sticker_history.list_sticker_history",
 "upande_avocado.list_sticker_options": "upande_avocado.api.list_sticker_options.list_sticker_options",
 "upande_avocado.list_todays_records": "upande_avocado.api.list_todays_records.list_todays_records",
 "upande_avocado.lookup_crate_for_fix": "upande_avocado.api.lookup_crate_for_fix.lookup_crate_for_fix",
 "upande_avocado.mark_dn_arrived": "upande_avocado.api.mark_dn_arrived.mark_dn_arrived",
 "upande_avocado.mark_ready_for_collection": "upande_avocado.api.mark_ready_for_collection.mark_ready_for_collection",
 "upande_avocado.mint_batch_boxes": "upande_avocado.api.mint_batch_boxes.mint_batch_boxes",
 "upande_avocado.overview_v3": "upande_avocado.api.overview_v3.overview_v3",
 "upande_avocado.place_pallet_in_storage": "upande_avocado.api.place_pallet_in_storage.place_pallet_in_storage",
 "upande_avocado.post_harvest_dashboard": "upande_avocado.api.post_harvest_dashboard.post_harvest_dashboard",
 "upande_avocado.preview_next_sticker_id": "upande_avocado.api.preview_next_sticker_id.preview_next_sticker_id",
 "upande_avocado.reconcile_stickers": "upande_avocado.api.reconcile_stickers.reconcile_stickers",
 "upande_avocado.record_box_weight": "upande_avocado.api.record_box_weight.record_box_weight",
 "upande_avocado.record_crate_weight": "upande_avocado.api.record_crate_weight.record_crate_weight",
 "upande_avocado.record_packed_pallet": "upande_avocado.api.record_packed_pallet.record_packed_pallet",
 "upande_avocado.record_pallet_weight": "upande_avocado.api.record_pallet_weight.record_pallet_weight",
 "upande_avocado.record_quality_inspection": "upande_avocado.api.record_quality_inspection.record_quality_inspection",
 "upande_avocado.record_reject_weight": "upande_avocado.api.record_reject_weight.record_reject_weight",
 "upande_avocado.refresh_pallet_allocations": "upande_avocado.api.refresh_pallet_allocations.refresh_pallet_allocations",
 "upande_avocado.release_dn_crates": "upande_avocado.api.release_dn_crates.release_dn_crates",
 "upande_avocado.release_grn_crates": "upande_avocado.api.release_grn_crates.release_grn_crates",
 "upande_avocado.remove_crate_from_truck_load": "upande_avocado.api.remove_crate_from_truck_load.remove_crate_from_truck_load",
 "upande_avocado.save_sticker_run": "upande_avocado.api.save_sticker_run.save_sticker_run",
 "upande_avocado.scan_crate": "upande_avocado.api.scan_crate.scan_crate",
 "upande_avocado.scan_crate_at_intake": "upande_avocado.api.scan_crate_at_intake.scan_crate_at_intake",
 "upande_avocado.scan_crate_for_collection": "upande_avocado.api.scan_crate_for_collection.scan_crate_for_collection",
 "upande_avocado.scan_crate_for_quality": "upande_avocado.api.scan_crate_for_quality.scan_crate_for_quality",
 "upande_avocado.scan_crates_bulk": "upande_avocado.api.scan_crates_bulk.scan_crates_bulk",
 "upande_avocado.scan_pace": "upande_avocado.api.scan_pace.scan_pace",
 "upande_avocado.set_active_grn": "upande_avocado.api.set_active_grn.set_active_grn",
 "upande_avocado.submit_crate_qc": "upande_avocado.api.submit_crate_qc.submit_crate_qc",
 "upande_avocado.trace": "upande_avocado.api.trace.trace",
 "upande_avocado.update_crate_block": "upande_avocado.api.update_crate_block.update_crate_block",
 "upande_avocado.update_truck_load_target": "upande_avocado.api.update_truck_load_target.update_truck_load_target"
}

doc_events = {
 "Avocado Dispatch Form": {
  "before_insert": "upande_avocado.events.avocado_dispatch_form.auto_populate_from_pi",
  "validate": "upande_avocado.events.avocado_dispatch_form.recalculate_totals"
 },
 "Avocado Stickers": {
  "before_submit": "upande_avocado.events.avocado_stickers.mint_on_submit"
 }
}

# --- avocado stock endpoints (hand-written; keep outside the generated block above) ---
override_whitelisted_methods.update({
 "upande_avocado.complete_intake": "upande_avocado.api.complete_intake.complete_intake",
 "upande_avocado.close_grn": "upande_avocado.api.close_grn.close_grn",
 "upande_avocado.avocado_stock_health": "upande_avocado.api.avocado_stock_health.avocado_stock_health",
})

scheduler_events = {
	"hourly": ["upande_avocado.stock.grn_close.auto_close_idle"],
}

doc_events.setdefault("Avocado Dispatch Form", {}).update({
	"on_submit": "upande_avocado.stock.dispatch.on_submit",
	"on_cancel": "upande_avocado.stock.dispatch.on_cancel",
})
