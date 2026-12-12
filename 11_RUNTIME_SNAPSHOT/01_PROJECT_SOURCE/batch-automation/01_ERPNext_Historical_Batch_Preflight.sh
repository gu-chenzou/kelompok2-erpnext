#!/usr/bin/env bash
set -Eeuo pipefail

# ERPNext Historical Batch Automation - Phase 0
# Target: Docker container erpnext-backend-1, site frontend
# This script creates a backup and exports a READ-ONLY reconciliation report.
# It does NOT create, submit, cancel, amend, or modify ERPNext business documents.

CONTAINER="erpnext-backend-1"
SITE="frontend"
BENCH_DIR="/home/frappe/frappe-bench"
HOST_OUT="/kelompok/erpnext"
STAMP="$(date +%Y%m%d_%H%M%S)"
REPORT="ERPNext_Historical_Preflight_${STAMP}.json"

fail() { echo "ERROR: $*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "docker command not found"
docker inspect "$CONTAINER" >/dev/null 2>&1 || fail "container $CONTAINER not found"
[[ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER")" == "true" ]] || fail "container $CONTAINER is not running"
mkdir -p "$HOST_OUT"

FREE_KB="$(df -Pk / | awk 'NR==2 {print $4}')"
[[ -n "$FREE_KB" && "$FREE_KB" -gt 1048576 ]] || fail "less than 1 GB free on host root filesystem"

printf '\n==================================================\n'
printf ' ERPNext HISTORICAL BATCH - PREFLIGHT\n'
printf ' Container: %s | Site: %s\n' "$CONTAINER" "$SITE"
printf '==================================================\n'

# Backup first. This writes backup files only; it does not alter ERPNext business records.
echo "[1/4] Creating site backup (database + files)..."
docker exec "$CONTAINER" bash -lc "cd '$BENCH_DIR' && test -f 'sites/$SITE/site_config.json' && bench --site '$SITE' backup --with-files"

# Read-only audit inside Frappe. Export all relevant transaction links and ledger summaries.
echo "[2/4] Running read-only Frappe reconciliation..."
docker exec -i "$CONTAINER" bash -s <<'IN_CONTAINER'
set -Eeuo pipefail
cd /home/frappe/frappe-bench
bench --site frontend console <<'PY'
import frappe, json, os
from collections import Counter
from frappe.utils import getdate

SITE = "frontend"
COMPANY = "PT Cakrawala Manufaktur Presisi"
START = "2026-01-01"
END = "2026-12-31"
OUT = "/tmp/ERPNext_Historical_Preflight.json"

report = {
    "site": SITE,
    "company_expected": COMPANY,
    "period": {"from": START, "to": END},
    "generated_at": str(frappe.utils.now_datetime()),
    "mode": "READ_ONLY",
    "warnings": [],
}

def meta_fields(dt):
    if not frappe.db.exists("DocType", dt):
        return set(), []
    meta = frappe.get_meta(dt)
    names = {f.fieldname for f in meta.fields}
    names.update(["name", "owner", "creation", "modified", "docstatus"])
    return names, meta.fields

def safe_rows(dt, candidates, filters=None, limit=0):
    names, _ = meta_fields(dt)
    if not names:
        return []
    wanted = ["name"] + [x for x in candidates if x in names and x != "name"]
    try:
        return [dict(x) for x in frappe.get_all(
            dt, filters=filters or {}, fields=list(dict.fromkeys(wanted)),
            limit_page_length=limit
        )]
    except Exception as e:
        report["warnings"].append({"doctype": dt, "stage": "list", "error": str(e)})
        return []

def doc_items(dt, names, table_field="items", child_fields=None):
    out = []
    child_fields = child_fields or []
    for name in names:
        try:
            d = frappe.get_doc(dt, name)
            rows = []
            for x in (d.get(table_field) or []):
                rows.append({k: x.get(k) for k in child_fields if x.get(k) is not None})
            out.append({"name": name, "items": rows})
        except Exception as e:
            out.append({"name": name, "read_error": str(e)})
            report["warnings"].append({"doctype": dt, "name": name, "stage": "read_doc", "error": str(e)})
    return out

def summarize(rows, key):
    return dict(Counter(str(r.get(key)) for r in rows))

# Company and accounting defaults
if frappe.db.exists("Company", COMPANY):
    c = frappe.get_doc("Company", COMPANY)
    c_names, _ = meta_fields("Company")
    company_fields = [
        "name", "abbr", "default_currency", "default_cost_center",
        "default_inventory_account", "stock_adjustment_account",
        "default_expense_account", "default_warehouse",
        "default_wip_warehouse", "default_finished_goods_warehouse",
        "default_scrap_warehouse", "default_receivable_account",
        "default_payable_account", "default_income_account",
        "default_expense_account"
    ]
    report["company"] = {k: c.get(k) for k in company_fields if k in c_names}
else:
    report["company"] = None
    report["warnings"].append({"stage": "company", "error": "Expected Company not found"})

# Master counts and key master lists
master_doctypes = [
    "Item", "Customer", "Supplier", "Item Price", "Warehouse",
    "Workstation", "Operation", "BOM", "Quality Inspection Template",
    "Cost Center", "Account", "UOM"
]
report["master_counts"] = {}
for dt in master_doctypes:
    try:
        report["master_counts"][dt] = frappe.db.count(dt)
    except Exception as e:
        report["master_counts"][dt] = None
        report["warnings"].append({"doctype": dt, "stage": "count", "error": str(e)})

# Sales Orders: all company records; preserve references and child item detail
so_fields = [
    "company", "customer", "transaction_date", "delivery_date", "po_no",
    "status", "docstatus", "per_delivered", "per_billed", "grand_total",
    "base_grand_total", "currency", "selling_price_list", "set_warehouse",
    "customer_address", "contact_person", "amended_from"
]
so = safe_rows("Sales Order", so_fields, {"company": COMPANY})
so_names = [x["name"] for x in so]
report["sales_orders"] = {
    "count": len(so), "status_counts": summarize(so, "status"),
    "docstatus_counts": summarize(so, "docstatus"), "headers": so,
    "items": doc_items("Sales Order", so_names, "items", [
        "item_code", "item_name", "qty", "uom", "stock_uom", "conversion_factor",
        "rate", "amount", "warehouse", "delivered_qty", "billed_amt", "sales_order"
    ])
}

# Purchase Orders: discover custom/external reference fields by metadata
po_names_meta, po_meta = meta_fields("Purchase Order")
po_ref_fields = [f.fieldname for f in po_meta if any(
    token in f.fieldname.lower() for token in ["reference", "confirm", "order_no", "po_no", "external", "custom"]
)]
po_fields = [
    "company", "supplier", "transaction_date", "schedule_date", "status",
    "docstatus", "per_received", "per_billed", "grand_total", "base_grand_total",
    "currency", "buying_price_list", "set_warehouse", "supplier_quotation",
    "bill_no", "amended_from"
] + po_ref_fields
po = safe_rows("Purchase Order", po_fields, {"company": COMPANY})
po_names = [x["name"] for x in po]
report["purchase_orders"] = {
    "count": len(po), "status_counts": summarize(po, "status"),
    "docstatus_counts": summarize(po, "docstatus"),
    "reference_fields_detected": po_ref_fields,
    "headers": po,
    "items": doc_items("Purchase Order", po_names, "items", [
        "item_code", "item_name", "qty", "uom", "stock_uom", "conversion_factor",
        "rate", "amount", "warehouse", "schedule_date", "received_qty", "billed_amt",
        "purchase_order_item", "supplier_part_no"
    ])
}

# Downstream purchasing, manufacturing, stock, quality, sales and finance docs
specs = {
    "Purchase Receipt": ["company", "supplier", "posting_date", "posting_time", "status", "docstatus", "per_billed", "grand_total", "set_warehouse", "purchase_order", "bill_no"],
    "Purchase Invoice": ["company", "supplier", "posting_date", "due_date", "status", "docstatus", "grand_total", "outstanding_amount", "bill_no", "is_return"],
    "Work Order": ["company", "production_item", "bom_no", "qty", "produced_qty", "status", "docstatus", "sales_order", "planned_start_date", "planned_end_date", "source_warehouse", "wip_warehouse", "fg_warehouse", "stock_uom"],
    "Job Card": ["work_order", "production_item", "operation", "workstation", "for_quantity", "total_completed_qty", "status", "docstatus", "posting_date"],
    "Stock Entry": ["company", "stock_entry_type", "purpose", "posting_date", "posting_time", "status", "docstatus", "work_order", "fg_completed_qty", "from_warehouse", "to_warehouse", "total_outgoing_value", "total_incoming_value"],
    "Quality Inspection": ["company", "inspection_type", "reference_type", "reference_name", "item_code", "status", "docstatus", "report_date", "inspected_by"],
    "Delivery Note": ["company", "customer", "posting_date", "status", "docstatus", "per_billed", "grand_total", "set_warehouse", "is_return"],
    "Sales Invoice": ["company", "customer", "posting_date", "due_date", "status", "docstatus", "grand_total", "outstanding_amount", "is_return"],
    "Material Request": ["company", "material_request_type", "transaction_date", "schedule_date", "status", "docstatus", "requested_by"],
    "Production Plan": ["company", "get_items_from", "posting_date", "status", "docstatus", "total_planned_qty"],
}
report["downstream"] = {}
for dt, fields in specs.items():
    rows = safe_rows(dt, fields, {"company": COMPANY} if "company" in meta_fields(dt)[0] else None)
    report["downstream"][dt] = {
        "count": len(rows), "status_counts": summarize(rows, "status"),
        "docstatus_counts": summarize(rows, "docstatus"), "headers": rows
    }

# BOMs for all historical FG-ECP items and subassemblies
bom_rows = safe_rows("BOM", [
    "item", "quantity", "uom", "company", "docstatus", "is_active", "is_default",
    "total_cost", "raw_material_cost", "operating_cost", "rm_cost_as_per", "buying_price_list", "amended_from"
], {"company": COMPANY})
report["boms"] = bom_rows
bom_details = []
for b in bom_rows:
    try:
        d = frappe.get_doc("BOM", b["name"])
        bom_details.append({
            "name": d.name, "item": d.item, "docstatus": d.docstatus,
            "is_active": d.is_active, "is_default": d.is_default,
            "total_cost": d.total_cost,
            "items": [{k: x.get(k) for k in ["item_code", "qty", "uom", "rate", "amount", "bom_no", "source_warehouse", "is_sub_assembly_item", "do_not_explode"]} for x in d.items],
            "operations": [{k: x.get(k) for k in ["operation", "workstation", "time_in_mins", "hour_rate", "source_warehouse", "wip_warehouse", "fg_warehouse"]} for x in d.operations]
        })
    except Exception as e:
        bom_details.append({"name": b["name"], "error": str(e)})
report["bom_details"] = bom_details

# Item and warehouse master for items referenced by SO/PO/BOM
codes = set()
for group in [report["sales_orders"]["items"], report["purchase_orders"]["items"]]:
    for doc in group:
        for row in doc.get("items", []):
            if row.get("item_code"):
                codes.add(row["item_code"])
for b in bom_details:
    for row in b.get("items", []):
        if row.get("item_code"):
            codes.add(row["item_code"])
report["referenced_item_codes"] = sorted(codes)
report["bins"] = safe_rows("Bin", [
    "item_code", "warehouse", "actual_qty", "reserved_qty", "ordered_qty",
    "projected_qty", "valuation_rate"
], {"item_code": ["in", sorted(codes)]}) if codes else []
report["warehouses"] = safe_rows("Warehouse", ["company", "parent_warehouse", "is_group", "account"], {"company": COMPANY})
report["item_prices"] = safe_rows("Item Price", ["item_code", "price_list", "price_list_rate", "uom", "buying", "selling", "valid_from", "valid_upto"], {"item_code": ["in", sorted(codes)]}) if codes else []
report["suppliers"] = safe_rows("Supplier", ["supplier_name", "supplier_group", "disabled"], {})
report["customers"] = safe_rows("Customer", ["customer_name", "customer_group", "disabled"], {})
report["workstations"] = safe_rows("Workstation", ["workstation_name", "workstation_type", "disabled", "status", "production_capacity", "warehouse"], {})
report["operations"] = safe_rows("Operation", ["workstation", "total_operation_time", "description"], {})

# Stock and GL ledger summaries (read-only SQL aggregate)
try:
    report["stock_ledger_summary"] = frappe.db.sql("""
        SELECT COUNT(*) AS entries,
               MIN(posting_date) AS first_posting,
               MAX(posting_date) AS last_posting,
               SUM(actual_qty) AS net_qty
        FROM `tabStock Ledger Entry`
        WHERE company=%s AND posting_date BETWEEN %s AND %s
    """, (COMPANY, START, END), as_dict=True)
except Exception as e:
    report["stock_ledger_summary"] = {"error": str(e)}
    report["warnings"].append({"doctype": "Stock Ledger Entry", "stage": "aggregate", "error": str(e)})

try:
    report["gl_summary"] = frappe.db.sql("""
        SELECT COUNT(*) AS entries,
               MIN(posting_date) AS first_posting,
               MAX(posting_date) AS last_posting,
               SUM(debit) AS total_debit,
               SUM(credit) AS total_credit,
               SUM(debit-credit) AS difference
        FROM `tabGL Entry`
        WHERE company=%s AND posting_date BETWEEN %s AND %s
    """, (COMPANY, START, END), as_dict=True)
except Exception as e:
    report["gl_summary"] = {"error": str(e)}
    report["warnings"].append({"doctype": "GL Entry", "stage": "aggregate", "error": str(e)})

# Reference check for historical IDs in SO and PO
report["historical_reference_check"] = {
    "sales_order_po_no_values": [x.get("po_no") for x in so if x.get("po_no")],
    "purchase_order_possible_reference_values": [
        {k: x.get(k) for k in po_ref_fields if x.get(k) not in (None, "")}
        for x in po
    ]
}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2, default=str)

print("\n========== HISTORICAL BATCH PREFLIGHT ==========")
print("Site:", SITE)
print("Company:", COMPANY)
print("SO count:", report["sales_orders"]["count"], report["sales_orders"]["status_counts"])
print("PO count:", report["purchase_orders"]["count"], report["purchase_orders"]["status_counts"])
for dt, info in report["downstream"].items():
    print(dt, "count=", info["count"], "statuses=", info["status_counts"])
print("BOM count:", len(bom_rows))
print("Referenced item codes:", len(codes))
print("SLE summary:", report.get("stock_ledger_summary"))
print("GL summary:", report.get("gl_summary"))
print("Warnings:", len(report["warnings"]))
print("REPORT:", OUT)
print("READ ONLY: no ERPNext business documents were modified")
PY
IN_CONTAINER

# Copy JSON report from container to VPS host folder
echo "[3/4] Copying audit report to host..."
docker cp "$CONTAINER:/tmp/ERPNext_Historical_Preflight.json" "$HOST_OUT/$REPORT"
chmod 600 "$HOST_OUT/$REPORT"

echo "[4/4] Completed"
echo "Backup files are in the site's private/backups directory inside the persistent bench volume."
echo "Audit report: $HOST_OUT/$REPORT"
ls -lh "$HOST_OUT/$REPORT"
echo "No business transactions were created or changed."
