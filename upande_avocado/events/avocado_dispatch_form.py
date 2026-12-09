"""Ported from the Avocado Dispatch Form DocType Event Server Scripts (v15 kaitet-group)."""

import frappe


def auto_populate_from_pi(doc, method=None):
    """Server Script 'Avocado Dispatch Form - Auto-populate from PI' (Before Insert)."""
    # Auto-populate Avocado Dispatch Form fields from linked Proforma Invoice
    # Clear bad default first
    if doc.get('prepared_by') == 'user':
        doc.prepared_by = None

    if doc.proforma_invoice:
        pi = frappe.get_doc('Avocado Proforma Invoice', doc.proforma_invoice)

        # --- Exporter (from Export Settings preview fields on the PI) ---
        doc.exporter_name = pi.get('exporter_name_display')
        doc.exporter_pin = pi.get('exporter_pin_display')
        doc.exporter_hcd = pi.get('exporter_hcd_display')
        doc.exporter_customs = pi.get('exporter_customs_display')

        # --- Consignee block ---
        doc.customer = pi.customer
        doc.consignee = pi.avo_consignee
        doc.consignee_address = pi.consignee_address
        doc.consignee_vat = pi.consignee_vat
        doc.consignee_eori = pi.consignee_eori
        doc.notify_party = pi.notify_name
        doc.notify_address = pi.notify_address

        # --- Shipment ---
        doc.shipping_line = pi.shipping_line
        doc.vessel = pi.ship_name
        doc.voyage_no = pi.voyage_no
        doc.booking_no = pi.booking_no
        doc.container_no = pi.container_no
        doc.container_type = pi.container_type
        doc.place_of_receipt = pi.place_of_receipt or 'Kitale'
        doc.port_of_loading = pi.port_of_loading or 'Mombasa'
        doc.port_of_discharge = pi.port_of_entry
        doc.etd_mombasa = pi.etd_msa
        doc.eta_pod = pi.eta_pod

        # --- Regulatory ---
        doc.phytosanitary_no = pi.phytosanitary_no
        doc.eur1_no = pi.eur1_no
        doc.customs_tariff_no = pi.customs_tariff_no or '0804.40.00'

        # --- Totals ---
        doc.total_cartons = pi.total_cartons
        doc.total_net_kg = pi.net_kgs
        doc.total_gross_kg = pi.gross_kgs
        doc.total_fob = pi.total_fob

    # --- Sign-off defaults (always set, regardless of PI link) ---
    if not doc.prepared_by or doc.prepared_by == 'user':
        doc.prepared_by = frappe.session.user


def recalculate_totals(doc, method=None):
    """Server Script 'Avocado Dispatch Form - Recalculate Totals' (Before Save)."""
    # Recompute totals from pallet manifest if pallets are present
    if doc.pallets:
        doc.total_pallets = len(doc.pallets)
        doc.total_cartons = sum((p.box_count or 0) for p in doc.pallets)
        doc.total_net_kg = round(sum((p.net_weight_kg or 0) for p in doc.pallets), 1)
        doc.total_gross_kg = round(sum((p.gross_weight_kg or 0) for p in doc.pallets), 1)
