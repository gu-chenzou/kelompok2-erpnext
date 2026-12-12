# Stage 2 — Finished Goods BOM Link Preflight
# Read-only. This script does not create, amend, cancel, submit, or update any ERPNext document.
import frappe, json
from frappe.utils import flt

MANIFEST = "/tmp/CMP_FG_BOM_Manifest.json"
EXPECTED_SITE = "frontend"
EXPECTED_COMPANY = "PT Cakrawala Manufaktur Presisi"
OUT = "/tmp/CMP_FG_BOM_Preflight.json"

def close(a, b, tol=0.00001):
    return abs(flt(a) - flt(b)) <= tol

def active_default_boms(item):
    return frappe.get_all(
        "BOM",
        filters={
            "item": item, "company": EXPECTED_COMPANY,
            "docstatus": 1, "is_active": 1, "is_default": 1
        },
        fields=["name", "docstatus", "is_active", "is_default",
                "total_cost", "base_total_cost", "quantity",
                "rm_cost_as_per", "buying_price_list",
                "set_rate_of_sub_assembly_item_based_on_bom",
                "default_source_warehouse", "default_target_warehouse",
                "with_operations", "currency", "conversion_rate"],
        limit_page_length=0
    )

if frappe.local.site != EXPECTED_SITE:
    raise Exception("Wrong site: " + str(frappe.local.site))

with open(MANIFEST, encoding="utf-8") as f:
    manifest = json.load(f)

if manifest["company"] != EXPECTED_COMPANY:
    raise Exception("Company mismatch")

result = {
    "site": frappe.local.site,
    "company": EXPECTED_COMPANY,
    "read_only": True,
    "fg_count": len(manifest["finished_goods"]),
    "summary": {},
    "documents": [],
    "errors": [],
    "adjustments": manifest["implementation_adjustments"]
}

# Validate all child BOMs created in Stage 1
child_boms = {}
for sa_item, bom_name in manifest["sub_bom_map"].items():
    if not frappe.db.exists("BOM", bom_name):
        result["errors"].append("Missing sub-BOM " + bom_name)
        continue
    d = frappe.get_doc("BOM", bom_name)
    if d.docstatus != 1 or not d.is_active or not d.is_default:
        result["errors"].append("Sub-BOM not submitted/active/default: " + bom_name)
    if d.company != EXPECTED_COMPANY:
        result["errors"].append("Sub-BOM company mismatch: " + bom_name)
    child_boms[sa_item] = d

# Ensure Item master default_bom points to the new sub-BOMs
for sa_item, bom_name in manifest["sub_bom_map"].items():
    if frappe.db.exists("Item", sa_item):
        item_default = frappe.db.get_value("Item", sa_item, "default_bom")
        if item_default != bom_name:
            result["errors"].append(
                f"Item {sa_item} default_bom={item_default!r}; expected {bom_name!r}"
            )

counts = {
    "found_active_default": 0,
    "missing_active_default": 0,
    "multiple_active_default": 0,
    "component_set_mismatch": 0,
    "quantity_mismatch": 0,
    "uom_mismatch": 0,
    "warehouse_mismatch": 0,
    "rate_mismatch": 0,
    "operation_mismatch": 0,
    "sub_bom_link_missing": 0,
    "sub_bom_link_wrong": 0,
    "do_not_explode_conflict": 0,
    "work_order_references": 0,
    "planned_new_versions": 0
}

for g in manifest["finished_goods"]:
    h = g["header"]
    item = h["Item to Manufacture"]
    row = {
        "item": item,
        "current_bom": None,
        "action": None,
        "issues": [],
        "components": [],
        "operations": [],
        "work_order_references": []
    }

    if not frappe.db.exists("Item", item):
        row["issues"].append("MISSING_FG_ITEM")
        result["documents"].append(row)
        result["errors"].append("Missing FG Item " + item)
        continue

    active = active_default_boms(item)
    if len(active) == 0:
        counts["missing_active_default"] += 1
        row["issues"].append("NO_ACTIVE_DEFAULT_BOM")
        result["errors"].append("No active default BOM for " + item)
        result["documents"].append(row)
        continue
    if len(active) > 1:
        counts["multiple_active_default"] += 1
        row["issues"].append("MULTIPLE_ACTIVE_DEFAULT_BOMS")
        result["errors"].append("Multiple active default BOMs for " + item)
        result["documents"].append(row)
        continue

    counts["found_active_default"] += 1
    current = frappe.get_doc("BOM", active[0]["name"])
    row["current_bom"] = current.name

    # Preserve old Work Order references; never cancel/overwrite those BOMs.
    wo_refs = frappe.get_all(
        "Work Order",
        filters={"bom_no": current.name, "docstatus": 1},
        fields=["name", "status", "production_item", "qty", "produced_qty"],
        limit_page_length=0
    )
    row["work_order_references"] = wo_refs
    counts["work_order_references"] += len(wo_refs)

    expected_components = {x["item_code"]: x for x in g["components"]}
    actual_components = {x.item_code: x for x in current.items}

    if set(expected_components) != set(actual_components):
        counts["component_set_mismatch"] += 1
        row["issues"].append({
            "type": "COMPONENT_SET_MISMATCH",
            "missing": sorted(set(expected_components)-set(actual_components)),
            "extra": sorted(set(actual_components)-set(expected_components))
        })

    for code, e in expected_components.items():
        a = actual_components.get(code)
        if not a:
            continue
        issues = []
        if not close(a.qty, e["qty"]):
            counts["quantity_mismatch"] += 1
            issues.append({"field":"qty","actual":a.qty,"expected":e["qty"]})
        if a.uom != e["uom"]:
            counts["uom_mismatch"] += 1
            issues.append({"field":"uom","actual":a.uom,"expected":e["uom"]})
        if a.source_warehouse != e["source_warehouse"]:
            counts["warehouse_mismatch"] += 1
            issues.append({"field":"source_warehouse","actual":a.source_warehouse,"expected":e["source_warehouse"]})

        if code.startswith("SA-"):
            child = child_boms.get(code)
            expected_rate = flt(child.total_cost) / (flt(child.quantity) or 1) if child else 0
            if not child:
                issues.append({"field":"child_bom","error":"CHILD_BOM_NOT_VALID"})
            elif a.bom_no != child.name:
                counts["sub_bom_link_missing"] += 1
                issues.append({
                    "field":"bom_no","actual":a.bom_no,
                    "expected":child.name
                })
            if int(a.do_not_explode or 0) != 0:
                counts["do_not_explode_conflict"] += 1
                issues.append({
                    "field":"do_not_explode","actual":a.do_not_explode,
                    "implementation_expected":0,
                    "reason":"Must be 0 for explicit BOM No to persist and for Production Plan to generate linked subassembly."
                })
            if not close(a.rate, expected_rate):
                counts["rate_mismatch"] += 1
                issues.append({
                    "field":"rate","actual":a.rate,
                    "expected_child_bom_unit_cost":expected_rate
                })
        else:
            if not close(a.rate, e["rate"]):
                counts["rate_mismatch"] += 1
                issues.append({"field":"rate","actual":a.rate,"expected_workbook_price":e["rate"]})

        row["components"].append({"item_code":code,"issues":issues})

    expected_ops = sorted(
        [(x["operation"], int(x["sequence_id"]), x["workstation"],
          flt(x["time_in_mins"]), flt(x["hour_rate"])) for x in g["operations"]],
        key=lambda x:x[1]
    )
    actual_ops = sorted(
        [(x.operation, int(x.sequence_id or 0), x.workstation,
          flt(x.time_in_mins), flt(x.hour_rate)) for x in current.operations],
        key=lambda x:x[1]
    )
    if expected_ops != actual_ops:
        counts["operation_mismatch"] += 1
        row["issues"].append({
            "type":"OPERATION_MISMATCH",
            "actual":[list(x) for x in actual_ops],
            "expected":[list(x) for x in expected_ops]
        })

    if not current.set_rate_of_sub_assembly_item_based_on_bom:
        row["issues"].append("SET_RATE_OF_SUB_ASSEMBLY_ITEM_BASED_ON_BOM_NOT_ENABLED")
    if current.rm_cost_as_per != "Price List":
        row["issues"].append("RM_COST_METHOD_NOT_PRICE_LIST")
    if current.buying_price_list != "CMP Buying":
        row["issues"].append("BUYING_PRICE_LIST_NOT_CMP_BUYING")
    if current.default_source_warehouse != h["Default Source Warehouse"]:
        row["issues"].append("DEFAULT_SOURCE_WAREHOUSE_MISMATCH")
    if current.default_target_warehouse != h["Default Target Warehouse"]:
        row["issues"].append("DEFAULT_TARGET_WAREHOUSE_MISMATCH")

    row["header"] = {
        "total_cost":current.total_cost,
        "raw_material_cost":current.raw_material_cost,
        "operating_cost":current.operating_cost,
        "rm_cost_as_per":current.rm_cost_as_per,
        "buying_price_list":current.buying_price_list,
        "set_rate_of_sub_assembly_item_based_on_bom":current.set_rate_of_sub_assembly_item_based_on_bom,
        "default_source_warehouse":current.default_source_warehouse,
        "default_target_warehouse":current.default_target_warehouse
    }

    row["action"] = "CREATE_NEW_VERSION_WITH_LINKED_SUB_BOM"
    counts["planned_new_versions"] += 1
    result["documents"].append(row)

result["summary"] = counts
result["errors_count"] = len(result["errors"])

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2, default=str)

print("\n========== FG BOM LINK PREFLIGHT ==========")
print("Site:", result["site"])
print("Finished Goods:", result["fg_count"])
print("Sub-BOMs:", len(child_boms), "/ 8")
for k,v in counts.items():
    print(k, "=", v)
print("ERRORS:", len(result["errors"]))
for e in result["errors"]:
    print("ERROR:", e)
print("OUTPUT:", OUT)
print("READ ONLY: NO BOM CREATED, AMENDED, CANCELLED OR UPDATED")
