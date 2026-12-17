# Avocado: desk tile, workspace, one settings doctype, Upande-theme dashboard

Date: 2026-12-17 · Branch: `standard-stock-docs` (local, not pushed) · Test site: kaitet.local

## Why

Avocado is going live on v16 as its own module. Today it arrives from v15 as loose data:
a workspace with no module, tile or sidebar; 12 separate dashboard web pages stored in the
database; three settings doctypes; and lists (count sizes, carton types, sticker prefixes,
farm sections, posting roles) written into the code. The user wants it to look and behave
like the other Upande modules (coffee) and to be driven by settings filled from the v15
data, not by code edits.

## Decisions (the user's)

1. **Desk tile with animation**, a **workspace** and a **sidebar** shipped in the app.
2. Tile animation: **fruit to carton**. An avocado drops from a branch, splits to show the
   seed, the halves fold into a carton, then the Upande arrow rises out of it. It plays once,
   then rests as the Upande arrow badge, like the coffee tiles.
3. **One settings doctype**, "Avocado Post Harvest Settings", with tabs. The three existing
   settings doctypes move into it and are removed.
4. **One dashboard** with tabs, in the Upande theme. The 12 v15 pages are retired; they stay
   in the v15 backup.

## Goals

- A tile on every user's desk (including users with a saved desk layout) that opens the workspace.
- The sidebar lists every avocado screen, grouped by job.
- Nothing avocado-specific is hard-coded that a manager might need to change: it all comes
  from the settings, filled on migrate from the v15 data when empty.
- One dashboard at `/avocado-post-harvest`, Upande theme, reading only the existing APIs.

## Non-goals / anti-goals

- No change to stock posting rules (built and tested earlier today).
- Floor app request/response shapes stay as they are.
- Changing a setting must never rewrite history (old pallets, GRNs, invoices).
- Nothing touches other apps' tiles, workspaces or settings.

## Design

### Desk tile, workspace, sidebar (my calls, copied from upande_coffee_production)
- `public/images/upande-avocado-logo.svg`: pure-CSS animation (the desk draws it through
  `img`, so no script runs). It honours reduced motion and must be well-formed XML.
- `desk.py ensure_desktop_icon()` runs on `after_migrate`. It creates the "Avocado" Desktop
  Icon linked to `/app/avocado-post-harvest`, adds it to every saved Desktop Layout, hides
  the sidebar's automatic duplicate icon, and clears the desk caches.
- Workspace **Avocado Post Harvest** (module Upande Avocado, shipped as JSON). It replaces
  the v15 "Avocado Harvest & Post Harvest" workspace and its Custom HTML Block (a patch
  removes those two records).
- Workspace Sidebar **Avocado Post Harvest**:
  - top links: Home and Dashboard;
  - **Every day:** Goods Receipt Note, Harvest Delivery Note, Weight Record, Pallet Record,
    Dispatch Form;
  - **Harvest:** Weekly Harvest Plan, Crop Estimate, Crates, Crate Allocation, Harvest Team,
    Field Collection, Truck Load;
  - **Packhouse:** Packing Line, Quality Inspection, Mass Balance, Stickers, Pallet Allocation;
  - **Sales & stock:** Sales Order (avocado filter), Delivery Note, Sales Invoice, Stock Balance;
  - **Setup:** Settings, Consignees, Quality Parameters, Bays, Boxes.

### Avocado Post Harvest Settings (Single)

Tabs:
- **Company & farm:** company, farm (Link Farm), business unit, go-live date.
- **Stock & accounts:** field and reject items; intake, packed and reject warehouses; cost
  centre; shrinkage and cost-of-sales accounts; GRN auto-close hours. These move from
  Avocado Stock Settings.
- **Cartons & sizes:**
  - child table *Carton Types* (code e.g. `4kg`, kg per carton, Item, default);
  - child table *Count Sizes* (size e.g. `20`, label `20s`, order, active).
  - These replace the fixed 4 kg/10 kg item fields and the `16s–36s` lists in
    get_size_demand, dashboard and get_packing_context.
- **Cold rooms & harvest:**
  - child *Cold Rooms* (warehouse, short label, pallet capacity);
  - child *Farm Sections* (section name, farm), replacing the hard-coded
    BONDENI/WESA/KINYORO list.
- **Stickers:** average crate kg, reject %, box sizes (from Sticker Calculation Settings);
  ID prefixes and padding for crate, pallet and bay (CR/PAL/BAY), replacing preview_next_sticker_id.
- **Export papers:** every Avocado Export Settings field.
- **Access:** roles allowed to post stock (Table MultiSelect of Role), replacing the
  POSTING_ROLES list in code.
- **Dashboard:** auto-refresh seconds, daily crate and kg targets, cold room capacity warning %.

Seeding: `ensure_settings()` runs on after_install and after_migrate. It copies values from
the three old singles where present, then fills each still-empty list from v15 data on the
site:
- count sizes: distinct Pallet Record sizes;
- carton types: distinct pallet carton types, mapped to the carton items;
- cold rooms: distinct Pallet Record and Bay cold rooms;
- sections: distinct Harvest Team sections;
- prefixes: the current defaults.

It never overwrites a filled value. After the copy, the three old singles are deleted by a
patch, and all code reads only `get_settings()`.

### Dashboard `/avocado-post-harvest` (www page in the app)
- Upande theme, same as /coffee-nursery: tokens `--bg #f4f3ef`, `--surface #fafaf6`,
  ink/mute, Poppins + DM Sans + JetBrains Mono, hairlines, card shadows, pos/neg/warn colours.
- Logged-in desk users only; any user without avocado roles is sent to login.
- Tabs: **Today · Harvest · Intake · Packing · Cold rooms · Dispatch · Quality ·
  Throughput · Stock**.
- Each tab calls the APIs already in the app (post_harvest_dashboard, avocado_overview,
  dashboard_*, get_mass_balance, avocado_stock_health). No new SQL unless a tab has no API;
  Cold rooms and Stock read the stock ledger through the stock helpers.
- Filters: farm, date range, GRN. Sizes, cartons and cold rooms come from the settings.
- The Stock tab shows the stock-health lists, so missing intake, pallets with no entry and
  forms without a DN are visible.
- A patch deletes the 12 v15 Web Page records from the site, and load.py stops loading
  Web Pages, Custom HTML Block and Workspace.

## Left to the builder
Exact SVG artwork and timing, card layouts, chart choices within the theme, child-table field
names, icon names in the sidebar.

## Approaches considered
- Settings: one doctype with tabs (chosen) vs keep the three plus a new one. Keeping three
  leaves managers guessing where a value lives.
- Dashboard: one tabbed page (chosen) vs restyle one page only vs rebuild all 12 separately.
  Twelve pages overlap heavily (four overview copies).
