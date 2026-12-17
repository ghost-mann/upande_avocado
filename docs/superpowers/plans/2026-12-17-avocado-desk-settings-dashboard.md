# Avocado desk, settings and dashboard — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give avocado an animated desk tile, a shipped workspace + sidebar, one "Avocado Post Harvest Settings" doctype that drives every list now hard-coded, and one Upande-theme dashboard that replaces the 12 v15 web pages.

**Architecture:** `stock/settings.py:get_settings()` becomes the single reader of the new Single and its child tables. `settings_seed.ensure_settings()` fills it on install/migrate from the old singles and from v15 data on the site. `desk.py` makes the tile (pattern: upande_coffee_production/desk.py). The dashboard is a `www` page calling the existing APIs; the sticker tools from the v15 overview page move to their own `www` page.

**Tech Stack:** Frappe/ERPNext v16, plain HTML/CSS/JS www pages, pure-CSS SVG animation.

**Spec:** `docs/superpowers/specs/2026-12-17-avocado-desk-settings-dashboard-design.md`

## Global Constraints
- Local branch `standard-stock-docs` only; commits by ghost-mann, no Claude co-author; no push; no live writes.
- Floor endpoint request/response shapes unchanged.
- Settings seeding never overwrites a filled value; changing settings never rewrites history.
- Upande theme tokens copied from `upande_coffee_production/www/coffee-nursery.html` (`--bg #f4f3ef`, `--surface #fafaf6`, `--ink #0a0a0a`, Poppins / DM Sans / JetBrains Mono).
- SVG logo: well-formed XML, no `--` inside comments, no script, honours `prefers-reduced-motion`.
- Tests: `bench --site kaitet.local run-tests --module <module>`; full: `--app upande_avocado`.

## Review Focus
1. A site where the old singles are empty (live before load.py) still migrates; settings get defaults and seed again after load.py.
2. Pallet sizes in the data are dirty ("12, 16, 18", "24+"): only clean sizes are seeded; the APIs must still count pallets whose size equals a configured size.
3. A carton type added in settings with no Item must be refused at save, not at packing.
4. Desk tile appears for a user with a saved Desktop Layout and does not duplicate on a second migrate.
5. The dashboard for a user without avocado roles: redirect/deny, no data.

---

### Task 1: Avocado Post Harvest Settings + get_settings + seeding

**Files:**
- Create doctypes (module Upande Avocado): `avocado_post_harvest_settings` (Single), child `avocado_carton_type`, `avocado_count_size`, `avocado_cold_room_setting`, `avocado_block_planting_year`, `avocado_posting_role`.
- Create: `upande_avocado/stock/settings_seed.py`; Modify: `stock/settings.py`, `stock/setup.py`, `stock/packing.py`, `stock/elevate.py`, `stock/proforma_sales_order.html`, `api/accept_estimated_batch_weight.py`, `api/get_sticker_settings.py`, `api/mint_batch_boxes.py`, `api/get_batch_sticker_plan.py`, `serverscripts/mint_batch_box_stickers.py`, `hooks.py`, `patches.txt` + patch.
- Remove doctypes `avocado_stock_settings`, `sticker_calculation_settings` (patch deletes their DocType records after copying). Keep `Avocado Export Settings` as retired (create 0) — Proforma Invoice history links to it.
- Test: `stock/tests/test_settings.py`; update every test that sets `Avocado Stock Settings`.

**Interfaces — Produces:** `get_settings()` → `_dict` with all old keys plus `carton_types: list[{code, kg, item, default}]`, `carton_items: {code: item}`, `sizes: list[{size, label}]`, `cold_rooms: list[{warehouse, label, capacity}]`, `planting_years: list[{prefix, from_block_no, year}]`, `posting_roles: set[str]`, `prefixes: {crate, pallet, bay: (prefix, pad)}`, `avg_crate_weight_kg`, `reject_pct`, `box_sizes: list[row]`, `export: _dict`, `farm`, `business_unit`, `refresh_seconds`, `daily_crate_target`, `daily_kg_target`, `cold_room_warn_pct`. `ensure_settings()` idempotent.

Settings tabs/fields: Company & farm (company, farm, business_unit, go_live_date) · Stock & accounts (field_item, reject_item, intake/packed/reject warehouses, cost_center, shrinkage_account, cogs_account, auto_close_idle_hours) · Cartons & sizes (carton_types, count_sizes) · Cold rooms & harvest (cold_rooms, planting_years) · Stickers (avg_crate_weight_kg, reject_pct, box_sizes [Sticker Box Allocation], crate/pallet/bay prefix + pad) · Export papers (all Avocado Export Settings fields) · Access (posting_roles) · Dashboard (refresh_seconds 60, daily_crate_target, daily_kg_target, cold_room_warn_pct 85).

Seeding (each only when empty): old singles' values read straight from `tabSingles` (Avocado Stock Settings, Sticker Calculation Settings) and box rows from `tabSticker Box Allocation` parent 'Sticker Calculation Settings'; export fields from the first Avocado Export Settings record; carton types from the old 4kg/10kg items (kg 4 / 10, default from old default) else from distinct Pallet Record carton_type; sizes = distinct Pallet Record sizes matching `^\d+$`, sorted numerically, label `"<n>s"`; cold rooms = distinct Pallet Record/Bay cold rooms + warehouses with warehouse_type 'Cold Room' named like '%Avocado%'; planting years = the rules now in avocado_overview.py (BLOCK→2018; BONDENI/WESA/KINYORO→2022; AIRSTRIP→2024; DAIRY 0→2023, 5→2024; MIMA 0→2023, 9→2024; MLIMA/MUHAMMED→2023); posting roles = current POSTING_ROLES; prefixes CR/5, PAL/5, BAY/4.

- [ ] Step 1: Write `test_settings.py`: `test_seed_copies_old_singles` (insert tabSingles rows for old doctype, run ensure_settings on a cleared settings doc, assert cogs/carton items copied); `test_seed_sizes_clean_only` (pallets sized "20", "12, 16", "24+" → sizes contain "20" only from those); `test_seed_never_overwrites` (set cogs X, ensure_settings, still X); `test_carton_type_needs_item` (save with row lacking item → ValidationError); `test_get_settings_shape` (carton_items maps codes to items, posting_roles is a set incl. "Loading Clerk").
- [ ] Step 2: Run, expect FAIL (no doctype).
- [ ] Step 3: Implement doctypes, `settings_seed.py`, new `get_settings()`, switch every reader listed above; `packing.carton_item` uses `carton_items`/default row; `elevate` reads `get_settings().posting_roles`; proforma reads export fields from the single; hooks after_install/after_migrate add `settings_seed.ensure_settings` before `setup.ensure_setup`; patch `v1_0/avocado_settings_merge.py` runs ensure_settings then deletes the two old DocTypes.
- [ ] Step 4: Run test_settings + full app suite; expect all pass.
- [ ] Step 5: Commit "One Avocado Post Harvest Settings drives avocado lists".

### Task 2: Hard-coded lists read the settings

**Files:** Modify `api/get_size_demand.py`, `api/dashboard.py` (sizes + cold rooms), `api/get_packing_context.py`, `api/avocado_overview.py` (planting year), `api/preview_next_sticker_id.py` (prefix/pad). Test: `stock/tests/test_dynamic_lists.py`.

- [ ] Step 1: Tests: `test_size_demand_uses_settings` (settings sizes ["20"], pallet size "20" Closed 100 kg → result `[{"size":"20", "label":"20s", "available_kg":100, ...}]`); `test_sticker_prefix_from_settings` (pallet prefix "PX", pad 3 → next id "PX-001" on empty table); `test_planting_year_from_settings` (rule DAIRY from 5 → 2024: block "DAIRY BLK 6" → 2024, "DAIRY BLK 2" → 2023 via helper `planting_year(block_name, rules)` in `api/avocado_overview.py`).
- [ ] Step 2: Run, expect FAIL.
- [ ] Step 3: Implement; response keeps old keys, adds `label`.
- [ ] Step 4: Run tests, expect PASS.
- [ ] Step 5: Commit "Avocado sizes, cold rooms, sticker prefixes and planting years come from settings".

### Task 3: Desk tile, workspace, sidebar

**Files:** Create `public/images/upande-avocado-logo.svg`, `upande_avocado/desk.py`, `upande_avocado/upande_avocado/workspace/avocado_post_harvest/avocado_post_harvest.json`, `upande_avocado/workspace_sidebar/avocado_post_harvest.json`, patch `v1_0/remove_v15_avocado_workspace.py` (deletes Workspace "Avocado Harvest & Post Harvest" + Custom HTML Block "Avocado Harvest & Packhouse"). Modify hooks (after_migrate `upande_avocado.desk.ensure_desktop_icon`, `app_logo_url`, `add_to_apps_screen`). Test: `stock/tests/test_desk.py`.

- [ ] Step 1: Tests: `test_logo_is_xml` (ElementTree parses, has `<style>`, contains `prefers-reduced-motion`, no `--` in comments); `test_icon_created_once` (ensure twice → one Desktop Icon label "Avocado", link `/app/avocado-post-harvest`); `test_icon_in_saved_layout` (a Desktop Layout for a test user without it → after ensure contains "Avocado"); `test_sidebar_links_resolve` (every DocType link in the sidebar JSON exists; every Workspace link exists).
- [ ] Step 2: Run, expect FAIL.
- [ ] Step 3: Implement, copying coffee_production/desk.py's flow (create icon, add to saved layouts, hide auto sidebar icon duplicate, clear caches). Animation ~3 s: branch + falling fruit, split showing seed, halves fold into carton, Upande arrow badge rises and rests.
- [ ] Step 4: `bench --site kaitet.local migrate`, run test_desk; expect PASS; tile visible at /desk.
- [ ] Step 5: Commit "Avocado desk tile, workspace and sidebar".

### Task 4: Dashboard /avocado-post-harvest (Upande theme)

**Files:** Create `www/avocado-post-harvest.html`, `www/avocado_post_harvest.py` (login + role gate: System Manager or any posting role or avocado role; `no_cache = 1`), `api/avocado_stock_by_stage.py` (stock qty per avocado item × warehouse from Bin, plus open GRN field balances), whitelisted as `upande_avocado.avocado_stock_by_stage`. Test: `stock/tests/test_dashboard_page.py`.

Tabs → data: Today (`upande_avocado.dashboard_today_ops`), Harvest (`post_harvest_dashboard` tab harvesting + `get_harvest_kpis`), Intake (`post_harvest_dashboard` tabs receiving, delivery_notes + `dashboard_batches`), Packing (`avocado.dashboard` sizes/lines + `get_size_demand`), Cold rooms (`avocado.dashboard` cold rooms with settings capacity/warn %), Dispatch (`post_harvest_dashboard` tabs dispatch, proforma, pallet_allocation), Quality (`dashboard_quality`), Throughput (`dashboard_throughput`), Stock (`avocado_stock_by_stage` + `avocado_stock_health`). Filters farm / from / to passed to the APIs that take them; auto-refresh from settings.

- [ ] Step 1: Tests: `test_page_requires_login` (Guest → redirect/PermissionError), `test_page_renders_for_manager` (render context ok, contains every tab id), `test_stock_by_stage_shape` (after a packed pallet: rows for intake and packed/cold-room with qty), `test_every_tab_api_runs` (call each API listed above as Administrator; no `error` key, no 500).
- [ ] Step 2: Run, expect FAIL.
- [ ] Step 3: Implement page + API.
- [ ] Step 4: Run tests; open http://localhost:8031/avocado-post-harvest and check each tab draws.
- [ ] Step 5: Commit "Avocado post-harvest dashboard in the Upande theme".

### Task 5: Sticker tools page, retire v15 pages

**Files:** Create `www/avocado-stickers.html` + `.py` (the v15 `avocado-overview-main` sticker section, ported verbatim in behaviour, Upande theme shell), patch `v1_0/retire_v15_avocado_web_pages.py` (deletes the 12 Web Page records by route), Modify `backups/avocado-v15-2026-12-09/load.py` CONFIG_ORDER to drop Web Page, Custom HTML Block, Workspace. Add sidebar link "Stickers". Test: add to `test_dashboard_page.py`: `test_v15_pages_removed`, `test_stickers_page_renders`.

- [ ] Step 1: Write tests. - [ ] Step 2: Run, FAIL. - [ ] Step 3: Implement. - [ ] Step 4: Run tests + full suite. - [ ] Step 5: Commit "Sticker tools page; retire v15 avocado web pages".
