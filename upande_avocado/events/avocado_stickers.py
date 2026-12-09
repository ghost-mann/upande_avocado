"""Ported from the Avocado Stickers DocType Event Server Scripts (v15 kaitet-group)."""

import frappe


def mint_on_submit(doc, method=None):
    """Server Script 'Avocado Stickers: mint on submit' (Before Submit)."""
    sticker_type = doc.sticker_type
    count = int(doc.count or 0)
    if count <= 0:
        frappe.throw("Count must be positive")
    if sticker_type in ("Crate", "Pallet", "Box") and count > 2000:
        frappe.throw("Max 2000 for Crate/Pallet/Box")
    if sticker_type == "Bay" and count > 500:
        frappe.throw("Max 500 for Bay")

    created = []

    if sticker_type == "Crate":
        prefix = (doc.prefix or "").strip()
        farm = doc.farm or ""
        if not prefix:
            if farm:
                abbr = frappe.db.get_value("Farm", farm, "abbreviation") or farm
                prefix = str(abbr).upper() + "-CR"
            else:
                prefix = "CR"
        like_pattern = prefix + "-%"
        last = frappe.db.sql(
            "SELECT crate_id FROM `tabCrate` WHERE crate_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
            like_pattern,
            as_dict=True
        )
        next_num = 1
        if last:
            try:
                next_num = int(str(last[0].crate_id).split("-")[-1]) + 1
            except Exception:
                next_num = 1
        for i in range(count):
            seq = next_num + i
            crate_id = prefix + "-" + str(seq).zfill(5)
            d = frappe.new_doc("Crate")
            d.crate_id = crate_id
            d.serial_no = seq
            d.status = "Active"
            if farm:
                d.farm = farm
            d.insert(ignore_permissions=True)
            created.append(crate_id)
    elif sticker_type == "Pallet":
        prefix = (doc.prefix or "PAL").strip().upper()
        like_pattern = prefix + "-%"
        last = frappe.db.sql(
            "SELECT pallet_id FROM `tabPallet Record` WHERE pallet_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
            like_pattern,
            as_dict=True
        )
        next_num = 1
        if last:
            try:
                next_num = int(str(last[0].pallet_id).split("-")[-1]) + 1
            except Exception:
                next_num = 1
        for i in range(count):
            seq = next_num + i
            pallet_id = prefix + "-" + str(seq).zfill(5)
            d = frappe.new_doc("Pallet Record")
            d.pallet_id = pallet_id
            d.serial_no = seq
            d.status = "Available"
            d.insert(ignore_permissions=True)
            created.append(pallet_id)
    elif sticker_type == "Bay":
        if not doc.cold_room:
            frappe.throw("Cold Room is required for Bay stickers")
        if not frappe.db.exists("Warehouse", doc.cold_room):
            frappe.throw("Warehouse '" + str(doc.cold_room) + "' not found")
        prefix = (doc.prefix or "BAY").strip().upper()
        like_pattern = prefix + "-%"
        last = frappe.db.sql(
            "SELECT bay_id FROM `tabBay` WHERE bay_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
            like_pattern,
            as_dict=True
        )
        next_num = 1
        if last:
            try:
                next_num = int(str(last[0].bay_id).split("-")[-1]) + 1
            except Exception:
                next_num = 1
        for i in range(count):
            seq = next_num + i
            bay_id = prefix + "-" + str(seq).zfill(4)
            d = frappe.new_doc("Bay")
            d.bay_id = bay_id
            d.bay_name = bay_id
            d.cold_room = doc.cold_room
            d.serial_no = seq
            d.status = "Active"
            d.insert(ignore_permissions=True)
            created.append(bay_id)
    elif sticker_type == "Box":
        box_weight = float(doc.box_weight_kg or 0)
        if box_weight <= 0:
            frappe.throw("Box Weight (kg) is required for Box stickers")
        if box_weight == int(box_weight):
            weight_str = str(int(box_weight))
        else:
            weight_str = ("%g" % box_weight).replace(".", "_")
        prefix = (doc.prefix or ("BOX-" + weight_str)).strip().upper()
        like_pattern = prefix + "-%"
        last = frappe.db.sql(
            "SELECT box_id FROM `tabBox` WHERE box_id LIKE %s ORDER BY serial_no DESC LIMIT 1",
            like_pattern,
            as_dict=True
        )
        next_num = 1
        if last:
            try:
                next_num = int(str(last[0].box_id).split("-")[-1]) + 1
            except Exception:
                next_num = 1
        for i in range(count):
            seq = next_num + i
            box_id = prefix + "-" + str(seq).zfill(5)
            d = frappe.new_doc("Box")
            d.box_id = box_id
            d.serial_no = seq
            d.box_weight_kg = box_weight
            d.status = "Available"
            d.insert(ignore_permissions=True)
            created.append(box_id)
    else:
        frappe.throw("Unknown sticker_type: " + str(sticker_type))

    doc.created_count = len(created)
    doc.first_id = created[0] if created else None
    doc.last_id = created[-1] if created else None
    doc.created_ids = "\n".join(created)
