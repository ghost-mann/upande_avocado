# Avocado on standard ERPNext stock documents — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the avocado floor endpoints post standard ERPNext Stock Entries / Sales Order / Delivery Note so avocado stock is real in ERP, without changing floor request/response shapes.

**Architecture:** A new `upande_avocado/stock/` package holds all posting logic as plain functions (testable without HTTP). Existing endpoints in `upande_avocado/api/` stay thin: they keep their contracts and call `stock.*` after writing the floor record, in the same transaction. Stock Entries are tagged with custom fields (`avocado_grn`, `avocado_pallet`, `avocado_purpose`) so every lookup is a query, not a stored link list.

**Tech Stack:** Frappe/ERPNext v16 (16.27 on kaitet.local), Python, `IntegrationTestCase` tests run with `bench --site kaitet.local run-tests`.

**Spec:** `docs/superpowers/specs/2026-12-17-avocado-standard-stock-docs-design.md`

## Global Constraints

- Company `Kaitet Ltd.` (abbr `KL`); all warehouses suffixed ` - KL`.
- Items: `Hass Avocado Field` (Kg, batch per GRN), `Hass Avocado 4kg Carton` / `Hass Avocado 10kg Carton` (UOM `Carton`, batch = pallet ID), `Hass Avocado Reject` (Kg). Item Group `Produce`. Old item `Avocado` untouched.
- Warehouses: `Avocado Intake - KL`, `Avocado Packed - KL`, `Avocado Rejects - KL` (new, parent `Lokitela - KL`); cold rooms `Avocado Cold Room 1/2/3/A - KL` exist. No re-parenting of existing warehouses.
- Every stock row: `allow_zero_valuation_rate = 1`, `basic_rate = 0`, `use_serial_batch_fields = 1` (row-level; don't touch global Stock Settings; `allow_negative_stock` stays 0).
- Item codes, warehouses, default carton type (`4kg`), auto-close idle hours (`48`) and shrinkage account live in a new Single **Avocado Stock Settings**; code reads them via `get_settings()`, never hard-codes.
- Endpoint request/response shapes unchanged; new response keys allowed.
- Posting failures roll back the floor write and return `{"error": <plain message>}` (existing endpoint pattern).
- v15 history loads as records only; bulk-insert loader fires no hooks.
- Commits: author ghost-mann, no Claude co-author line (repo rule).

## Review Focus

1. Re-recording the same pallet (floor re-sends `record_packed_pallet`) must not double the stock — cancel+repost only when qty/weight/carton/cold room changed; identical re-send is a no-op. → Task 3 test `test_rerecord_pallet_idempotent`.
2. Pallet packed for a GRN that is Closed or has no intake receipt → refused with a plain message, nothing written. → Task 3 `test_pack_refused_without_intake` / `test_pack_refused_on_closed_grn`.
3. Over-pack (pallet kg > GRN field kg left) → top-up receipt then Repack, and the close nets top-ups into gain/shrinkage. → Task 3 `test_overpack_tops_up`, Task 4 `test_close_nets_topups`.
4. Cancelling a submitted Dispatch Form cancels its DN and returns pallets to `In Storage`; a form with a pallet not in stock fails submit with the pallet named. → Task 6 `test_cancel_form_cancels_dn`, `test_submit_fails_for_unstocked_pallet`.
5. Pre-go-live pallets (no `stock_entry`) on a new dispatch form → refused at submit ("historic pallet, not in ERP stock"). → Task 6 `test_historic_pallet_refused`.

---

## File structure

| File | Responsibility |
|---|---|
| `upande_avocado/upande_avocado/doctype/avocado_stock_settings/` (new Single) | settings |
| `upande_avocado/stock/__init__.py` | — |
| `upande_avocado/stock/settings.py` | `get_settings()` |
| `upande_avocado/stock/setup.py` | idempotent master data + custom fields |
| `upande_avocado/stock/entries.py` | low-level `make_entry(...)`, `cancel_entries(filters)` |
| `upande_avocado/stock/intake.py` | intake receipt, GRN field balance |
| `upande_avocado/stock/packing.py` | pallet repack, top-up, cold-room transfer |
| `upande_avocado/stock/grn_close.py` | close GRN (rejects, shrinkage/gain), nightly auto-close |
| `upande_avocado/stock/dispatch.py` | Dispatch Form submit/cancel → SO adjust + DN |
| `upande_avocado/stock/health.py` | stock-health lists for the dashboard |
| `upande_avocado/stock/tests/test_*.py` | tests per module |
| `upande_avocado/patches/v1_0/avocado_stock_setup.py` + `patches.txt` | run setup on migrate |
| `upande_avocado/hooks.py` | after_install, doc_events, scheduler, new whitelisted paths |
| existing `api/*.py`, `events/avocado_dispatch_form.py` | thin calls into `stock.*` |

---

### Task 1: Settings + master data

**Files:** Create Single doctype `Avocado Stock Settings` (module Upande Avocado); create `stock/settings.py`, `stock/setup.py`, `patches/v1_0/avocado_stock_setup.py`; modify `hooks.py` (`after_install = "upande_avocado.stock.setup.ensure_setup"`), `patches.txt` (`[post_model_sync]` line); test `stock/tests/test_setup.py`.

**Interfaces — Produces:**
- `get_settings() -> frappe._dict` with keys `company, field_item, carton_items` (dict `{"4kg": code, "10kg": code}`), `reject_item, intake_warehouse, packed_warehouse, reject_warehouse, default_carton_type, auto_close_idle_hours, shrinkage_account`.
- `ensure_setup() -> None` (idempotent): UOM `Carton`; 4 items (carton items `has_batch_no=1`, `create_new_batch=0`; field item `has_batch_no=1`); 3 warehouses; Custom Fields: Stock Entry `avocado_grn` (Link Goods Receipt Note), `avocado_pallet` (Link Pallet Record), `avocado_purpose` (Select: Intake, Over-pack top-up, Pack, Rejects, Shrinkage, Gain, Cold room move); Batch `avocado_pallet`, `avocado_grn`, `avocado_size`, `avocado_carton_type`, `avocado_dm_pct`; Sales Order export fields (see Task 6); Pallet Record `stock_entry` (Link Stock Entry, read-only); Avocado Dispatch Form `sales_order` (Link Sales Order), `delivery_note` (Link Delivery Note, read-only, allow_on_submit); Goods Receipt Note `closed_at` (Datetime). Settings defaults filled if blank (shrinkage account = company `stock_adjustment_account`).

- [ ] Step 1: test `test_ensure_setup_idempotent`: call `ensure_setup()` twice; assert the 4 items exist with UOMs Kg/Carton/Carton/Kg, carton + field items `has_batch_no == 1`, 3 warehouses exist with company `Kaitet Ltd.`, `frappe.get_meta("Stock Entry").has_field("avocado_purpose")`, `get_settings().carton_items["4kg"] == "Hass Avocado 4kg Carton"`, `get_settings().auto_close_idle_hours == 48`.
- [ ] Step 2: run `bench --site kaitet.local run-tests --module upande_avocado.stock.tests.test_setup` → FAIL (import error).
- [ ] Step 3: implement doctype, `settings.py`, `setup.py`, patch, hooks.
- [ ] Step 4: `bench --site kaitet.local migrate` then rerun test → PASS.
- [ ] Step 5: commit "Avocado stock settings and master data".

### Task 2: Entry helper + intake receipt (and fixed intake weighing)

**Files:** Create `stock/entries.py`, `stock/intake.py`; modify `api/record_crate_weight.py`, `api/accept_estimated_batch_weight.py` (use `harvest_delivery_note` not `batch_id`; update `Harvest Delivery Note.total_incoming_kg`, not `Harvest Batch`), new `api/complete_intake.py`; hooks `override_whitelisted_methods["upande_avocado.complete_intake"]`; test `stock/tests/test_intake.py`.

**Interfaces — Produces:**
- `make_entry(purpose: str, rows: list[dict], *, grn=None, pallet=None, avocado_purpose: str, posting=None) -> str` — builds, inserts, submits a Stock Entry; rows use keys `item_code, qty, s_warehouse, t_warehouse, batch_no, is_finished_item`; applies Global Constraints row flags; returns name.
- `cancel_entries(**filters) -> list[str]` — cancels submitted Stock Entries matching `avocado_*` filters, newest first.
- `ensure_field_batch(grn: str) -> str` — Batch named `grn` for the field item.
- `grn_hdns(grn: str) -> list[str]` — HDN names where `grn_number = grn`.
- `intake_kg(grn) -> float` — Σ `Weight Record.weight_kg` where record_type Incoming and HDN in `grn_hdns(grn)`.
- `post_intake_receipt(grn: str) -> str` — Material Receipt of `intake_kg` into intake warehouse, batch = GRN, purpose `Intake`. Raises `frappe.ValidationError("No intake weights recorded for GRN-x")` when 0. If a receipt exists with a different qty, cancels and reposts; same qty → returns existing.
- `field_balance(grn) -> float` — batch qty of GRN batch in intake warehouse (from Stock Ledger).
- `has_intake(grn) -> bool`.

- [ ] Step 1: tests (fixtures: helper `make_grn_with_hdns(kg_per_crate list)` in `stock/tests/utils.py` creating HDN + GRN + Incoming Weight Records): `test_receipt_posts_intake_kg` (3 crates 18,19,20 → entry qty 57, `field_balance == 57`), `test_receipt_requires_weights` (raises), `test_receipt_reposts_on_change` (add a crate 10 → new entry qty 67, old cancelled, balance 67), `test_crate_weight_endpoint_writes_hdn` (call `record_crate_weight` with `frappe.local.form_dict` set — endpoints fall back to form_dict; assert HDN `total_incoming_kg` updated).
- [ ] Step 2: run → FAIL.
- [ ] Step 3: implement; endpoints that read only `frappe.request.get_json()` get the shared `_payload()` fallback (`request json` → `form_dict`) so tests and the floor both work.
- [ ] Step 4: run → PASS.
- [ ] Step 5: commit "Post avocado intake receipts; fix intake weighing on HDN".

### Task 3: Pallet repack, over-pack top-up, cold-room transfer

**Files:** Create `stock/packing.py`; modify `api/record_packed_pallet.py`, `api/place_pallet_in_storage.py`, `api/record_reject_weight.py` (refuse closed GRN); test `stock/tests/test_packing.py`.

**Interfaces — Consumes:** Task 2 helpers. **Produces:**
- `carton_item(pallet_doc) -> str` — `carton_type` (normalised `4kg`/`10kg`) → stored → `default_carton_type`.
- `post_pallet(pallet_name: str) -> str | None` — guards (GRN exists, not Closed, `has_intake`), ensures carton Batch named `pallet_id` with Batch fields, top-up if `field_balance(grn) < net_weight_kg` (Material Receipt, purpose `Over-pack top-up`, qty = shortfall), Repack (out field kg/GRN batch from intake; in cartons/pallet batch into `cold_room or packed_warehouse`, purpose `Pack`), sets `Pallet Record.stock_entry`. Re-post: if existing Pack entry matches (qty, kg, item, target wh) → return it; else cancel Pack (+ its top-up) and repost.
- `move_pallet(pallet_name: str, cold_room: str) -> str | None` — Material Transfer of the pallet batch from its current warehouse (from SLE) to `cold_room`; no-op if already there or pallet has no `stock_entry`.
- `assert_grn_open(grn)` — raises "GRN-x is closed".

- [ ] Step 1: tests: `test_pack_moves_kg_to_cartons` (intake 1000; pallet 264 cartons/ 990 kg, cold room 1 → field balance 10, carton batch qty 264 in cold room 1), `test_overpack_tops_up` (intake 500, pallet 520 kg → top-up 20, balance 0), `test_rerecord_pallet_idempotent` (post twice same data → one submitted Pack entry; change box_count → old cancelled, new qty), `test_pack_refused_without_intake`, `test_pack_refused_on_closed_grn`, `test_move_pallet` (packed with no cold room → in Packed; move → in Cold Room 2, Packed 0), `test_default_carton_type` (blank carton_type → 4kg item).
- [ ] Step 2: run → FAIL.  Step 3: implement + wire endpoints (record_packed_pallet: after floor write call `post_pallet`; place_pallet_in_storage: call `move_pallet`).  Step 4: PASS.  Step 5: commit "Post avocado pallet repacks and cold-room moves".

### Task 4: GRN close (rejects, shrinkage/gain), supervisor close, nightly auto-close

**Files:** Create `stock/grn_close.py`, `api/close_grn.py`; modify `api/complete_batch.py` (repoint from Harvest Batch to HDN; when last HDN of a GRN completes → `close_grn`), `api/get_mass_balance.py` (HDN/GRN + stock), hooks (whitelist `upande_avocado.close_grn`, `scheduler_events["hourly"] = ["upande_avocado.stock.grn_close.auto_close_idle"]`), `goods_receipt_note.js` (button "Close GRN" when Active, System Manager / Packhouse roles); test `stock/tests/test_grn_close.py`.

**Interfaces — Produces:**
- `reject_kg(grn) -> float` (Σ Reject Weight Records of `grn_hdns`, also rows with `grn_number = grn`).
- `close_grn(grn: str) -> dict` → `{"grn", "rejects_entry", "variance_entry", "variance_kg"}`: Repack field→reject kg (purpose `Rejects`) capped at… no cap: if field balance < reject kg, top-up first (purpose `Over-pack top-up`); then remaining field balance > 0 → Material Issue purpose `Shrinkage` to `shrinkage_account`; status Closed, `closed_at` now. Gain is represented by the top-ups; `variance_kg = -(remaining)` or `+Σ topups`. Idempotent: closed GRN → returns stored result without posting.
- `auto_close_idle() -> list[str]` — Active GRNs with `has_intake` whose last activity (max of Weight Record `recorded_at`, Pallet Record `packed_at`, GRN `received_at`) is older than `auto_close_idle_hours`.

- [ ] Step 1: tests: `test_close_posts_rejects_and_shrinkage` (intake 1000, pallet 900, rejects 80 → reject item 80 in Rejects wh, shrinkage issue 20, field balance 0), `test_close_nets_topups` (intake 500, pallet 520, rejects 10 → topups 20+10, no shrinkage, variance_kg +30), `test_close_idempotent`, `test_auto_close_idle` (activity 49 h ago closed; 1 h ago untouched — set timestamps via `frappe.db.set_value`).
- [ ] Steps 2–5 as above; commit "Close avocado GRNs: rejects, shrinkage, auto-close".

### Task 5: (folded) — retired doctypes

**Files:** modify DocPerm `create` → 0 for `Avocado Sales Invoice`, `Avocado Proforma Invoice`, `Avocado Consolidated Delivery Note` JSON; `api/create_grn_from_dns.py` stops creating Consolidated DN (groups via `HDN.grn_number`, as already set); `api/create_invoice.py` → draft standard Sales Invoice from a dispatch form's DN (`make_sales_invoice`) when `dispatch_form` given, else error "Use the dispatch form's Delivery Note". Test in `stock/tests/test_dispatch.py` (Task 6) `test_create_invoice_from_dn`.
- Commit together with Task 6.

### Task 6: Proforma = Sales Order; Dispatch Form submit → SO adjust + DN

**Files:** Create `stock/dispatch.py`; modify `events/avocado_dispatch_form.py` (`auto_populate_from_pi` reads `sales_order` when set, else legacy PI), hooks doc_events `Avocado Dispatch Form: on_submit → stock.dispatch.on_submit, on_cancel → stock.dispatch.on_cancel`; Sales Order custom fields in `setup.py` (prefix `avocado_`: consignee Link Avocado Consignee, notify_name, notify_address, shipping_line, ship_name, voyage_no, booking_no, etd_msa, eta_pod, container_type, container_no, place_of_receipt, port_of_loading, port_of_entry, eur1_no, phytosanitary_no, customs_tariff_no, freight_value, insurance_cost — copied from Avocado Proforma Invoice fieldtypes); new Print Format `Avocado Proforma (Sales Order)` ported from `Avocado Proforma Invoice Print` (config dump) with field renames; test `stock/tests/test_dispatch.py`.

**Interfaces — Produces:**
- `on_submit(doc, method=None)`: require `doc.sales_order` (submitted, not closed); every pallet row's Pallet Record must have `stock_entry` (else "Pallet X is historic, not in ERP stock") and its batch qty in stock; group cartons by carton item; `update_child_qty_rate("Sales Order", json(items), so)` setting qty per item to loaded cartons (add rows for missing items at the SO's existing rate for that item, else 0); `make_delivery_note(so)` → replace items with one row per pallet (item, qty cartons, batch_no pallet_id, warehouse = pallet's current warehouse, `use_serial_batch_fields=1`, `so_detail` mapped by item) → submit; `db_set("delivery_note", dn)`; pallets → `Dispatched`.
- `on_cancel(doc, method=None)`: cancel DN; pallets → `In Storage`.

- [ ] Step 1: tests: `test_submit_makes_dn_and_adjusts_so` (SO 100 cartons 4kg @7 EUR-or-company-currency; 2 pallets 60+50 → SO qty 110, DN 2 rows batches = pallet ids, carton stock 0), `test_cancel_form_cancels_dn`, `test_submit_fails_for_unstocked_pallet`, `test_historic_pallet_refused`, `test_create_invoice_from_dn` (draft SI from the DN, qty 110).
- [ ] Steps 2–5; commit "Dispatch forms post Delivery Notes from Sales Orders; retire custom sales docs".

### Task 7: Dashboard + stock health

**Files:** Create `stock/health.py`, `api/avocado_stock_health.py` (whitelisted `upande_avocado.avocado_stock_health`); modify `api/post_harvest_dashboard.py` (Sales Invoice filters `item_code IN ('Avocado', <carton items>, <reject item>)` via settings); test `stock/tests/test_health.py`.

**Interfaces — Produces:** `stock_health() -> dict` with lists `grns_without_intake` (Active GRN, weights exist, no Intake entry), `pallets_without_entry` (packed after `go_live_date` setting, no `stock_entry`), `forms_without_dn` (submitted after go-live, no DN), each row `{name, since}`. Add `go_live_date` (Date) to settings in Task 1 file set.

- [ ] Step 1: test `test_health_lists_missing` (one GRN with weights but no receipt appears; after `post_intake_receipt` it's gone).
- [ ] Steps 2–5; commit "Avocado stock health and dashboard sales items".

### Task 8: End-to-end check as the packhouse user + loader

- [ ] Run full suite `bench --site kaitet.local run-tests --app upande_avocado` → all PASS.
- [ ] On kaitet.local (rollback-safe copy of data; delete created docs after), via HTTP as a non-Administrator user with the avocado packhouse role: crate weights → `complete_intake` → `record_packed_pallet` ×2 → `place_pallet_in_storage` → rejects → `close_grn` → SO → Dispatch Form submit → `create_invoice`. Check Stock Balance report shows expected quantities at each step.
- [ ] `backups/avocado-v15-2026-12-09/load.py`: after load, set v15 GRNs `status=Closed` (history) — verify loader still inserts with no hooks (no Stock Entries created: count before = after).
- [ ] Update spec "Go-live" with anything learned; commit.
