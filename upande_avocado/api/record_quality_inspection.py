"""Ported from Server Script 'avocado.record_quality_inspection' (v15 kaitet-group, modified 2026-05-11)."""

import frappe


@frappe.whitelist()
def record_quality_inspection():
    try:
      data = frappe.request.get_json() or {}
      batch_id = str(data.get("batch_id") or "").strip()
      crate_id = str(data.get("crate_id") or "").strip()
      grn = str(data.get("grn") or "").strip()
      inspector = str(data.get("inspector") or "").strip()
      notes = str(data.get("notes") or "").strip()
      fruits = data.get("fruits") or []
      if not batch_id or not crate_id:
          frappe.response.http_status_code = 400
          frappe.response["message"] = {"error": "batch_id and crate_id are required"}
      elif not fruits:
          frappe.response.http_status_code = 400
          frappe.response["message"] = {"error": "At least one fruit must be inspected"}
      else:
          VALID_SEVERITY = ("Minor", "Major", "Critical")
          param_cache = {}
          def cat_for(p):
              if p in param_cache:
                  return param_cache[p]
              c = frappe.db.get_value("Avocado Quality Parameter", p, "category") or ""
              param_cache[p] = c
              return c
          total_weight = 0
          ok_weight = 0
          reject_weight = 0
          ok_count = 0
          reject_count = 0
          fruit_rows = []
          issue_rows = []
          for idx, f in enumerate(fruits):
              f = f or {}
              try:
                  w = int(f.get("weight_g") or 0)
              except Exception:
                  w = 0
              if w <= 0:
                  continue
              if w > 1000:
                  w = 1000
              raw_issues = f.get("issues") or []
              picked = []
              seen = set()
              for it in raw_issues:
                  if not it:
                      continue
                  if isinstance(it, dict):
                      pname = str(it.get("parameter") or "").strip()
                      psev = str(it.get("severity") or "").strip()
                  else:
                      pname = str(it).strip()
                      psev = ""
                  if not pname or pname in seen:
                      continue
                  if psev not in VALID_SEVERITY:
                      psev = ""
                  seen.add(pname)
                  picked.append({"parameter": pname, "severity": psev})
              is_ok = bool(f.get("is_ok")) if not picked else False
              severity = str(f.get("severity") or "").strip()
              if severity not in VALID_SEVERITY:
                  severity = ""
              fruit_no = idx + 1
              fruit_rows.append({
                  "fruit_no": fruit_no,
                  "weight_g": w,
                  "is_ok": 1 if is_ok else 0,
                  "severity": severity or None,
                  "notes": str(f.get("notes") or "").strip()
              })
              for p in picked:
                  issue_rows.append({
                      "fruit_no": fruit_no,
                      "parameter": p["parameter"],
                      "category": cat_for(p["parameter"]),
                      "severity": p["severity"] or severity or None
                  })
              total_weight = total_weight + w
              if is_ok:
                  ok_weight = ok_weight + w
                  ok_count = ok_count + 1
              else:
                  reject_weight = reject_weight + w
                  reject_count = reject_count + 1
          if not fruit_rows:
              frappe.response.http_status_code = 400
              frappe.response["message"] = {"error": "All submitted fruits had weight <= 0"}
          else:
              doc = frappe.new_doc("Avocado Quality Inspection")
              doc.harvest_delivery_note = batch_id
              doc.crate_id = crate_id
              doc.grn = grn
              if inspector:
                  doc.inspector = inspector
              doc.inspected_at = frappe.utils.now_datetime()
              doc.fruit_count_total = len(fruit_rows)
              doc.fruit_count_ok = ok_count
              doc.fruit_count_rejects = reject_count
              doc.total_weight_g = total_weight
              doc.ok_weight_g = ok_weight
              doc.reject_weight_g = reject_weight
              doc.notes = notes
              for fr in fruit_rows:
                  doc.append("fruits", fr)
              for ir in issue_rows:
                  doc.append("issues", ir)
              doc.insert(ignore_permissions=True)
              if reject_weight > 0:
                  reject_kg = round(reject_weight / 1000.0, 3)
                  wr = frappe.new_doc("Weight Record")
                  wr.harvest_delivery_note = batch_id
                  wr.grn_number = grn
                  wr.record_type = "Reject"
                  wr.reference_id = "QI-" + doc.name
                  wr.weight_kg = reject_kg
                  wr.line = ""
                  emp_for_user = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
                  if emp_for_user:
                      wr.recorded_by = emp_for_user
                  wr.recorded_at = frappe.utils.now_datetime()
                  wr.insert(ignore_permissions=True)
                  total_result = frappe.db.sql(
                      "SELECT SUM(weight_kg) FROM `tabWeight Record` WHERE harvest_delivery_note=%s AND record_type='Reject'",
                      batch_id
                  )
                  total = float(total_result[0][0] or 0)
                  frappe.db.set_value("Harvest Delivery Note", batch_id, "total_reject_kg", total)
              frappe.db.commit()
              frappe.response["message"] = {
                  "inspection_id": doc.name,
                  "batch_id": batch_id,
                  "crate_id": crate_id,
                  "fruit_count_total": len(fruit_rows),
                  "fruit_count_ok": ok_count,
                  "fruit_count_rejects": reject_count,
                  "total_weight_g": total_weight,
                  "ok_weight_g": ok_weight,
                  "reject_weight_g": reject_weight,
                  "issues_recorded": len(issue_rows)
              }
    except Exception as e:
      frappe.db.rollback()
      frappe.log_error("record_quality_inspection", str(e))
      frappe.response.http_status_code = 500
      frappe.response["message"] = {"error": str(e)}
