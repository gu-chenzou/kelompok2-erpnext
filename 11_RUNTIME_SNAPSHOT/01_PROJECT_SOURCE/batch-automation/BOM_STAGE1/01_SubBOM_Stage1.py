# ERPNext BOM Master Stage 1
# Site: frontend | Company: PT Cakrawala Manufaktur Presisi
# Default mode is DRY RUN. No documents are created unless APPLY=True.
import frappe, json, os
from frappe.utils import flt

MANIFEST = "/tmp/CMP_SubBOM_Manifest.json"
APPLY = True  # Change to True only after reviewing DRY RUN output.
EXPECTED_SITE = "frontend"
EXPECTED_COMPANY = "PT Cakrawala Manufaktur Presisi"

def _same(a, b):
    return str(a or "").strip() == str(b or "").strip()

def _get_active_default(item):
    rows = frappe.get_all(
        "BOM",
        filters={"item": item, "company": EXPECTED_COMPANY,
                 "docstatus": 1, "is_active": 1, "is_default": 1},
        fields=["name", "item", "docstatus", "is_active", "is_default"],
        limit_page_length=0
    )
    if len(rows) > 1:
        raise Exception("More than one active default BOM for " + item + ": " +
                        ", ".join(x.name for x in rows))
    return rows[0] if rows else None

def _validate_master(m):
    errors = []
    if not frappe.db.exists("Item", m["item"]):
        errors.append("Missing manufactured Item: " + m["item"])
    for c in m["components"]:
        if not frappe.db.exists("Item", c["item_code"]):
            errors.append("Missing component Item: " + c["item_code"])
        if not frappe.db.exists("Warehouse", c["source_warehouse"]):
            errors.append("Missing source Warehouse: " + c["source_warehouse"])
        else:
            wh_company = frappe.db.get_value("Warehouse", c["source_warehouse"], "company")
            if wh_company and wh_company != EXPECTED_COMPANY:
                errors.append("Wrong-company warehouse: " + c["source_warehouse"])
        if c["qty"] <= 0:
            errors.append("Non-positive component quantity: " + c["item_code"])
        if c["rate"] < 0:
            errors.append("Negative component rate: " + c["item_code"])
    for op in m["operations"]:
        if not frappe.db.exists("Operation", op["operation"]):
            errors.append("Missing Operation: " + op["operation"])
        if not frappe.db.exists("Workstation", op["workstation"]):
            errors.append("Missing Workstation: " + op["workstation"])
        if op["time_in_mins"] <= 0:
            errors.append("Invalid operation time: " + op["operation"])
    if not frappe.db.exists("Warehouse", m["default_source_warehouse"]):
        errors.append("Missing default source warehouse: " + m["default_source_warehouse"])
    if not frappe.db.exists("Warehouse", m["default_target_warehouse"]):
        errors.append("Missing default target warehouse: " + m["default_target_warehouse"])
    return errors

def _compare_existing(bom_name, m):
    d = frappe.get_doc("BOM", bom_name)
    existing_items = {
        x.item_code: (flt(x.qty), x.uom, flt(x.rate), x.source_warehouse)
        for x in d.items
    }
    expected_items = {
        x["item_code"]: (flt(x["qty"]), x["uom"], flt(x["rate"]), x["source_warehouse"])
        for x in m["components"]
    }
    existing_ops = [
        (x.operation, int(x.sequence_id or 0), x.workstation,
         flt(x.time_in_mins), flt(x.hour_rate))
        for x in d.operations
    ]
    expected_ops = [
        (x["operation"], int(x["sequence_id"]), x["workstation"],
         flt(x["time_in_mins"]), flt(x["hour_rate"]))
        for x in m["operations"]
    ]
    return existing_items == expected_items and existing_ops == expected_ops

def _create(m):
    d = frappe.new_doc("BOM")
    d.company = EXPECTED_COMPANY
    d.item = m["item"]
    d.quantity = m["quantity"]
    d.with_operations = m["with_operations"]
    d.is_active = m["is_active"]
    d.is_default = m["is_default"]
    d.currency = m["currency"]
    d.conversion_rate = m["conversion_rate"]
    d.rm_cost_as_per = "Price List"
    d.buying_price_list = "CMP Buying"
    d.default_source_warehouse = m["default_source_warehouse"]
    d.default_target_warehouse = m["default_target_warehouse"]

    for x in m["components"]:
        d.append("items", {
            "item_code": x["item_code"],
            "qty": x["qty"],
            "uom": x["uom"],
            "rate": x["rate"],
            "source_warehouse": x["source_warehouse"]
        })

    for x in m["operations"]:
        d.append("operations", {
            "operation": x["operation"],
            "sequence_id": x["sequence_id"],
            "workstation": x["workstation"],
            "time_in_mins": x["time_in_mins"],
            "hour_rate": x["hour_rate"]
        })

    d.insert(ignore_permissions=True)
    d.submit()
    return d.name

if frappe.local.site != EXPECTED_SITE:
    raise Exception("Wrong site. Expected frontend, got " + str(frappe.local.site))

with open(MANIFEST, encoding="utf-8") as f:
    manifest = json.load(f)

if manifest["company"] != EXPECTED_COMPANY:
    raise Exception("Company mismatch in manifest")

print("=== SUB-BOM MASTER STAGE 1 ===")
print("Site:", frappe.local.site)
print("Company:", EXPECTED_COMPANY)
print("Mode:", "APPLY" if APPLY else "DRY RUN")
print("Manifest sub-BOM count:", len(manifest["sub_boms"]))

all_errors = []
plan = []

for m in manifest["sub_boms"]:
    errs = _validate_master(m)
    existing = _get_active_default(m["item"])
    if existing:
        exact = _compare_existing(existing.name, m)
        plan.append({
            "item": m["item"], "action": "KEEP_EXISTING" if exact else "REVIEW_EXISTING",
            "bom": existing.name, "exact_match": exact, "errors": errs
        })
        if not exact:
            errs.append("Existing active default BOM differs from workbook; do not overwrite automatically")
    else:
        plan.append({
            "item": m["item"], "action": "CREATE" if not errs else "BLOCKED",
            "bom": None, "errors": errs
        })
    all_errors.extend([m["item"] + ": " + e for e in errs])

for p in plan:
    print(p)

if all_errors:
    print("BLOCKED ERRORS:")
    for e in all_errors:
        print("-", e)
    print("NO DOCUMENTS CREATED")
    raise Exception("Preflight failed; resolve listed dependencies before APPLY")

if not APPLY:
    print("DRY RUN COMPLETE. No documents created. Set APPLY=True to execute.")
else:
    created = []
    for m, p in zip(manifest["sub_boms"], plan):
        if p["action"] == "KEEP_EXISTING":
            continue
        if p["action"] != "CREATE":
            raise Exception("Unexpected action " + p["action"])
        try:
            name = _create(m)
            frappe.db.commit()
            created.append((m["item"], name))
            print("CREATED", m["item"], name)
        except Exception:
            frappe.db.rollback()
            raise
    print("CREATED COUNT:", len(created))
    print("CREATED DOCUMENTS:", created)
    print("NEXT: verify all 8 submitted active default BOMs before linking FG BOMs.")
