# -*- coding: utf-8 -*-
"""
CMP FULL SYSTEM AUDIT — READ ONLY
Target: ERPNext/Frappe site frontend
Company: PT Cakrawala Manufaktur Presisi
No insert/update/delete/submit/cancel/commit operations are performed.
"""

import os
import json
import traceback
from collections import Counter, defaultdict
from datetime import datetime

import frappe

SITE = getattr(frappe.local, "site", None) or "UNKNOWN"
COMPANY = "PT Cakrawala Manufaktur Presisi"
COMPANY_ABBR = "PCMP"
OUT_JSON = "/tmp/CMP_FULL_SYSTEM_AUDIT.json"
OUT_TXT = "/tmp/CMP_FULL_SYSTEM_AUDIT.txt"
LIMIT = 20000

UAT_WAREHOUSES = [
    "CMP UAT Scrap - PCMP",
    "CMP UAT HMI Karantina - PCMP",
    "CMP UAT HMI FG - PCMP",
    "CMP UAT HMI WIP - PCMP",
    "CMP UAT HMI RM - PCMP",
    "CMP UAT PLC Karantina - PCMP",
    "CMP UAT PLC FG - PCMP",
    "CMP UAT PLC WIP - PCMP",
    "CMP UAT PLC RM - PCMP",
    "CMP UAT ECP Karantina - PCMP",
    "CMP UAT ECP FG - PCMP",
    "CMP UAT ECP WIP - PCMP",
    "CMP UAT ECP RM - PCMP",
]

EXPECTED_WORKSTATIONS = {
    "WS01": "WT-PREP",
    "WS02": "WT-RAKIT",
    "WS03": "WT-INTEGRASI",
    "WS04": "WT-UJI",
    "WS05": "WT-PREP",
    "WS06": "WT-RAKIT",
    "WS07": "WT-INTEGRASI",
    "WS08": "WT-UJI",
}

EXPECTED_OPERATIONS = {
    "OP-PREP-A": "WS01",
    "OP-SUB-A": "WS02",
    "OP-INTEGRASI-A": "WS03",
    "OP-UJI-A": "WS04",
    "OP-PREP-B": "WS05",
    "OP-SUB-B": "WS06",
    "OP-INTEGRASI-B": "WS07",
    "OP-UJI-B": "WS08",
}

TARGET_CUSTOMER = "PT Tirta Investama"
TARGET_SUPPLIER = "PT Sirkuit Nusa Simulasi"
TARGET_FG = "FG-ECP-004"
TARGET_BOM = "BOM-FG-ECP-004-001"
TARGET_QTY = 2.0
TARGET_SELLING_RATE = 5400000.0
SPECIAL_SHORTAGE_ITEM = "RM-PCB-ECP-UAT"

SOURCE_BOMS = {
    "ECP_FG": ("BOM-FG-ECP-004-001", "FG-ECP-004"),
    "ECP_SA": ("BOM-SA-ECP-001", "SA-ECP"),
    "PLC_FG": ("BOM-FG-PLC-001-004", "FG-PLC-001"),
    "PLC_SA": ("BOM-SA-PLC-001", "SA-PLC"),
    "HMI_FG": ("BOM-FG-HMI-001-001", "FG-HMI-001"),
    "HMI_SA": ("BOM-SA-HMI-001", "SA-HMI"),
}

SCENARIO_DEFINITIONS = {
    "M01": "Pesanan pelanggan memicu perencanaan dan produksi.",
    "M02": "Kekurangan material terlihat sebelum produksi dimulai.",
    "M03": "Dua pesanan memakai workstation yang sama dan dijadwalkan ulang.",
    "M04": "Revisi BOM disetujui dan versinya terlacak melalui Maker–Checker.",
    "M05": "Konsumsi aktual melebihi BOM dan varians dihitung.",
    "M06": "Produk gagal inspeksi, ditahan, lalu diputuskan rework atau scrap.",
    "M07": "Produksi selesai sebagian dan sisa Work Order tetap cocok.",
    "M08": "Biaya, stok, pengiriman, invoice, dan margin dapat ditelusuri.",
}

report = {
    "meta": {
        "audit": "CMP FULL SYSTEM AUDIT — READ ONLY",
        "site": SITE,
        "company": COMPANY,
        "company_abbr_expected": COMPANY_ABBR,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "mode": "READ_ONLY",
        "database_write_operations": 0,
        "historical_transactions_modified": False,
        "source": "Live Frappe ORM inspection on the selected site",
    },
    "runtime": {},
    "doctype_schema": {},
    "company_and_accounts": {},
    "master_data": {},
    "workstations_and_operations": {},
    "warehouses": {},
    "quality_control": {},
    "bom_audit": {},
    "inventory_audit": {},
    "transaction_audit": {},
    "security_audit": {},
    "scenario_readiness": {},
    "issues": [],
    "runtime_errors": [],
}

def add_issue(code, severity, message, evidence=None, blocks_setup=True):
    report["issues"].append({
        "code": code,
        "severity": severity,
        "message": message,
        "evidence": evidence or {},
        "blocks_setup": bool(blocks_setup),
    })

def has_doctype(dt):
    try:
        return bool(frappe.db.exists("DocType", dt))
    except Exception:
        return False

def get_meta_fields(dt):
    if not has_doctype(dt):
        return {}
    try:
        meta = frappe.get_meta(dt)
        return {f.fieldname: f for f in meta.fields if getattr(f, "fieldname", None)}
    except Exception as e:
        report["runtime_errors"].append({"area": "get_meta", "doctype": dt, "error": str(e)})
        return {}

def get_rows(dt, wanted=None, filters=None, limit=LIMIT):
    if not has_doctype(dt):
        return []
    try:
        meta_fields = get_meta_fields(dt)
        available = set(meta_fields.keys()) | {
            "name", "owner", "creation", "modified", "modified_by",
            "docstatus", "idx", "parent", "parenttype", "parentfield"
        }
        fields = [f for f in (wanted or ["name"]) if f in available]
        if not fields:
            fields = ["name"]
        safe_filters = {}
        for key, value in (filters or {}).items():
            if key in available:
                safe_filters[key] = value
        rows = frappe.get_all(
            dt,
            filters=safe_filters,
            fields=fields,
            limit_page_length=limit,
            ignore_permissions=True,
        )
        return [dict(r) for r in rows]
    except Exception as e:
        report["runtime_errors"].append({
            "area": "get_rows",
            "doctype": dt,
            "filters": str(filters or {}),
            "error": str(e),
        })
        return []

def count_rows(dt, filters=None):
    if not has_doctype(dt):
        return None
    try:
        return int(frappe.db.count(dt, filters=filters or {}))
    except Exception as e:
        report["runtime_errors"].append({"area": "count", "doctype": dt, "error": str(e)})
        return None

def get_doc_dict(dt, name):
    try:
        if not has_doctype(dt) or not frappe.db.exists(dt, name):
            return None
        return frappe.get_doc(dt, name)
    except Exception as e:
        report["runtime_errors"].append({"area": "get_doc", "doctype": dt, "name": name, "error": str(e)})
        return None

def field_value(doc, field):
    try:
        return doc.get(field)
    except Exception:
        return None

def row_value(row, field, default=None):
    try:
        return row.get(field, default)
    except Exception:
        return default

def exists_record(dt, name):
    if not name or not has_doctype(dt):
        return False
    try:
        return bool(frappe.db.exists(dt, name))
    except Exception:
        return False

def summarize_status(rows):
    status = Counter(str(r.get("status")) for r in rows if r.get("status") is not None)
    docstatus = Counter(str(r.get("docstatus")) for r in rows if r.get("docstatus") is not None)
    return {"rows_read": len(rows), "status": dict(status), "docstatus": dict(docstatus)}

def safe_number(value):
    try:
        return float(value or 0)
    except Exception:
        return 0.0

def add_missing_link(code, message, evidence):
    add_issue(code, "HIGH", message, evidence, True)

def doctype_schema_audit():
    targets = [
        "Company", "Account", "Cost Center", "Customer", "Supplier", "Item",
        "Item Group", "UOM", "Price List", "Item Price", "Item Supplier",
        "Warehouse", "Workstation Type", "Workstation", "Operation",
        "BOM", "BOM Item", "BOM Operation", "Sales Order", "Sales Order Item",
        "Purchase Order", "Purchase Order Item", "Purchase Receipt",
        "Purchase Receipt Item", "Purchase Invoice", "Purchase Invoice Item",
        "Work Order", "Work Order Item", "Job Card", "Job Card Time Log", "Stock Entry",
        "Stock Entry Detail", "Stock Ledger Entry", "Bin", "Material Request",
        "Material Request Item", "Production Plan", "Production Plan Item",
        "Quality Inspection Parameter", "Quality Inspection Parameter Group",
        "Quality Inspection Template", "Item Quality Inspection Parameter",
        "Quality Inspection", "Quality Inspection Reading", "Delivery Note",
        "Delivery Note Item", "Sales Invoice", "Sales Invoice Item", "GL Entry",
        "CMP UAT BOM Change Request", "Workflow", "Workflow Document State",
        "Workflow Transition", "Has Role", "DocPerm", "User",
    ]
    result = {}
    for dt in targets:
        if not has_doctype(dt):
            result[dt] = {"exists": False}
            continue
        fields = get_meta_fields(dt)
        result[dt] = {
            "exists": True,
            "count": count_rows(dt),
            "is_submittable": getattr(frappe.get_meta(dt), "is_submittable", None),
            "istable": getattr(frappe.get_meta(dt), "istable", None),
            "fields": [
                {
                    "fieldname": f,
                    "fieldtype": getattr(meta_field, "fieldtype", None),
                    "options": getattr(meta_field, "options", None),
                    "reqd": getattr(meta_field, "reqd", 0),
                }
                for f, meta_field in fields.items()
            ],
        }
    report["doctype_schema"] = result
    missing_core = [
        dt for dt in [
            "Company", "Account", "Cost Center", "Customer", "Supplier", "Item",
            "Warehouse", "BOM", "Work Order", "Job Card", "Stock Entry",
            "Quality Inspection", "Delivery Note", "Sales Invoice", "Purchase Order",
            "Purchase Receipt", "Purchase Invoice", "Stock Ledger Entry", "Bin",
        ] if not has_doctype(dt)
    ]
    if missing_core:
        add_issue("CORE_DOCTYPE_MISSING", "CRITICAL", "Core ERPNext DocType tidak tersedia.", {"missing": missing_core})

def runtime_audit():
    apps = []
    try:
        apps = frappe.get_installed_apps()
    except Exception as e:
        report["runtime_errors"].append({"area": "installed_apps", "error": str(e)})
    report["runtime"] = {
        "site": SITE,
        "apps": apps,
        "frappe_version": getattr(frappe, "__version__", "unknown"),
        "erpnext_installed": "erpnext" in apps,
        "database_connected": bool(frappe.db and frappe.db.get_value("Company", COMPANY, "name")),
    }
    if SITE != "frontend":
        add_issue("WRONG_SITE", "CRITICAL", "Audit tidak berjalan pada site frontend.", {"actual_site": SITE, "expected_site": "frontend"})

def company_account_audit():
    row = get_rows(
        "Company",
        [
            "name", "abbr", "default_currency", "default_cost_center",
            "default_income_account", "default_expense_account",
            "default_inventory_account", "stock_adjustment_account",
            "stock_received_but_not_billed", "expenses_included_in_valuation",
            "default_warehouse", "default_buying_price_list",
            "default_selling_price_list", "enable_perpetual_inventory",
            "round_off_account", "depreciation_expense_account",
        ],
        {"name": COMPANY},
        10,
    )
    if not row:
        report["company_and_accounts"] = {"company_exists": False}
        add_issue("COMPANY_MISSING", "CRITICAL", "Company target tidak ditemukan.", {"company": COMPANY})
        return
    company = row[0]
    account_names = []
    cost_centers = []
    warehouse_names = []
    for key, value in company.items():
        if value and "account" in key:
            account_names.append((key, value))
        if value and "cost_center" in key:
            cost_centers.append((key, value))
        if value and "warehouse" in key:
            warehouse_names.append((key, value))
    account_checks = []
    for field, account in account_names:
        account_checks.append({
            "field": field,
            "account": account,
            "exists": exists_record("Account", account),
        })
        if not exists_record("Account", account):
            add_issue("COMPANY_ACCOUNT_LINK_MISSING", "HIGH", "Default account Company mengarah ke Account yang tidak ditemukan.", {"field": field, "account": account})
    cc_checks = []
    for field, cc in cost_centers:
        cc_checks.append({"field": field, "cost_center": cc, "exists": exists_record("Cost Center", cc)})
        if not exists_record("Cost Center", cc):
            add_issue("COMPANY_COST_CENTER_MISSING", "HIGH", "Default Cost Center tidak ditemukan.", {"field": field, "cost_center": cc})
    wh_checks = []
    for field, wh in warehouse_names:
        wh_checks.append({"field": field, "warehouse": wh, "exists": exists_record("Warehouse", wh)})
        if not exists_record("Warehouse", wh):
            add_issue("COMPANY_WAREHOUSE_MISSING", "HIGH", "Default Warehouse tidak ditemukan.", {"field": field, "warehouse": wh})
    report["company_and_accounts"] = {
        "company_exists": True,
        "company": company,
        "account_reference_checks": account_checks,
        "cost_center_reference_checks": cc_checks,
        "warehouse_reference_checks": wh_checks,
        "account_count": count_rows("Account", {"company": COMPANY}),
        "cost_center_count": count_rows("Cost Center", {"company": COMPANY}),
    }
    if company.get("abbr") != COMPANY_ABBR:
        add_issue("COMPANY_ABBR_MISMATCH", "HIGH", "Abbreviation Company tidak sesuai dengan site yang telah ditetapkan.", {"actual": company.get("abbr"), "expected": COMPANY_ABBR})

    accounts = get_rows("Account", ["name", "company", "root_type", "account_type", "is_group", "disabled", "account_currency"], {"company": COMPANY}, 10000)
    report["company_and_accounts"]["accounts"] = accounts
    report["company_and_accounts"]["cost_centers"] = get_rows(
        "Cost Center", ["name", "company", "is_group", "disabled", "parent_cost_center"], {"company": COMPANY}, 5000
    )

def master_data_audit():
    specs = {
        "Customer": ["name", "customer_name", "customer_group", "territory", "default_currency", "default_price_list", "disabled"],
        "Supplier": ["name", "supplier_name", "supplier_group", "supplier_type", "default_currency", "default_price_list", "disabled"],
        "Item": ["name", "item_name", "item_group", "stock_uom", "is_stock_item", "is_purchase_item", "is_sales_item", "include_item_in_manufacturing", "disabled", "default_warehouse", "valuation_rate", "standard_rate"],
        "Item Group": ["name", "parent_item_group", "is_group"],
        "UOM": ["name", "must_be_whole_number"],
        "Price List": ["name", "currency", "buying", "selling", "enabled"],
        "Item Price": ["name", "item_code", "price_list", "price_list_rate", "uom", "valid_from", "valid_upto", "supplier", "customer"],
        "Item Supplier": ["name", "parent", "parenttype", "supplier", "supplier_part_no"],
    }
    master = {}
    for dt, fields in specs.items():
        master[dt] = {
            "count": count_rows(dt),
            "records": get_rows(dt, fields, None, 10000 if dt in ("Item", "Item Price", "Item Supplier") else 5000),
        }
    report["master_data"] = master

    def find_named(dt, name_field, exact):
        rows = get_rows(dt, ["name", name_field, "disabled"], None, 10000)
        return [r for r in rows if r.get("name") == exact or r.get(name_field) == exact]

    customer = find_named("Customer", "customer_name", TARGET_CUSTOMER)
    supplier = find_named("Supplier", "supplier_name", TARGET_SUPPLIER)
    fg = find_named("Item", "item_name", TARGET_FG)
    special = find_named("Item", "item_name", SPECIAL_SHORTAGE_ITEM)
    report["master_data"]["critical_records"] = {
        "target_customer": customer,
        "target_supplier": supplier,
        "target_finished_good": fg,
        "special_shortage_item": special,
    }
    if not customer:
        add_issue("TARGET_CUSTOMER_MISSING", "CRITICAL", "Customer untuk transaksi gabungan M01/M02/M08 tidak ditemukan.", {"customer": TARGET_CUSTOMER})
    if not supplier:
        add_issue("TARGET_SUPPLIER_MISSING", "HIGH", "Supplier yang direncanakan untuk pengadaan UAT tidak ditemukan.", {"supplier": TARGET_SUPPLIER})
    if not fg:
        add_issue("TARGET_FG_MISSING", "CRITICAL", "Finished Good target tidak ditemukan.", {"item": TARGET_FG})
    if not special:
        add_issue("SHORTAGE_TEST_ITEM_MISSING", "HIGH", "Item khusus untuk skenario shortage UAT tidak ditemukan.", {"item": SPECIAL_SHORTAGE_ITEM})

    # Validate common Item master links.
    item_rows = master.get("Item", {}).get("records", [])
    for r in item_rows:
        code = r.get("name")
        if r.get("item_group") and not exists_record("Item Group", r["item_group"]):
            add_missing_link("ITEM_GROUP_LINK_MISSING", "Item mengarah ke Item Group yang tidak ditemukan.", {"item": code, "item_group": r["item_group"]})
        if r.get("stock_uom") and not exists_record("UOM", r["stock_uom"]):
            add_missing_link("ITEM_UOM_LINK_MISSING", "Item mengarah ke UOM yang tidak ditemukan.", {"item": code, "uom": r["stock_uom"]})
        if r.get("default_warehouse") and not exists_record("Warehouse", r["default_warehouse"]):
            add_missing_link("ITEM_DEFAULT_WAREHOUSE_MISSING", "Default Warehouse pada Item tidak ditemukan.", {"item": code, "warehouse": r["default_warehouse"]})

    # Validate Item Price links and collect exact target price.
    price_lists = {r.get("name"): r for r in master.get("Price List", {}).get("records", [])}
    item_price_rows = master.get("Item Price", {}).get("records", [])
    item_supplier_rows = master.get("Item Supplier", {}).get("records", [])
    for r in item_supplier_rows:
        if r.get("parent") and not exists_record("Item", r.get("parent")):
            add_missing_link("ITEM_SUPPLIER_PARENT_MISSING", "Relasi Item Supplier memiliki parent Item yang tidak ditemukan.", r)
        if r.get("supplier") and not exists_record("Supplier", r.get("supplier")):
            add_missing_link("ITEM_SUPPLIER_SUPPLIER_MISSING", "Relasi Item Supplier merujuk Supplier yang tidak ditemukan.", r)
    for r in item_price_rows:
        if r.get("item_code") and not exists_record("Item", r["item_code"]):
            add_missing_link("ITEM_PRICE_ITEM_MISSING", "Item Price mengarah ke Item yang tidak ditemukan.", {"item_price": r.get("name"), "item": r.get("item_code")})
        if r.get("price_list") and r["price_list"] not in price_lists:
            add_missing_link("ITEM_PRICE_LIST_MISSING", "Item Price mengarah ke Price List yang tidak ditemukan.", {"item_price": r.get("name"), "price_list": r.get("price_list")})
    report["master_data"]["target_selling_prices"] = [
        r for r in item_price_rows
        if r.get("item_code") == TARGET_FG and price_lists.get(r.get("price_list"), {}).get("selling")
    ]
    report["master_data"]["buying_price_lists"] = [r for r in price_lists.values() if r.get("buying") and r.get("enabled")]
    report["master_data"]["selling_price_lists"] = [r for r in price_lists.values() if r.get("selling") and r.get("enabled")]

def warehouse_audit():
    rows = get_rows(
        "Warehouse",
        ["name", "warehouse_name", "company", "parent_warehouse", "is_group", "disabled", "account", "is_rejected_warehouse"],
        None, 10000,
    )
    by_name = {r.get("name"): r for r in rows}
    uat = []
    for name in UAT_WAREHOUSES:
        r = by_name.get(name)
        uat.append({"name": name, "exists": bool(r), "record": r})
        if not r:
            add_issue("UAT_WAREHOUSE_MISSING", "HIGH", "Gudang UAT yang telah dibuat sebelumnya tidak ditemukan.", {"warehouse": name})
            continue
        if r.get("company") != COMPANY:
            add_issue("UAT_WAREHOUSE_COMPANY_MISMATCH", "HIGH", "Gudang UAT berada pada Company yang salah.", {"warehouse": name, "company": r.get("company")})
        if r.get("disabled"):
            add_issue("UAT_WAREHOUSE_DISABLED", "HIGH", "Gudang UAT dalam kondisi disabled.", {"warehouse": name})
        if r.get("is_group"):
            add_issue("UAT_WAREHOUSE_IS_GROUP", "HIGH", "Gudang UAT transaksi tidak boleh berupa group warehouse.", {"warehouse": name})
        if r.get("account") and not exists_record("Account", r.get("account")):
            add_missing_link("UAT_WAREHOUSE_ACCOUNT_MISSING", "Warehouse UAT memiliki Account yang tidak ditemukan.", {"warehouse": name, "account": r.get("account")})
        if r.get("parent_warehouse") != "All Warehouses - PCMP":
            add_issue("UAT_WAREHOUSE_PARENT", "MEDIUM", "Parent Warehouse UAT berbeda dari struktur yang diharapkan.", {"warehouse": name, "parent": r.get("parent_warehouse")})
        if "Karantina" in name and not r.get("is_rejected_warehouse"):
            add_issue("QUARANTINE_FLAG_MISSING", "MEDIUM", "Warehouse Karantina belum ditandai sebagai rejected warehouse.", {"warehouse": name}, False)
    report["warehouses"] = {
        "total_company_warehouses": count_rows("Warehouse", {"company": COMPANY}),
        "expected_uat_count": len(UAT_WAREHOUSES),
        "uat_warehouses": uat,
        "root_warehouse_exists": exists_record("Warehouse", "All Warehouses - PCMP"),
    }
    if not report["warehouses"]["root_warehouse_exists"]:
        add_issue("WAREHOUSE_ROOT_MISSING", "CRITICAL", "Root Warehouse All Warehouses - PCMP tidak ditemukan.", {})

def workstation_operation_audit():
    ws_rows = get_rows(
        "Workstation",
        ["name", "workstation_type", "disabled", "hour_rate", "hour_rate_company_currency", "production_capacity", "holiday_list", "warehouse"],
        None, 5000,
    )
    ws_by_name = {r.get("name"): r for r in ws_rows}
    ws_results = []
    for name, expected_type in EXPECTED_WORKSTATIONS.items():
        r = ws_by_name.get(name)
        ws_results.append({"name": name, "expected_type": expected_type, "record": r})
        if not r:
            add_issue("WORKSTATION_MISSING", "HIGH", "Workstation wajib tidak ditemukan.", {"workstation": name})
        else:
            if r.get("disabled"):
                add_issue("WORKSTATION_DISABLED", "HIGH", "Workstation wajib disabled.", {"workstation": name})
            if r.get("workstation_type") != expected_type:
                add_issue("WORKSTATION_TYPE_MISMATCH", "HIGH", "Workstation Type tidak sesuai mapping lini.", {"workstation": name, "actual": r.get("workstation_type"), "expected": expected_type})
            if not exists_record("Workstation Type", expected_type):
                add_issue("WORKSTATION_TYPE_MISSING", "HIGH", "Workstation Type yang dirujuk tidak ditemukan.", {"workstation_type": expected_type})
    op_rows = get_rows("Operation", ["name", "workstation", "description", "hour_rate", "hour_rate_company_currency"], None, 5000)
    op_by_name = {r.get("name"): r for r in op_rows}
    op_results = []
    for op, expected_ws in EXPECTED_OPERATIONS.items():
        r = op_by_name.get(op)
        op_results.append({"name": op, "expected_workstation": expected_ws, "record": r})
        if not r:
            add_issue("OPERATION_MISSING", "HIGH", "Operation wajib tidak ditemukan.", {"operation": op})
        elif r.get("workstation") != expected_ws:
            add_issue("OPERATION_WORKSTATION_MISMATCH", "HIGH", "Operation mengarah ke Workstation yang berbeda dari mapping.", {"operation": op, "actual": r.get("workstation"), "expected": expected_ws})
    report["workstations_and_operations"] = {
        "workstation_type_count": count_rows("Workstation Type"),
        "workstations": ws_results,
        "all_workstations": ws_rows,
        "operations": op_results,
        "all_operations": op_rows,
    }

def bom_audit():
    bom_rows = get_rows(
        "BOM",
        ["name", "item", "quantity", "uom", "company", "is_active", "is_default", "docstatus",
         "with_operations", "total_cost", "raw_material_cost", "operating_cost",
         "inspection_required", "quality_inspection_template", "custom_cmp_uat", "custom_cmp_uat_key"],
        None, 10000,
    )
    bom_map = {}
    all_components = []
    all_operations = []
    active_default = defaultdict(list)
    for r in bom_rows:
        name = r.get("name")
        doc = get_doc_dict("BOM", name)
        if not doc:
            continue
        components = []
        for child in (getattr(doc, "items", None) or []):
            d = child.as_dict()
            components.append({
                "item_code": d.get("item_code"),
                "qty": d.get("qty"),
                "uom": d.get("uom"),
                "stock_uom": d.get("stock_uom"),
                "rate": d.get("rate"),
                "amount": d.get("amount"),
                "bom_no": d.get("bom_no"),
                "source_warehouse": d.get("source_warehouse"),
                "operation": d.get("operation"),
                "do_not_explode": d.get("do_not_explode"),
            })
        operations = []
        for child in (getattr(doc, "operations", None) or []):
            d = child.as_dict()
            operations.append({
                "operation": d.get("operation"),
                "workstation": d.get("workstation"),
                "time_in_mins": d.get("time_in_mins"),
                "operating_cost": d.get("operating_cost"),
                "hour_rate": d.get("hour_rate"),
                "sequence_id": d.get("sequence_id"),
            })
        entry = {
            "name": name,
            "item": r.get("item"),
            "quantity": r.get("quantity"),
            "uom": r.get("uom"),
            "company": r.get("company"),
            "is_active": r.get("is_active"),
            "is_default": r.get("is_default"),
            "docstatus": r.get("docstatus"),
            "with_operations": r.get("with_operations"),
            "total_cost": r.get("total_cost"),
            "raw_material_cost": r.get("raw_material_cost"),
            "operating_cost": r.get("operating_cost"),
            "inspection_required": r.get("inspection_required"),
            "quality_inspection_template": r.get("quality_inspection_template"),
            "custom_cmp_uat": r.get("custom_cmp_uat"),
            "custom_cmp_uat_key": r.get("custom_cmp_uat_key"),
            "components": components,
            "operations": operations,
        }
        bom_map[name] = entry
        all_components.extend([dict(x, parent_bom=name) for x in components])
        all_operations.extend([dict(x, parent_bom=name) for x in operations])
        if r.get("is_active") and r.get("is_default"):
            active_default[r.get("item")].append(name)

        if not exists_record("Item", r.get("item")):
            add_missing_link("BOM_PARENT_ITEM_MISSING", "BOM parent item tidak ditemukan.", {"bom": name, "item": r.get("item")})
        if r.get("company") != COMPANY:
            add_issue("BOM_COMPANY_MISMATCH", "HIGH", "BOM menggunakan Company yang salah.", {"bom": name, "company": r.get("company")})
        if safe_number(r.get("quantity")) <= 0:
            add_issue("BOM_OUTPUT_QTY_INVALID", "HIGH", "Kuantitas output BOM harus lebih dari nol.", {"bom": name, "quantity": r.get("quantity")})
        if r.get("is_active") and r.get("is_default") and r.get("docstatus") != 1:
            add_issue("BOM_DEFAULT_NOT_SUBMITTED", "HIGH", "Default BOM aktif belum submitted.", {"bom": name, "docstatus": r.get("docstatus")})
        if r.get("with_operations") and not operations:
            add_issue("BOM_OPERATIONS_MISSING", "HIGH", "BOM mengaktifkan operations tetapi tidak memiliki baris operation.", {"bom": name})
        if safe_number(r.get("total_cost")) <= 0:
            add_issue("BOM_TOTAL_COST_ZERO", "HIGH", "BOM tidak memiliki total cost positif.", {"bom": name, "total_cost": r.get("total_cost")})

    for item, names in active_default.items():
        if len(names) > 1:
            add_issue("MULTIPLE_DEFAULT_BOMS", "HIGH", "Satu Item memiliki lebih dari satu active default BOM.", {"item": item, "boms": names})

    item_codes = {r.get("name") for r in get_rows("Item", ["name"], None, 20000)}
    uoms = {r.get("name") for r in get_rows("UOM", ["name"], None, 5000)}
    price_rows = get_rows("Item Price", ["item_code", "price_list", "price_list_rate", "uom", "supplier"], None, 20000)
    price_list_rows = get_rows("Price List", ["name", "buying", "selling", "enabled"], None, 5000)
    buying_price_lists = {r.get("name") for r in price_list_rows if r.get("buying") and r.get("enabled")}
    positive_price_items = {
        r.get("item_code") for r in price_rows
        if r.get("price_list") in buying_price_lists and safe_number(r.get("price_list_rate")) > 0
    }

    graph = defaultdict(list)
    zero_rate_rows = []
    missing_component_rows = []
    for c in all_components:
        code = c.get("item_code")
        if not code or code not in item_codes:
            missing_component_rows.append(c)
            add_missing_link("BOM_COMPONENT_ITEM_MISSING", "Komponen BOM tidak ditemukan pada Item master.", c)
            continue
        if c.get("uom") and c["uom"] not in uoms:
            add_missing_link("BOM_COMPONENT_UOM_MISSING", "UOM komponen BOM tidak ditemukan.", c)
        if safe_number(c.get("qty")) <= 0:
            add_issue("BOM_COMPONENT_QTY_INVALID", "HIGH", "Kuantitas komponen BOM harus lebih dari nol.", c)
        child_bom = c.get("bom_no")
        if child_bom:
            graph[c.get("parent_bom")].append(child_bom)
            child = bom_map.get(child_bom)
            if not child:
                add_missing_link("BOM_SUBASSEMBLY_BOM_MISSING", "BOM sub-rakitan yang dirujuk tidak ditemukan.", c)
            elif child.get("item") != code:
                add_issue("BOM_SUBASSEMBLY_ITEM_MISMATCH", "HIGH", "BOM sub-rakitan tidak cocok dengan Item komponen.", {"parent_bom": c.get("parent_bom"), "component": code, "child_bom": child_bom, "child_bom_item": child.get("item")})
        elif safe_number(c.get("rate")) <= 0 and code not in positive_price_items and code not in active_default:
            zero_rate_rows.append(c)
            add_issue("BOM_COMPONENT_NO_COST_SOURCE", "HIGH", "Komponen BOM tidak memiliki rate positif, Item Price positif, atau active default sub-BOM.", c)
        elif safe_number(c.get("rate")) <= 0 and code not in active_default:
            zero_rate_rows.append(c)
            add_issue("BOM_COMPONENT_ZERO_RATE", "MEDIUM", "Rate komponen BOM nol; perlu dipastikan costing mengambil harga dari Item Price.", c, False)
        if c.get("source_warehouse") and not exists_record("Warehouse", c.get("source_warehouse")):
            add_missing_link("BOM_SOURCE_WAREHOUSE_MISSING", "Source Warehouse komponen BOM tidak ditemukan.", c)

    # Detect circular BOM references.
    visiting, visited, cycles = set(), set(), []
    def walk(node, path):
        if node in visiting:
            cycles.append(path + [node])
            return
        if node in visited:
            return
        visiting.add(node)
        for child in graph.get(node, []):
            walk(child, path + [node])
        visiting.discard(node)
        visited.add(node)
    for node in list(graph.keys()):
        walk(node, [])
    for cycle in cycles:
        add_issue("BOM_CYCLE", "CRITICAL", "Ditemukan siklus referensi BOM.", {"cycle": cycle})

    # Validate operation and workstation links.
    op_names = {r.get("name") for r in get_rows("Operation", ["name"], None, 5000)}
    ws_names = {r.get("name") for r in get_rows("Workstation", ["name"], None, 5000)}
    for op in all_operations:
        if op.get("operation") and op["operation"] not in op_names:
            add_missing_link("BOM_OPERATION_MISSING", "BOM merujuk Operation yang tidak ditemukan.", op)
        if op.get("workstation") and op["workstation"] not in ws_names:
            add_missing_link("BOM_WORKSTATION_MISSING", "BOM merujuk Workstation yang tidak ditemukan.", op)

    missing_default = []
    for item in get_rows("Item", ["name", "item_group", "is_stock_item", "disabled"], None, 20000):
        code = item.get("name") or ""
        if code.startswith(("FG-", "SA-")) and not item.get("disabled") and not active_default.get(code):
            missing_default.append(code)
    for code in missing_default:
        add_issue("ITEM_DEFAULT_BOM_MISSING", "HIGH", "Finished Good/Sub-assembly aktif belum memiliki active default BOM.", {"item": code})

    # Required source BOMs and exact target BOM.
    source_status = {}
    for lane, (bom_name, item_code) in SOURCE_BOMS.items():
        b = bom_map.get(bom_name)
        source_status[lane] = {
            "expected_bom": bom_name,
            "expected_item": item_code,
            "exists": bool(b),
            "actual_item": b.get("item") if b else None,
            "active": b.get("is_active") if b else None,
            "default": b.get("is_default") if b else None,
            "docstatus": b.get("docstatus") if b else None,
        }
        if not b:
            add_issue("SOURCE_BOM_MISSING", "HIGH", "BOM sumber skenario tidak ditemukan.", {"lane": lane, "bom": bom_name})
        elif b.get("item") != item_code or not b.get("is_active") or not b.get("is_default") or b.get("docstatus") != 1:
            add_issue("SOURCE_BOM_NOT_READY", "HIGH", "BOM sumber skenario tidak sesuai item/status/default yang diharapkan.", {"lane": lane, "record": source_status[lane]})

    # Explode target BOM requirements for the combined M01/M02/M08 order.
    raw_requirements = defaultdict(float)
    explosion_errors = []
    def explode(bom_name, output_qty, path=None):
        path = path or []
        if bom_name in path:
            explosion_errors.append({"cycle": path + [bom_name]})
            return
        b = bom_map.get(bom_name)
        if not b:
            explosion_errors.append({"missing_bom": bom_name})
            return
        base = safe_number(b.get("quantity")) or 1.0
        multiplier = output_qty / base
        for c in b.get("components", []):
            code = c.get("item_code")
            need = safe_number(c.get("qty")) * multiplier
            if not code:
                continue
            child = c.get("bom_no")
            if not child and not c.get("do_not_explode"):
                defaults = active_default.get(code, [])
                if len(defaults) == 1:
                    child = defaults[0]
            if child:
                explode(child, need, path + [bom_name])
            else:
                raw_requirements[code] += need

    if TARGET_BOM in bom_map:
        explode(TARGET_BOM, TARGET_QTY)
    report["bom_audit"] = {
        "bom_count": len(bom_rows),
        "active_default_bom_count": sum(1 for r in bom_rows if r.get("is_active") and r.get("is_default")),
        "bom_records": list(bom_map.values()),
        "source_bom_status": source_status,
        "missing_default_fg_or_sa": missing_default,
        "missing_component_rows": missing_component_rows,
        "zero_rate_component_rows": zero_rate_rows,
        "bom_cycles": cycles,
        "target_combined_order": {
            "customer": TARGET_CUSTOMER,
            "finished_good": TARGET_FG,
            "bom": TARGET_BOM,
            "qty": TARGET_QTY,
            "selling_rate": TARGET_SELLING_RATE,
            "sales_total": TARGET_QTY * TARGET_SELLING_RATE,
            "raw_material_requirements_for_qty_2": dict(raw_requirements),
            "raw_material_requirements_for_qty_6_buffer_3x": {k: v * 3 for k, v in raw_requirements.items()},
            "special_shortage_item": SPECIAL_SHORTAGE_ITEM,
            "special_shortage_item_in_target_bom_explosion": SPECIAL_SHORTAGE_ITEM in raw_requirements,
            "explosion_errors": explosion_errors,
        },
    }
    if TARGET_BOM not in bom_map:
        add_issue("TARGET_ECP_BOM_MISSING", "CRITICAL", "BOM-FG-ECP-004-001 tidak ditemukan.", {"bom": TARGET_BOM})
    elif bom_map[TARGET_BOM].get("item") != TARGET_FG:
        add_issue("TARGET_ECP_BOM_ITEM_MISMATCH", "CRITICAL", "BOM target tidak terhubung ke FG-ECP-004.", {"bom": TARGET_BOM, "actual_item": bom_map[TARGET_BOM].get("item")})
    if explosion_errors:
        add_issue("TARGET_BOM_EXPLOSION_INCOMPLETE", "HIGH", "BOM explosion target tidak lengkap.", {"errors": explosion_errors})
    if SPECIAL_SHORTAGE_ITEM not in raw_requirements:
        add_issue("M02_SHORTAGE_ITEM_NOT_IN_BOM", "HIGH", "Item khusus shortage RM-PCB-ECP-UAT tidak termasuk dalam BOM explosion FG-ECP-004. M02 tidak boleh menguji item ini sebelum BOM UAT disesuaikan.", {"target_bom": TARGET_BOM, "special_item": SPECIAL_SHORTAGE_ITEM})

def inventory_audit():
    bins = get_rows(
        "Bin",
        ["name", "item_code", "warehouse", "actual_qty", "reserved_qty", "ordered_qty", "projected_qty", "valuation_rate", "stock_value"],
        {"warehouse": ["in", UAT_WAREHOUSES]},
        20000,
    )
    sle = get_rows(
        "Stock Ledger Entry",
        ["name", "item_code", "warehouse", "actual_qty", "qty_after_transaction", "valuation_rate", "stock_value_difference", "voucher_type", "voucher_no", "posting_date", "is_cancelled", "docstatus"],
        {"warehouse": ["in", UAT_WAREHOUSES]},
        50000,
    )
    bin_map = {(r.get("item_code"), r.get("warehouse")): r for r in bins}
    ledger_balance = defaultdict(float)
    for r in sle:
        if r.get("is_cancelled"):
            continue
        ledger_balance[(r.get("item_code"), r.get("warehouse"))] += safe_number(r.get("actual_qty"))
    reconciliation = []
    keys = set(bin_map.keys()) | set(ledger_balance.keys())
    for key in sorted(keys):
        bqty = safe_number(bin_map.get(key, {}).get("actual_qty"))
        lqty = ledger_balance.get(key, 0.0)
        delta = bqty - lqty
        reconciliation.append({
            "item_code": key[0], "warehouse": key[1],
            "bin_actual_qty": bqty, "sle_net_actual_qty": lqty, "difference": delta,
        })
        if abs(delta) > 0.0001:
            add_issue("BIN_SLE_MISMATCH", "CRITICAL", "Saldo Bin berbeda dari akumulasi Stock Ledger Entry.", reconciliation[-1])
    negative_bins = []
    projected_negative = []
    for b in bins:
        if safe_number(b.get("actual_qty")) < -0.0001:
            negative_bins.append(b)
            add_issue("NEGATIVE_UAT_STOCK", "CRITICAL", "Stok aktual UAT negatif.", b)
        if safe_number(b.get("projected_qty")) < -0.0001:
            projected_negative.append(b)
            add_issue("NEGATIVE_UAT_PROJECTED", "HIGH", "Projected stock UAT negatif.", b)
    if not bins:
        add_issue("UAT_STOCK_EMPTY", "HIGH", "Belum ada Bin UAT; opening stock UAT belum tersedia.", {"uat_bin_rows": 0})
    report["inventory_audit"] = {
        "uat_bin_rows": len(bins),
        "uat_stock_ledger_rows": len(sle),
        "bins": bins,
        "stock_ledger_entries": sle,
        "bin_vs_sle_reconciliation": reconciliation,
        "negative_actual_bins": negative_bins,
        "negative_projected_bins": projected_negative,
        "opening_stock_exists": bool(bins),
        "stock_reconciliation_docs": get_rows(
            "Stock Reconciliation", ["name", "company", "purpose", "posting_date", "docstatus", "difference_amount"], None, 5000
        ),
    }

def transaction_audit():
    doctypes = [
        "Sales Order", "Purchase Order", "Purchase Receipt", "Purchase Invoice",
        "Work Order", "Job Card", "Stock Entry", "Delivery Note", "Sales Invoice",
        "Material Request", "Production Plan", "Quality Inspection",
    ]
    result = {}
    for dt in doctypes:
        rows = get_rows(dt, ["name", "status", "docstatus", "company", "customer", "supplier",
                             "production_item", "bom_no", "sales_order", "production_plan",
                             "work_order", "operation", "workstation", "purpose", "stock_entry_type",
                             "from_warehouse", "to_warehouse", "source_warehouse", "wip_warehouse", "fg_warehouse",
                             "qty", "produced_qty", "per_delivered", "per_billed",
                             "grand_total", "posting_date", "transaction_date",
                             "planned_start_date", "planned_end_date", "planned_start_time", "planned_end_time"], None, 10000)
        result[dt] = {
            "count": count_rows(dt),
            "summary": summarize_status(rows),
            "records": rows,
        }
    child_specs = {
        "Sales Order Item": ["parent", "parenttype", "item_code", "qty", "rate", "amount", "warehouse", "bom_no", "delivered_qty", "billed_amt"],
        "Purchase Order Item": ["parent", "parenttype", "item_code", "qty", "rate", "amount", "warehouse", "received_qty", "billed_amt"],
        "Purchase Receipt Item": ["parent", "parenttype", "item_code", "qty", "rate", "amount", "warehouse", "purchase_order", "purchase_order_item"],
        "Purchase Invoice Item": ["parent", "parenttype", "item_code", "qty", "rate", "amount", "warehouse", "purchase_order", "purchase_receipt"],
        "Delivery Note Item": ["parent", "parenttype", "item_code", "qty", "rate", "amount", "warehouse", "against_sales_order", "so_detail"],
        "Sales Invoice Item": ["parent", "parenttype", "item_code", "qty", "rate", "amount", "warehouse", "delivery_note", "dn_detail", "sales_order"],
        "Stock Entry Detail": ["parent", "parenttype", "item_code", "qty", "s_warehouse", "t_warehouse", "basic_rate", "amount", "is_finished_item", "bom_no"],
        "Material Request Item": ["parent", "parenttype", "item_code", "qty", "warehouse", "schedule_date"],
        "Job Card Time Log": ["parent", "parenttype", "from_time", "to_time", "time_in_mins", "completed_qty", "operation", "workstation"],
        "Work Order Item": ["parent", "parenttype", "item_code", "required_qty", "transferred_qty", "consumed_qty", "source_warehouse", "operation"],
        "Quality Inspection Reading": ["parent", "parenttype", "specification", "reading_value", "status", "numeric", "min_value", "max_value"],
    }
    child_data = {}
    for dt, fields in child_specs.items():
        child_data[dt] = get_rows(dt, fields, None, 20000)
    result["child_rows"] = child_data

    # Detect actual overlapping Job Card time logs on the same workstation.
    time_logs = child_data.get("Job Card Time Log", [])
    overlaps = []
    parsed_logs = []
    from datetime import datetime as _dt
    for log in time_logs:
        ws = log.get("workstation")
        start = log.get("from_time")
        end = log.get("to_time")
        try:
            start_dt = _dt.fromisoformat(str(start)) if start else None
            end_dt = _dt.fromisoformat(str(end)) if end else None
            if ws and start_dt and end_dt and end_dt > start_dt:
                parsed_logs.append((ws, start_dt, end_dt, log.get("parent"), log))
        except Exception:
            continue
    for i, a in enumerate(parsed_logs):
        for b in parsed_logs[i+1:]:
            if a[0] == b[0] and a[3] != b[3] and a[1] < b[2] and b[1] < a[2]:
                overlaps.append({"workstation": a[0], "job_card_1": a[3], "job_card_2": b[3],
                                 "time_1": [str(a[1]), str(a[2])], "time_2": [str(b[1]), str(b[2])]})
    for overlap in overlaps:
        add_issue("JOB_CARD_WORKSTATION_OVERLAP", "HIGH", "Ditemukan Job Card dengan time log bertabrakan pada Workstation yang sama.", overlap)
    result["job_card_time_log_overlaps"] = overlaps

    # Validate references from key transaction child tables.
    for dt in ["Sales Order Item", "Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item",
               "Delivery Note Item", "Sales Invoice Item", "Stock Entry Detail", "Material Request Item"]:
        for r in child_data.get(dt, []):
            code = r.get("item_code")
            if code and not exists_record("Item", code):
                add_missing_link("TRANSACTION_ITEM_LINK_MISSING", "Baris transaksi merujuk Item yang tidak ada.", {"doctype": dt, "row": r})
            for wh_field in ["warehouse", "s_warehouse", "t_warehouse"]:
                wh = r.get(wh_field)
                if wh and not exists_record("Warehouse", wh):
                    add_missing_link("TRANSACTION_WAREHOUSE_LINK_MISSING", "Baris transaksi merujuk Warehouse yang tidak ada.", {"doctype": dt, "field": wh_field, "row": r})
            for parent_field in ["purchase_order", "purchase_receipt", "against_sales_order", "sales_order"]:
                ref = r.get(parent_field)
                if ref:
                    ref_dt = {
                        "purchase_order": "Purchase Order",
                        "purchase_receipt": "Purchase Receipt",
                        "against_sales_order": "Sales Order",
                        "sales_order": "Sales Order",
                    }.get(parent_field)
                    if ref_dt and not exists_record(ref_dt, ref):
                        add_missing_link("TRANSACTION_SOURCE_DOC_MISSING", "Baris transaksi merujuk dokumen sumber yang tidak ada.", {"doctype": dt, "field": parent_field, "reference": ref})

    # Validate parent headers.
    for r in result.get("Sales Order", {}).get("records", []):
        if r.get("customer") and not exists_record("Customer", r["customer"]):
            add_missing_link("SO_CUSTOMER_MISSING", "Sales Order merujuk Customer yang tidak ada.", {"sales_order": r.get("name"), "customer": r.get("customer")})
    for r in result.get("Purchase Order", {}).get("records", []):
        if r.get("supplier") and not exists_record("Supplier", r["supplier"]):
            add_missing_link("PO_SUPPLIER_MISSING", "Purchase Order merujuk Supplier yang tidak ada.", {"purchase_order": r.get("name"), "supplier": r.get("supplier")})
    for r in result.get("Work Order", {}).get("records", []):
        if r.get("production_item") and not exists_record("Item", r["production_item"]):
            add_missing_link("WO_ITEM_MISSING", "Work Order merujuk Finished Good yang tidak ada.", {"work_order": r.get("name"), "item": r.get("production_item")})
        if r.get("bom_no") and not exists_record("BOM", r["bom_no"]):
            add_missing_link("WO_BOM_MISSING", "Work Order merujuk BOM yang tidak ada.", {"work_order": r.get("name"), "bom": r.get("bom_no")})
        qty = safe_number(r.get("qty"))
        produced = safe_number(r.get("produced_qty"))
        if r.get("status") == "Completed" and qty > 0 and produced + 0.0001 < qty:
            add_issue("WO_COMPLETED_WITH_REMAINDER", "HIGH", "Work Order berstatus Completed tetapi produced_qty masih kurang dari qty.", {"work_order": r.get("name"), "qty": qty, "produced_qty": produced})
        if produced > qty + 0.0001 and qty > 0:
            add_issue("WO_PRODUCED_EXCEEDS_QTY", "HIGH", "Produced quantity melebihi kuantitas Work Order.", {"work_order": r.get("name"), "qty": qty, "produced_qty": produced})
    for r in result.get("Job Card", {}).get("records", []):
        if r.get("work_order") and not exists_record("Work Order", r.get("work_order")):
            add_missing_link("JOB_CARD_WORK_ORDER_MISSING", "Job Card merujuk Work Order yang tidak ditemukan.", {"job_card": r.get("name"), "work_order": r.get("work_order")})
        if r.get("operation") and not exists_record("Operation", r.get("operation")):
            add_missing_link("JOB_CARD_OPERATION_MISSING", "Job Card merujuk Operation yang tidak ditemukan.", {"job_card": r.get("name"), "operation": r.get("operation")})
        if r.get("workstation") and not exists_record("Workstation", r.get("workstation")):
            add_missing_link("JOB_CARD_WORKSTATION_MISSING", "Job Card merujuk Workstation yang tidak ditemukan.", {"job_card": r.get("name"), "workstation": r.get("workstation")})

    target_so = []
    so_headers = result.get("Sales Order", {}).get("records", [])
    so_items = child_data.get("Sales Order Item", [])
    so_by_name = {r.get("name"): r for r in so_headers}
    for item in so_items:
        header = so_by_name.get(item.get("parent"), {})
        if header.get("customer") == TARGET_CUSTOMER and item.get("item_code") == TARGET_FG:
            target_so.append({"header": header, "item": item})
    result["combined_m01_m02_m08_sales_orders"] = target_so
    result["historical_backlog"] = {
        "open_sales_orders": [r for r in so_headers if r.get("status") not in ("Completed", "Cancelled")],
        "open_purchase_orders": [r for r in result.get("Purchase Order", {}).get("records", []) if r.get("status") not in ("Completed", "Cancelled", "Closed")],
    }
    report["transaction_audit"] = result

def security_audit():
    maker = "cmp.uat.maker@example.com"
    checker = "cmp.uat.checker@example.com"
    users = {}
    for email in [maker, checker]:
        u = get_rows("User", ["name", "enabled", "user_type", "first_name", "last_name"], {"name": email}, 5)
        roles = []
        try:
            roles = list(frappe.get_roles(email)) if u else []
        except Exception as e:
            report["runtime_errors"].append({"area": "get_roles", "user": email, "error": str(e)})
        users[email] = {"user_record": u, "roles": roles}
        if not u:
            add_issue("UAT_USER_MISSING", "HIGH", "Akun UAT Maker/Checker tidak ditemukan.", {"user": email})
        elif not u[0].get("enabled"):
            add_issue("UAT_USER_DISABLED", "HIGH", "Akun UAT Maker/Checker disabled.", {"user": email})
    users_distinct = maker.lower() != checker.lower()
    maker_roles = users[maker]["roles"]
    checker_roles = users[checker]["roles"]
    if "CMP UAT Maker" not in maker_roles:
        add_issue("MAKER_ROLE_MISSING", "HIGH", "Akun Maker tidak memiliki role CMP UAT Maker.", {"user": maker, "roles": maker_roles})
    if "CMP UAT Checker" not in checker_roles:
        add_issue("CHECKER_ROLE_MISSING", "HIGH", "Akun Checker tidak memiliki role CMP UAT Checker.", {"user": checker, "roles": checker_roles})
    if set(maker_roles) & {"CMP UAT Checker"}:
        add_issue("MAKER_HAS_CHECKER_ROLE", "CRITICAL", "Maker juga memiliki role Checker.", {"user": maker, "roles": maker_roles})
    if set(checker_roles) & {"CMP UAT Maker"}:
        add_issue("CHECKER_HAS_MAKER_ROLE", "CRITICAL", "Checker juga memiliki role Maker.", {"user": checker, "roles": checker_roles})

    wf_name = "CMP UAT BOM Change Request Approval"
    wf = get_doc_dict("Workflow", wf_name)
    workflow = None
    if wf:
        workflow = {
            "name": wf.name,
            "document_type": wf.document_type,
            "is_active": wf.is_active,
            "workflow_state_field": wf.workflow_state_field,
            "states": [r.as_dict() for r in (getattr(wf, "states", None) or [])],
            "transitions": [r.as_dict() for r in (getattr(wf, "transitions", None) or [])],
        }
    if not wf:
        add_issue("UAT_WORKFLOW_MISSING", "HIGH", "Workflow Maker–Checker UAT tidak ditemukan.", {"workflow": wf_name})
    elif not wf.is_active:
        add_issue("UAT_WORKFLOW_INACTIVE", "HIGH", "Workflow Maker–Checker tidak aktif.", {"workflow": wf_name})

    approve_transitions = []
    submit_transitions = []
    if workflow:
        for t in workflow["transitions"]:
            if t.get("action") == "Approve":
                approve_transitions.append(t)
                if t.get("allow_self_approval"):
                    add_issue("SELF_APPROVAL_ENABLED", "CRITICAL", "Transisi Approve mengizinkan self-approval.", {"transition": t})
            if t.get("action") == "Submit for Approval":
                submit_transitions.append(t)
        if not any(t.get("allowed") == "CMP UAT Checker" and t.get("next_state") == "CMP UAT Approved" for t in approve_transitions):
            add_issue("CHECKER_TRANSITION_INVALID", "HIGH", "Transisi approval tidak dibatasi ke CMP UAT Checker.", {"transitions": approve_transitions})
        if not any(t.get("allowed") == "CMP UAT Maker" and t.get("next_state") == "CMP UAT Pending Approval" for t in submit_transitions):
            add_issue("MAKER_TRANSITION_INVALID", "HIGH", "Transisi Submit for Approval tidak dibatasi ke CMP UAT Maker.", {"transitions": submit_transitions})

    permissions = {}
    for email in [maker, checker]:
        permissions[email] = {}
        for dt in ["CMP UAT BOM Change Request", "BOM", "Work Order", "Stock Entry", "Quality Inspection", "Sales Order", "Purchase Order", "Delivery Note", "Sales Invoice"]:
            permissions[email][dt] = {}
            for ptype in ["read", "create", "write", "submit", "cancel", "delete"]:
                try:
                    permissions[email][dt][ptype] = bool(frappe.has_permission(dt, ptype=ptype, user=email))
                except Exception as e:
                    permissions[email][dt][ptype] = "UNKNOWN: " + str(e)
    # Direct BOM write permission defeats a strict maker-only change-request control.
    if permissions.get(maker, {}).get("BOM", {}).get("write") is True:
        add_issue("MAKER_CAN_DIRECTLY_EDIT_BOM", "CRITICAL", "Maker memiliki hak write langsung pada BOM; workflow Change Request saja tidak mencegah perubahan BOM di luar approval.", {"user": maker, "roles": maker_roles, "effective_bom_write": True})
    if permissions.get(checker, {}).get("BOM", {}).get("write") is True:
        add_issue("CHECKER_CAN_DIRECTLY_EDIT_BOM", "HIGH", "Checker memiliki hak write langsung pada BOM; pastikan perubahan hanya dilakukan setelah approval dan audit trail tersedia.", {"user": checker, "roles": checker_roles, "effective_bom_write": True}, False)

    report["security_audit"] = {
        "users": users,
        "users_distinct": users_distinct,
        "workflow": workflow,
        "effective_permissions": permissions,
        "change_request_doctype": {
            "exists": has_doctype("CMP UAT BOM Change Request"),
            "is_submittable": getattr(frappe.get_meta("CMP UAT BOM Change Request"), "is_submittable", None) if has_doctype("CMP UAT BOM Change Request") else None,
            "fields": [
                {"fieldname": f, "fieldtype": getattr(m, "fieldtype", None), "options": getattr(m, "options", None), "reqd": getattr(m, "reqd", 0)}
                for f, m in get_meta_fields("CMP UAT BOM Change Request").items()
            ],
        },
    }

def quality_audit():
    params = get_rows("Quality Inspection Parameter", ["name", "parameter", "parameter_group", "description"], None, 5000)
    groups = get_rows("Quality Inspection Parameter Group", ["name", "group_name"], None, 5000)
    templates = get_rows("Quality Inspection Template", ["name", "quality_inspection_template_name"], None, 5000)
    template_details = {}
    param_names = {r.get("name") for r in params}
    for t in templates:
        name = t.get("name")
        doc = get_doc_dict("Quality Inspection Template", name)
        rows = []
        if doc:
            for child in (getattr(doc, "item_quality_inspection_parameter", None) or []):
                d = child.as_dict()
                rows.append({
                    "specification": d.get("specification"),
                    "parameter_group": d.get("parameter_group"),
                    "value": d.get("value"),
                    "numeric": d.get("numeric"),
                    "min_value": d.get("min_value"),
                    "max_value": d.get("max_value"),
                    "formula_based_criteria": d.get("formula_based_criteria"),
                })
                if d.get("specification") and d.get("specification") not in param_names:
                    add_issue("QC_TEMPLATE_PARAMETER_MISSING", "HIGH", "QC Template merujuk parameter yang tidak ada.", {"template": name, "parameter": d.get("specification")})
        template_details[name] = {"parameters": rows}
        if not rows:
            add_issue("QC_TEMPLATE_EMPTY", "HIGH", "Quality Inspection Template tidak memiliki parameter.", {"template": name})
    report["quality_control"] = {
        "parameter_count": len(params),
        "parameters": params,
        "parameter_group_count": len(groups),
        "parameter_groups": groups,
        "template_count": len(templates),
        "templates": template_details,
        "inspection_count": count_rows("Quality Inspection"),
        "inspections": get_rows("Quality Inspection", ["name", "inspection_type", "reference_type", "reference_name", "item_code", "status", "docstatus", "quality_inspection_template", "inspected_by", "verified_by"], None, 5000),
    }
    if not templates:
        add_issue("QC_TEMPLATE_NONE", "HIGH", "Tidak ada Quality Inspection Template.", {})
    if not params:
        add_issue("QC_PARAMETER_NONE", "HIGH", "Tidak ada Quality Inspection Parameter.", {})

def accounting_audit():
    gle = get_rows("GL Entry", ["name", "company", "account", "debit", "credit", "voucher_type", "voucher_no", "posting_date", "is_cancelled"], {"company": COMPANY}, 50000)
    active = [r for r in gle if not r.get("is_cancelled")]
    debit = sum(safe_number(r.get("debit")) for r in active)
    credit = sum(safe_number(r.get("credit")) for r in active)
    diff = debit - credit
    if active and abs(diff) > 0.01:
        add_issue("GL_UNBALANCED", "CRITICAL", "Total debit dan credit GL Entry tidak seimbang.", {"debit": debit, "credit": credit, "difference": diff})
    report["accounting_audit"] = {
        "gl_entry_count": len(gle),
        "active_gl_entry_count": len(active),
        "total_debit": debit,
        "total_credit": credit,
        "difference": diff,
        "balanced": abs(diff) <= 0.01 if active else None,
        "gl_entries": gle[:5000],
        "company_perpetual_inventory": report.get("company_and_accounts", {}).get("company", {}).get("enable_perpetual_inventory"),
    }

def scenario_audit():
    bom = report.get("bom_audit", {}).get("target_combined_order", {})
    target_customer_ok = bool(report.get("master_data", {}).get("critical_records", {}).get("target_customer"))
    target_supplier_ok = bool(report.get("master_data", {}).get("critical_records", {}).get("target_supplier"))
    target_fg_ok = bool(report.get("master_data", {}).get("critical_records", {}).get("target_finished_good"))
    target_bom_ok = bool(report.get("bom_audit", {}).get("source_bom_status", {}).get("ECP_FG", {}).get("exists"))
    uat_wh_ok = all(x.get("exists") for x in report.get("warehouses", {}).get("uat_warehouses", []))
    uat_bins = report.get("inventory_audit", {}).get("uat_bin_rows", 0)
    target_prices = report.get("master_data", {}).get("target_selling_prices", [])
    exact_price_item = any(abs(safe_number(x.get("price_list_rate")) - TARGET_SELLING_RATE) < 0.01 for x in target_prices)
    so_matches = report.get("transaction_audit", {}).get("combined_m01_m02_m08_sales_orders", [])
    exact_price_so = any(
        abs(safe_number(x.get("item", {}).get("rate")) - TARGET_SELLING_RATE) < 0.01
        and abs(safe_number(x.get("item", {}).get("qty")) - TARGET_QTY) < 0.0001
        for x in so_matches
    )
    price_confirmed = exact_price_item or exact_price_so
    target_raw = bom.get("raw_material_requirements_for_qty_2", {})
    special_item_in_bom = bom.get("special_shortage_item_in_target_bom_explosion", False)
    m04 = report.get("security_audit", {})
    wf = m04.get("workflow") or {}
    m04_workflow_ok = bool(wf.get("is_active")) and bool(wf.get("states")) and bool(wf.get("transitions"))
    m04_permissions = m04.get("effective_permissions", {})
    maker_email = "cmp.uat.maker@example.com"
    checker_email = "cmp.uat.checker@example.com"
    maker_checker_ok = (
        "CMP UAT Maker" in m04.get("users", {}).get(maker_email, {}).get("roles", [])
        and "CMP UAT Checker" in m04.get("users", {}).get(checker_email, {}).get("roles", [])
        and "CMP UAT Checker" not in m04.get("users", {}).get(maker_email, {}).get("roles", [])
        and "CMP UAT Maker" not in m04.get("users", {}).get(checker_email, {}).get("roles", [])
    )
    m04_direct_edit_blocked = m04_permissions.get(maker_email, {}).get("BOM", {}).get("write") is False

    # Shared workstation candidates from active default BOM operations.
    bom_records = report.get("bom_audit", {}).get("bom_records", [])
    ws_to_items = defaultdict(set)
    for b in bom_records:
        if not b.get("is_active") or not b.get("is_default"):
            continue
        for op in b.get("operations", []):
            ws = op.get("workstation")
            if not ws and op.get("operation"):
                op_rows = get_rows("Operation", ["name", "workstation"], {"name": op.get("operation")}, 2)
                ws = op_rows[0].get("workstation") if op_rows else None
            if ws:
                ws_to_items[ws].add(b.get("item"))
    shared_ws = {ws: sorted(items) for ws, items in ws_to_items.items() if len(items) >= 2}

    qc = report.get("quality_control", {})
    templates = qc.get("templates", {})
    quarantine = [
        x for x in report.get("warehouses", {}).get("uat_warehouses", [])
        if "Karantina" in x.get("name", "") and x.get("exists")
    ]
    qc_ready = bool(templates) and any(v.get("parameters") for v in templates.values()) and bool(quarantine)

    tx = report.get("transaction_audit", {})
    wo_fields = report.get("doctype_schema", {}).get("Work Order", {}).get("fields", [])
    wo_fieldnames = {f.get("fieldname") for f in wo_fields}
    m07_fields = {"qty", "produced_qty", "status"}.issubset(wo_fieldnames)
    se_fields = report.get("doctype_schema", {}).get("Stock Entry", {}).get("fields", [])
    se_fieldnames = {f.get("fieldname") for f in se_fields}
    m05_fields = {"purpose", "work_order"}.issubset(se_fieldnames) and has_doctype("Stock Entry Detail")
    m08_financial = bool(report.get("accounting_audit", {}).get("gl_entry_count") is not None)

    # Candidate evidence for scenarios whose exact item assignment must be selected from live valid records.
    m04_bom = report.get("bom_audit", {}).get("source_bom_status", {}).get("PLC_FG", {})
    m05_cost_candidates = [
        {"bom": b.get("name"), "item": b.get("item"), "total_cost": b.get("total_cost"),
         "component_count": len(b.get("components", [])), "operation_count": len(b.get("operations", []))}
        for b in bom_records if b.get("is_active") and b.get("is_default")
        and len(b.get("components", [])) > 0
        and safe_number(b.get("total_cost")) > 0
    ][:20]
    m06_qc_candidates = [
        {"template": name, "parameter_count": len(value.get("parameters", []))}
        for name, value in templates.items() if value.get("parameters")
    ]

    scenarios = {
        "M01_M02_M08_COMBINED": {
            "design": "Satu Sales Order PT Tirta Investama untuk FG-ECP-004, 2 unit x Rp5.400.000 = Rp10.800.000. M01 order-to-production, M02 shortage visible before production, M08 cost-stock-delivery-invoice-margin traceability.",
            "checks": {
                "customer_exists": target_customer_ok,
                "supplier_exists": target_supplier_ok,
                "finished_good_exists": target_fg_ok,
                "source_bom_exists": target_bom_ok,
                "uat_warehouses_exist": uat_wh_ok,
                "selling_rate_5400000_confirmed": price_confirmed,
                "special_shortage_item_in_bom": special_item_in_bom,
                "uat_opening_stock_present": uat_bins > 0,
                "raw_material_explosion_available": bool(target_raw),
            },
            "execution_status": "NOT_TESTED",
        },
        "M03": {
            "design": SCENARIO_DEFINITIONS["M03"],
            "checks": {
                "workstations_defined": all(x.get("record") for x in report.get("workstations_and_operations", {}).get("workstations", [])),
                "operations_defined": all(x.get("record") for x in report.get("workstations_and_operations", {}).get("operations", [])),
                "shared_workstation_candidates_exist": bool(shared_ws),
                "job_card_doctype_exists": has_doctype("Job Card"),
                "job_card_time_log_doctype_exists": has_doctype("Job Card Time Log"),
            },
            "shared_workstation_candidates": shared_ws,
            "execution_status": "NOT_TESTED",
        },
        "M04": {
            "design": SCENARIO_DEFINITIONS["M04"],
            "target_bom_candidate": m04_bom,
            "checks": {
                "change_request_doctype_exists": has_doctype("CMP UAT BOM Change Request"),
                "active_workflow_exists": m04_workflow_ok,
                "maker_checker_roles_separated": maker_checker_ok,
                "maker_cannot_directly_write_bom": m04_direct_edit_blocked,
                "target_plc_bom_exists": bool(m04_bom.get("exists")),
            },
            "execution_status": "NOT_TESTED",
        },
        "M05": {
            "design": SCENARIO_DEFINITIONS["M05"],
            "candidate_boms_with_costed_components": m05_cost_candidates,
            "checks": {
                "work_order_doctype_exists": has_doctype("Work Order"),
                "stock_entry_doctype_exists": has_doctype("Stock Entry"),
                "required_stock_entry_fields_exist": m05_fields,
                "bom_cost_sources_available": bool(m05_cost_candidates),
            },
            "execution_status": "NOT_TESTED",
        },
        "M06": {
            "design": SCENARIO_DEFINITIONS["M06"],
            "available_qc_templates": m06_qc_candidates,
            "checks": {
                "quality_inspection_doctype_exists": has_doctype("Quality Inspection"),
                "qc_templates_with_parameters_exist": qc_ready,
                "quarantine_warehouses_exist": bool(quarantine),
                "stock_entry_doctype_exists": has_doctype("Stock Entry"),
            },
            "execution_status": "NOT_TESTED",
        },
        "M07": {
            "design": SCENARIO_DEFINITIONS["M07"],
            "checks": {
                "work_order_partial_fields_exist": m07_fields,
                "stock_entry_doctype_exists": has_doctype("Stock Entry"),
                "job_card_doctype_exists": has_doctype("Job Card"),
            },
            "execution_status": "NOT_TESTED",
        },
        "M08": {
            "design": SCENARIO_DEFINITIONS["M08"],
            "checks": {
                "selling_rate_confirmed": price_confirmed,
                "gl_entry_doctype_exists": has_doctype("GL Entry"),
                "delivery_note_doctype_exists": has_doctype("Delivery Note"),
                "sales_invoice_doctype_exists": has_doctype("Sales Invoice"),
                "stock_ledger_doctype_exists": has_doctype("Stock Ledger Entry"),
            },
            "execution_status": "NOT_TESTED",
        },
    }
    for key, scenario in scenarios.items():
        checks = scenario.get("checks", {})
        scenario["preconditions_passed"] = sum(1 for v in checks.values() if v is True)
        scenario["preconditions_total"] = len(checks)
        scenario["precondition_status"] = "PRECHECK_COMPLETE" if checks and all(v is True for v in checks.values()) else "BLOCKED_OR_INCOMPLETE"
        # A read-only audit never claims an actual scenario execution passed.
        scenario["result"] = "BELUM DIUJI DI SITE"
    report["scenario_readiness"] = scenarios

def finalize_report():
    issue_counts = Counter(x.get("severity") for x in report["issues"])
    blocking = [x for x in report["issues"] if x.get("blocks_setup")]
    report["summary"] = {
        "issue_count": len(report["issues"]),
        "critical": issue_counts.get("CRITICAL", 0),
        "high": issue_counts.get("HIGH", 0),
        "medium": issue_counts.get("MEDIUM", 0),
        "info": issue_counts.get("INFO", 0),
        "runtime_error_count": len(report["runtime_errors"]),
        "blocking_issue_count": len(blocking),
        "uat_bins": report.get("inventory_audit", {}).get("uat_bin_rows"),
        "bom_count": report.get("bom_audit", {}).get("bom_count"),
        "historical_transaction_counts": {
            dt: v.get("count") for dt, v in report.get("transaction_audit", {}).items()
            if isinstance(v, dict) and "count" in v
        },
    }
    if report["runtime_errors"]:
        report["decision"] = "AUDIT_INCOMPLETE — ada query/runtime error; jangan jalankan setup."
    elif blocking:
        report["decision"] = "SETUP_BLOCKED — temuan blocking harus diperbaiki sebelum UAT build."
    else:
        report["decision"] = "STRUCTURAL_PRECHECK_CLEAR — tetap BELUM FINAL sampai transaksi M01–M08 diuji langsung."
    report["final_signoff"] = {
        "full_system_read_only_audit": "COMPLETED" if not report["runtime_errors"] else "INCOMPLETE",
        "environment_build_authorized": False,
        "m01_m08_execution": "NOT_TESTED",
        "final_uat_signoff": "NOT_GRANTED",
        "reason": "Audit read-only tidak membuat transaksi uji; final sign-off memerlukan perbaikan terarah dan bukti eksekusi M01–M08.",
    }

def write_outputs():
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)
    lines = [
        "CMP FULL SYSTEM AUDIT — READ ONLY",
        "SITE: " + str(SITE),
        "COMPANY: " + COMPANY,
        "DECISION: " + str(report.get("decision")),
        "SUMMARY: " + json.dumps(report.get("summary", {}), ensure_ascii=False),
        "",
        "ISSUES:",
    ]
    for i in report.get("issues", []):
        lines.append("- [{severity}] {code}: {message} | evidence={evidence}".format(
            severity=i.get("severity"), code=i.get("code"), message=i.get("message"),
            evidence=json.dumps(i.get("evidence", {}), ensure_ascii=False, default=str)
        ))
    lines += ["", "SCENARIO PRECHECK:"]
    for name, s in report.get("scenario_readiness", {}).items():
        lines.append("- {0}: {1}; checks={2}/{3}; execution={4}".format(
            name, s.get("precondition_status"), s.get("preconditions_passed"),
            s.get("preconditions_total"), s.get("execution_status")
        ))
    lines += ["", "READ ONLY: no insert/update/delete/submit/cancel/commit performed."]
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

def main():
    try:
        runtime_audit()
        doctype_schema_audit()
        company_account_audit()
        master_data_audit()
        warehouse_audit()
        workstation_operation_audit()
        bom_audit()
        quality_audit()
        inventory_audit()
        transaction_audit()
        security_audit()
        accounting_audit()
        scenario_audit()
    except Exception as e:
        report["runtime_errors"].append({
            "area": "main",
            "error": str(e),
            "traceback": traceback.format_exc(),
        })
    finally:
        finalize_report()
        write_outputs()
        print("========== CMP FULL SYSTEM AUDIT ==========")
        print("SITE:", SITE)
        print("DECISION:", report.get("decision"))
        print("SUMMARY:", json.dumps(report.get("summary", {}), ensure_ascii=False))
        print("OUTPUT JSON:", OUT_JSON)
        print("OUTPUT TXT:", OUT_TXT)
        print("READ ONLY — NO BUSINESS DOCUMENTS MODIFIED")

main()
