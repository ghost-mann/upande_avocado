# Avocado on standard ERPNext stock documents — design

Date: 2026-12-17 · Status: draft for approval

## Why

The avocado module is about to move from v15 kaitet-group to live v16
(see the 2026-12-09 move: app on `develop`, Server Scripts ported into
`upande_avocado/api/`). Before it goes live, management wants avocado to
run on **standard ERPNext stock and sales documents** instead of the
module's own copies of them, so that avocado stock and its movement are
visible in normal ERP stock reports and sales follow the standard
Sales Order → Delivery Note → Sales Invoice chain.

What v15 shows today:

- `Avocado Sales Invoice` is unused (0 docs). Invoicing already happens on
  the standard Sales Invoice: 42 for item `Avocado` (uom Nos, `update_stock=0`),
  Halls in EUR per carton, Avoil Industries in KES 60/kg for rejects.
- `Avocado Proforma Invoice` (105) and `Avocado Consolidated Delivery Note`
  (52) are in use.
- Item `Avocado` is a stock item with **no Stock Ledger Entries at all**.
  Avocado stock never moves in ERP.
- Intake was never weighed: `Harvest Delivery Note.total_incoming_kg` is 0
  everywhere; the only Weight Records are 842 Reject rows (325 t). Packed
  pallets total 1,287 t / 264,713 cartons. All Hass, all grower Lokitela.

## Goals

1. Real avocado stock in ERP, by stage: received field fruit → packed
   cartons per pallet in cold rooms → shipped; rejects as their own stock.
2. Sales on standard documents: Sales Order (the proforma), Delivery Note,
   Sales Invoice.
3. The packhouse keeps working exactly as now — same floor screens, same
   API calls. Stock documents are created behind them.
4. Pallet-level traceability: a carton in stock can be traced to its pallet,
   HDN/GRN and block.

## Non-goals

- Re-posting v15 history as stock. History moves as records only.
- Packaging material consumption (cartons, pallet bases, stickers) — later.
- Valuing avocado stock at cost. Stock tracks quantity.
- Changing floor-screen UIs (they live outside this repo).

## Anti-goals (failure even if it "works")

- A floor action succeeds but its stock document silently fails, so ERP
  stock drifts from the floor without anyone knowing.
- Staff must key the same thing twice (floor screen + desk).
- Stock posts during a GRN that are later edited on the floor with no
  matching correction in stock.

## Decisions taken with the user (2026-12-17)

| Topic | Decision |
|---|---|
| Scope | **Full stock flow**: receipt at GRN, Repack at packing, Delivery Note at dispatch, Sales Invoice from DN |
| Packed items | **Carton items + Batch per pallet**: `Hass Avocado 4kg Carton`, `Hass Avocado 10kg Carton` (uom Carton); Batch = pallet ID carrying size, dry matter, HDN/GRN |
| Intake kg | **Weigh at intake from now on**; intake weight required before the GRN posts stock |
| Valuation | **Zero / nominal rate**: stock tracks kg/cartons; farm costs stay in expense accounts |
| History | **Records only; stock starts at zero on go-live** |
| Packaging | **Not now** |
| Build approach | **A — floor actions create the standard documents** (below) |
| Delivery Note trigger | **On submit of the Avocado Dispatch Form**; cancel form → cancel DN |
| GRN close | **Both**: supervisor "Close GRN" any time + nightly auto-close of GRNs idle 48 h |
| Packed kg > intake kg | **Allow; fix at GRN close** — packing is never blocked by stock |
| Sales Order shape | **One Sales Order per container**; on dispatch the SO qty is adjusted to what was loaded, then the DN is made |

Builder calls made in the design (user may override):

- Field fruit is batched **per GRN** (Batch = GRN number), so each GRN's
  intake, use and remainder are readable from the stock ledger.
- "Allow over-pack" is done by an automatic **top-up receipt** for the
  shortfall into the GRN's field batch just before the Repack — not by
  turning on negative stock company-wide. The top-up is reversed against
  shrinkage/gain at GRN close.
- `HDN.grn_number` stays the authoritative GRN↔HDN link (every existing
  endpoint uses it). Adding/removing an HDN after the intake receipt posts
  cancels and re-posts that receipt.
- `carton_type`: taken from the request if sent, else the pallet's stored
  value, else `default_carton_type` in settings (4kg — 1,146 of 1,150 v15
  pallets). No floor payload change is required.
- Warehouse tree is left as is (no re-parenting); `Avocado Store - KL` is
  not used by this flow.

## Approaches considered

- **A. Floor actions create the standard docs (chosen).** Existing API
  endpoints keep their contracts; after recording the floor fact they
  create and submit the matching Stock Entry / Delivery Note and link it
  back. Stock moves when the work happens; no retraining. Cost: stock
  posting failures must be handled visibly.
- B. Staff use the standard docs directly in desk; avocado docs only feed
  dashboards. Least code but double entry, and scanning no longer drives
  stock. Rejected: anti-goal.
- C. Nightly summary job posts one receipt/repack per GRN/day. Simple and
  retryable, but stock is wrong all day and pallet→entry traceability is
  lost. Rejected: breaks goal 4.

## Master data (created by a setup patch / `after_install`, idempotent)

Items (Item Group `Produce`, company Kaitet Ltd.):

| Item | UOM | Batch | Use |
|---|---|---|---|
| `Hass Avocado Field` | Kg | **yes** (batch = GRN number) | received at GRN, consumed by Repack |
| `Hass Avocado 4kg Carton` | Carton | **yes** (batch = pallet ID, no auto-naming) | packed export |
| `Hass Avocado 10kg Carton` | Carton | **yes** | packed export |
| `Hass Avocado Reject` | Kg | no | graded-out fruit, sold to Avoil |

`allow_zero_valuation_rate` is set on the stock rows we post (valuation
decision). The existing item `Avocado` stays untouched for old invoices.
Cultivar is Hass only today; a second cultivar would mean new items
(builder: keep item codes in settings, not hard-coded).

Warehouses (under `Lokitela - KL`):

| Warehouse | Holds |
|---|---|
| `Avocado Intake - KL` (new) | field kg received, not yet packed |
| `Avocado Packed - KL` (new) | pallets packed but not yet placed in a cold room |
| `Avocado Cold Room 1/2/3/A - KL` (exist) | pallets in storage |
| `Avocado Rejects - KL` (new) | reject kg |

The cold rooms already exist and Pallet Record already links them; move
them under `Lokitela - KL` if they have no parent.

`Avocado Export Settings` gains the item and warehouse fields above, so
nothing is hard-coded and a second farm/packhouse is a settings change.

## The flow, step by step

### 1. Intake (GRN) → Stock Entry, Material Receipt

- Fix the intake weighing endpoints so they work on the HDN model:
  `record_crate_weight` and `accept_estimated_batch_weight` currently write
  `Weight Record.batch_id` (field doesn't exist) and update `Harvest Batch`
  (doctype doesn't exist). Point them at `harvest_delivery_note` and update
  `Harvest Delivery Note.total_incoming_kg`. `accept_estimated_batch_weight`
  stays as the fallback (crates × avg crate kg) but marks the records as
  estimated.
- When intake weighing for a GRN is finished (new endpoint
  `complete_intake(grn)`, or automatically when every crate on the GRN has
  an Incoming weight), post **one Material Receipt per GRN**:
  `Hass Avocado Field`, batch = GRN, qty = Σ incoming kg of the GRN's HDNs
  (`HDN.grn_number = GRN`), into `Avocado Intake`, rate 0. Link: new field
  `Goods Receipt Note.intake_stock_entry`.
- Packing may not start on a GRN without its receipt (packing endpoints
  return a clear error: "Weigh intake for GRN-xxxx first").

### 2. Packing a pallet → Stock Entry, Repack

- `record_packed_pallet` (and `bulk_create_pallets` where it records
  packed pallets) creates/updates the Pallet Record as now, then posts a
  **Repack per pallet**:
  - out: `Hass Avocado Field`, batch = pallet's GRN, net_weight_kg, from
    `Avocado Intake`. If the GRN batch has less than that left, first post
    a top-up Material Receipt for the shortfall (purpose note "Over-pack
    top-up", linked on the GRN), so packing never blocks.
  - in: carton item by `carton_type`, qty = box_count, Batch = pallet ID,
    into the cold room if given, else `Avocado Packed`.
- carton item from `carton_type` (request → stored pallet value → settings default).
- Batch carries: size, carton type, HDN, GRN, packing code, pallet date,
  dry matter, SmartFresh rate (custom fields on Batch).
- Link: `Pallet Record.stock_entry`.
- **Re-recording a pallet** (the endpoint updates an existing pallet):
  cancel the old Repack and post a new one, only if qty/weight/carton
  type/cold room changed.
- A pallet may span several GRNs only if the floor already allows it
  (builder: check; today it records one `grn`/`batch_id`).

### 3. Rejects → Stock Entry, Repack

- `record_reject_weight` keeps writing Weight Records. Reject stock posts
  **one Repack per GRN when the GRN is closed** (not per weighing, which
  can be dozens of small rows): out `Hass Avocado Field` Σ reject kg from
  `Avocado Intake`, in `Hass Avocado Reject` same kg into `Avocado Rejects`.
- Link: `Goods Receipt Note.reject_stock_entry`.

### 4. GRN close → shrinkage

- What closes a GRN: a **Close GRN** action for the packhouse supervisor
  (desk button + endpoint `close_grn(grn)` for the floor app), and a
  **nightly job** that closes any GRN with no intake weighing, packing or
  reject activity for 48 h (hours in settings). Pallets or rejects for a
  closed GRN are refused with "GRN-xxxx is closed".
- On GRN close (`status` → Closed), after the rejects Repack, whatever
  field kg of that GRN remains in `Avocado Intake` is written off by a
  **Material Issue** ("Packhouse shrinkage", expense account from
  settings). If the GRN is short (packed + rejects > intake), post a
  Material Receipt for the gain instead (net of any over-pack top-ups). Both are visible on the Mass
  Balance for the GRN, which now reads intake/export/reject from stock.
- Link: `Goods Receipt Note.variance_stock_entry`.

### 5. Placing a pallet in a cold room → Material Transfer

- `place_pallet_in_storage`: if the pallet's cartons are in
  `Avocado Packed` (or another cold room), post a Material Transfer of the
  pallet's batch into the target cold room.

### 6. Proforma → Sales Order

- **One Sales Order per container.** New proformas are Sales Orders (customer = buyer, e.g. Halls) with
  the export fields that today live on `Avocado Proforma Invoice` added as
  Custom Fields (consignee, notify party, shipping line, vessel/voyage,
  booking no, ETD/ETA, container type/no, ports, EUR1, phyto, customs tariff,
  freight, insurance). Lines: carton items, qty in cartons, rate per carton,
  currency of the customer.
- The current "Proforma" print format is rebuilt on Sales Order.
- `Avocado Proforma Invoice` becomes read-only history (no new docs:
  remove create perms).

### 7. Dispatch → Delivery Note

- `Avocado Dispatch Form` stays the loading/PTI/seal checklist. It gets a
  `sales_order` link (replacing `proforma_invoice` for new forms;
  `auto_populate_from_pi` reads the Sales Order).
- `add_pallet_to_dispatch` behaves as now (pallet → Dispatched on the form).
- On **submit of the Dispatch Form** (`on_submit`; v15 staff already
  submit it, the `status` field is not used as a gate), first adjust the
  Sales Order to the loaded cartons per carton item (Update Items on the
  submitted SO), then create and submit a **Delivery Note** from it: one
  row per pallet (item by carton type, qty = cartons, batch = pallet ID,
  warehouse = pallet's cold room). Link: `Avocado Dispatch Form.delivery_note`.
- **Cancel** of the form cancels the DN (and the pallets go back to
  In Storage). Amend → resubmit makes a new DN.

### 8. Invoice

- Sales Invoice is made from the Delivery Note (standard "Make → Sales
  Invoice"), `update_stock = 0`. `create_invoice` (which writes the unused
  `Avocado Sales Invoice`) is changed to create a draft Sales Invoice from
  the dispatch form's DN, or removed if no floor screen calls it
  (builder: check callers).
- Rejects to Avoil: a plain Delivery Note in desk from `Avocado Rejects`,
  then Sales Invoice. No floor change.

### 9. Consolidated Delivery Note

- `create_grn_from_dns` keeps grouping several field DNs into one GRN, but
  the grouping is kept on the GRN itself (child table of HDNs on GRN)
  instead of a separate `Avocado Consolidated Delivery Note`. The old
  doctype becomes read-only history. (It's an intake grouping, not a stock
  document, so there's no standard equivalent — it just stops being a
  "delivery note".)

### Retired doctypes (kept read-only for v15 history)

`Avocado Sales Invoice`, `Avocado Proforma Invoice` (+ item),
`Avocado Consolidated Delivery Note` (+ item).

## Failure handling (anti-goal 1)

- Stock posting happens **in the same transaction** as the floor write.
  If the Stock Entry fails (e.g. insufficient field stock, closed period),
  the floor action fails with the ERP error in plain words, and nothing is
  half-saved. The floor app already shows `message.error`.
- Exception: dispatch sealing — if the DN fails, the form does not move to
  Sealed.
- A "Stock health" panel on the post-harvest dashboard lists GRNs without
  intake receipt, pallets without stock entry, sealed forms without DN.

## Reports and dashboards

- `post_harvest_dashboard`, `list_export_stock`, `list_non_export_stock`,
  `get_mass_balance` keep their outputs, but kg/cartons come from the
  stock ledger where a stock doc exists (fall back to the records for
  pre-go-live history). `get_mass_balance` also stops reading `Harvest
  Batch` (doesn't exist) and reads HDN/GRN; `complete_batch` likewise is
  repointed at HDN/GRN and calls `close_grn` when it completes the last
  HDN of a GRN.
- The dashboard's existing Sales Invoice queries (`item_code = 'Avocado'`)
  also include the new carton/reject items.

## Go-live (part of the 12-09 move plan)

1. Deploy app; patch creates items, warehouses, settings, custom fields.
2. Load v15 records with `load.py` as rehearsed (no stock posted).
3. Mark every v15 pallet `Dispatched`/historic so no stock doc is expected
   for it. If cartons are physically in cold rooms on go-live day, the
   user's choice was **no opening stock**; those pallets are sold through
   the old path (manual).
   *(Builder: confirm on the day whether any are left; if so, raise it.)*
4. Open GRNs at cut-over (60 Active on v15) are marked Closed as history
   during the load — no stock posts for them.
5. The 58 v15 dispatch forms load as history; their submit must not fire
   the new DN hook (loader bulk-inserts, so no hooks run — keep it so).

## Left to the builder

- Exact Custom Field list on Sales Order (copy from Avocado Proforma
  Invoice fields actually filled on v15).
- Where the floor app calls each endpoint (endpoints must keep their
  request/response shapes; added response keys are fine).
- Tests: per step, in rollback, on kaitet.local, as the packhouse user
  (not Administrator).

## Go-live checklist (added after the build, 2026-12-17)

Found while building and testing against live v16 (read-only checks):

1. **Avocado Stock Settings** — after deploy + migrate, set:
   - `go_live_date` (stock posting, health panel and auto-close only apply from this date;
     auto-close does nothing until it is set),
   - `cogs_account` — live Kaitet Ltd. has **no default expense account**; Delivery Notes are
     refused until this is chosen (zero-valued, so it posts nothing, but ERPNext requires it),
   - check `cost_center` and `shrinkage_account` (live company has no default cost centre or
     stock adjustment account; setup picks `Avocado Packhouse - KL` / `Stock Adjustment - KL`
     when they exist),
   - warehouses: setup reuses live's `Avocado Packhouse Receiving` (intake), `Avocado Packhouse
     Grading` (packed, no cold room yet), `Avocado Packhouse Non Export` (rejects). Change if wrong.
2. **Existing "Hass Avocado" stock on live** — one Stock Entry (MAT-STE-2026-100217022,
   2026-08-06) received 994,266 kg of item `Hass Avocado` into `General Store Avocado Packhouse - KL`;
   48 Delivery Notes (Aug 6–30) took out 121,954 kg. About 872 t still shows in stock. The new flow
   does not touch it; decide whether to write it off or keep using that item for local sales.
3. **Warehouse tree slowness** (kaitet.local; check live) — `Lokitela/Endebess/Saboti - KL` sit
   under a Karen Roses parent with no account, which makes ERPNext rebuild the whole warehouse
   tree (~8 s) on every Kaitet Ltd. stock posting. Setting an account on those three warehouses
   (or moving them under a KL root) stops it.
4. Who submits Dispatch Forms on v15: Accounts Users (koskey@, ewachira@). Stock posting runs with
   system rights (the floor/accounts user is written in each entry's remarks), so no stock roles
   need to be given to packhouse staff.
5. Sales Orders for avocado: set `Sales Order Type = Avocados`, Business Unit `Lokitela Orchards`,
   one SO per container with a price line per carton type (4 kg, 10 kg); print with
   "Avocado Proforma (Sales Order)".
