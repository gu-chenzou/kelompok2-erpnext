# -*- coding: utf-8 -*-
"""
CMP UAT environment builder.
Runs only inside the ERPNext/Frappe bench for site `frontend`.
Fail-closed, idempotent by custom_cmp_uat_key. It preserves historical transactions,
source BOMs, Item.default_bom, and production warehouses; only three validated Company
trade/operating account defaults may be aligned to existing live accounts.
"""
import frappe
import json
import os
import math
import inspect
import traceback
from frappe.utils import today, nowtime

COMPANY = "PT Cakrawala Manufaktur Presisi"
OPENING_ACCOUNT = "1171.000 - Pembukaan sementara - PCMP"
INVENTORY_ACCOUNT = "1141.000 - Persediaan Barang - PCMP"
COST_CENTER = "Main - PCMP"
MARKER = "CMP-UAT-ENV-SEED|20261209|V1"
REPORT_JSON = "/tmp/CMP_UAT_ENV_BUILD_REPORT.json"
REPORT_TXT = "/tmp/CMP_UAT_ENV_BUILD_REPORT.txt"

def _fail(message):
    raise RuntimeError(message)

def _close(a, b, tol=0.02):
    return abs(float(a or 0) - float(b or 0)) <= tol

def _json_default(value):
    try:
        return str(value)
    except Exception:
        return repr(value)

def _write_report(report):
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=_json_default)
    lines = [
        "CMP UAT ENVIRONMENT BUILD REPORT",
        "=" * 72,
        "STATUS: " + str(report.get("status")),
        "SITE: " + str(report.get("site")),
        "COMPANY: " + str(report.get("company")),
        "BUILT AT: " + str(report.get("built_at")),
        "",
        "UAT BOMs:"
    ]
    for x in report.get("uat_boms", []):
        lines.append("  {key} -> {name} | item={item} | cost={cost}".format(**x))
    lines += ["", "OPENING STOCK ENTRIES:"]
    for x in report.get("stock_entries", []):
        lines.append("  {lane}: {name} | warehouse={warehouse} | items={items}".format(**x))
    lines += ["", "COMPANY ACCOUNT SETUP:"]
    lines.append(str(report.get("company_account_setup", {})))
    lines += ["", "WORKBOOK BOM RECONCILIATION:"]
    lines.append(str(report.get("workbook_bom_reconciliation", {})))
    lines += ["", "STOCK BUFFER VALIDATION:"]
    for x in report.get("stock_buffer_validation", []):
        lines.append("{lane} | {item_code} | need={scenario_requirement} | factor={buffer_factor} | opening={opening_stock} | shortage_exception={shortage_exception}".format(**x))
    lines += ["", "PERMISSIONS:"]
    for k, v in report.get("permissions", {}).items():
        lines.append("  {}: {}".format(k, v))
    lines += ["", "PRESERVATION CHECKS:"]
    for k, v in report.get("preservation_checks", {}).items():
        lines.append("  {}: {}".format(k, v))
    lines += ["", "SCENARIO STATUS: PREPARED_NOT_EXECUTED"]
    lines += ["M01-M08 business transactions were NOT created or executed by this build."]
    with open(REPORT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

def _meta_fields(doctype):
    meta = frappe.get_meta(doctype)
    return {df.fieldname for df in meta.fields}

def _require_fields(doctype, fields):
    actual = _meta_fields(doctype)
    missing = [x for x in fields if x not in actual]
    if missing:
        _fail("DocType {} missing required fields: {}".format(doctype, ", ".join(missing)))

def _get_price(item_code, uom, price_list, expected=None):
    rows = frappe.get_all(
        "Item Price",
        filters={"item_code": item_code, "price_list": price_list, "uom": uom},
        fields=["name", "price_list_rate", "valid_from", "valid_upto"],
        order_by="valid_from desc"
    )
    day = today()
    valid = []
    for row in rows:
        vf = str(row.valid_from) if row.valid_from else ""
        vu = str(row.valid_upto) if row.valid_upto else ""
        if vf and vf > day:
            continue
        if vu and vu < day:
            continue
        valid.append(row)
    if not valid:
        _fail("No current {} price for {} ({})".format(price_list, item_code, uom))
    latest_date = max([str(x.valid_from or "") for x in valid])
    latest = [x for x in valid if str(x.valid_from or "") == latest_date]
    rates = {round(float(x.price_list_rate or 0), 6) for x in latest}
    if len(rates) != 1:
        _fail("Conflicting current Item Price rates for {} in {}: {}".format(item_code, price_list, sorted(rates)))
    rate = float(next(iter(rates)))
    if rate <= 0:
        _fail("Non-positive Item Price rate for {}".format(item_code))
    if expected is not None and not _close(rate, expected, 0.001):
        _fail("Live Item Price changed for {}: expected {}, found {}".format(item_code, expected, rate))
    return rate

def _get_item(item_code):
    if not frappe.db.exists("Item", item_code):
        _fail("Required Item missing: " + item_code)
    row = frappe.db.get_value(
        "Item", item_code,
        ["item_code", "stock_uom", "is_stock_item", "disabled", "valuation_method"],
        as_dict=True
    )
    if row.disabled or not row.is_stock_item:
        _fail("Required stock Item is disabled/non-stock: " + item_code)
    return row

def _source_signature(doc):
    parent_data = doc.as_dict()
    for key in ["doctype", "items", "operations", "secondary_items", "exploded_items", "__islocal", "__unsaved"]:
        parent_data.pop(key, None)
    parent_data = {k:v for k,v in parent_data.items() if not str(k).startswith("__")}

    def child_snapshot(row):
        data = row.as_dict()
        for key in ["doctype", "parent", "parenttype", "parentfield", "__islocal", "__unsaved"]:
            data.pop(key, None)
        return {k:v for k,v in data.items() if not str(k).startswith("__")}

    return {
        "parent_fields": parent_data,
        "components": [child_snapshot(r) for r in sorted(doc.items, key=lambda x: int(x.idx or 0))],
        "operations": [child_snapshot(r) for r in sorted(doc.operations, key=lambda x: int(x.idx or 0))],
        "secondary_items": [child_snapshot(r) for r in sorted(getattr(doc, "secondary_items", []) or [], key=lambda x: int(x.idx or 0))],
        "exploded_items": [child_snapshot(r) for r in sorted(getattr(doc, "exploded_items", []) or [], key=lambda x: int(x.idx or 0))]
    }

def _validate_source_bom(defn, price_list):
    name = defn["source_bom"]
    if not frappe.db.exists("BOM", name):
        _fail("Live source BOM missing: " + name)
    doc = frappe.get_doc("BOM", name)
    if doc.docstatus != 1 or not doc.is_active or not doc.is_default:
        _fail("Source BOM is not submitted/active/default: " + name)
    if doc.item != defn["item"] or doc.company != COMPANY:
        _fail("Source BOM item/company mismatch: " + name)
    if getattr(doc, "secondary_items", None):
        if len(doc.secondary_items):
            _fail("Selected source BOM has secondary/scrap items not included in this controlled UAT clone: " + name)
    for op_row in doc.operations:
        if op_row.get("bom_no"):
            _fail("Selected source BOM has operation-level BOM links requiring a dedicated UAT mapping: " + name)
    actual_components = sorted([
        {"item_code": r.item_code, "qty": float(r.qty or 0), "uom": r.uom, "operation": r.operation or ""}
        for r in doc.items
    ], key=lambda x: x["item_code"])
    expected_components = sorted(defn["expected_components"], key=lambda x: x["item_code"])
    if actual_components != expected_components:
        _fail("Live BOM components changed since audit for {}. Expected {} / actual {}".format(
            name, expected_components, actual_components
        ))
    actual_ops = sorted([
        {"operation": r.operation, "sequence_id": int(r.sequence_id or 0),
         "workstation": r.workstation, "time_in_mins": float(r.time_in_mins or 0),
         "hour_rate": float(r.hour_rate or 0)}
        for r in doc.operations
    ], key=lambda x: x["sequence_id"])
    expected_ops = sorted(defn["expected_operations"], key=lambda x: x["sequence_id"])
    if len(actual_ops) != len(expected_ops):
        _fail("Live BOM operation count changed for " + name)
    for a, e in zip(actual_ops, expected_ops):
        if (a["operation"], a["sequence_id"], a["workstation"]) != (e["operation"], e["sequence_id"], e["workstation"]):
            _fail("Live BOM operation reference changed for {}: {}".format(name, a))
        if not _close(a["time_in_mins"], e["time_in_mins"]) or not _close(a["hour_rate"], e["hour_rate"]):
            _fail("Live BOM operation time/rate changed for {}: {}".format(name, a))
        if not frappe.db.exists("Operation", a["operation"]):
            _fail("Operation missing: " + str(a["operation"]))
        ws = frappe.db.get_value("Workstation", a["workstation"], ["disabled", "production_capacity"], as_dict=True)
        if not ws or ws.disabled:
            _fail("Workstation missing/disabled: " + str(a["workstation"]))
    for comp in doc.items:
        item = _get_item(comp.item_code)
        if item.stock_uom != comp.uom:
            _fail("Source BOM UOM mismatch {}: BOM={} Item={}".format(comp.item_code, comp.uom, item.stock_uom))
        if not comp.item_code.startswith("SA-"):
            _get_price(comp.item_code, comp.uom, price_list)
    return doc

def _validate_template(template_name, expected):
    if not frappe.db.exists("Quality Inspection Template", template_name):
        _fail("Quality Inspection Template missing: " + template_name)
    doc = frappe.get_doc("Quality Inspection Template", template_name)
    rows = getattr(doc, "item_quality_inspection_parameter", []) or []
    matches = [r for r in rows if r.specification == expected["parameter"]]
    if len(matches) != 1:
        _fail("QC template {} must contain exactly one {} parameter".format(template_name, expected["parameter"]))
    row = matches[0]
    if not _close(row.min_value, expected["min_value"]) or not _close(row.max_value, expected["max_value"]):
        _fail("QC template range changed for {}: {}-{}".format(template_name, row.min_value, row.max_value))

def _get_company_snapshot():
    fields = [
        "abbr", "default_currency", "default_income_account", "default_expense_account",
        "default_inventory_account", "stock_adjustment_account", "default_warehouse",
        "enable_perpetual_inventory", "round_off_account", "default_receivable_account",
        "default_payable_account", "default_cost_center", "default_operating_cost_account"
    ]
    available = _meta_fields("Company")
    fields = [x for x in fields if x in available]
    return frappe.db.get_value("Company", COMPANY, fields, as_dict=True)

def _get_transaction_names():
    doctypes = [
        "Sales Order", "Purchase Order", "Purchase Receipt", "Purchase Invoice",
        "Work Order", "Job Card", "Stock Entry", "Delivery Note", "Sales Invoice"
    ]
    result = {}
    for dt in doctypes:
        if frappe.db.table_exists("tab" + dt):
            meta = frappe.get_meta(dt)
            fields = ["name", "docstatus"]
            if meta.has_field("status"):
                fields.append("status")
            if meta.has_field("modified"):
                fields.append("modified")
            rows = frappe.get_all(dt, fields=fields)
            result[dt] = {
                row.name: {field: row.get(field) for field in fields if field != "name"}
                for row in rows
            }
    return result

def _get_ledger_snapshot():
    result = {}
    for dt, fields in [
        ("GL Entry", ["name", "voucher_type", "voucher_no", "debit", "credit", "is_cancelled"]),
        ("Stock Ledger Entry", ["name", "voucher_type", "voucher_no", "item_code", "warehouse",
                                "actual_qty", "stock_value_difference", "is_cancelled"])
    ]:
        if not frappe.db.table_exists("tab" + dt):
            result[dt] = {}
            continue
        meta = frappe.get_meta(dt)
        use_fields = [x for x in fields if x == "name" or meta.has_field(x)]
        rows = frappe.get_all(dt, fields=use_fields)
        result[dt] = {
            row.name: {field: row.get(field) for field in use_fields if field != "name"}
            for row in rows
        }
    return result

def _get_source_bom_snapshots(manifest):
    result = {}
    for d in manifest["source_boms"]:
        doc = frappe.get_doc("BOM", d["source_bom"])
        result[d["source_bom"]] = _source_signature(doc)
    return result

def _get_item_default_boms(manifest):
    items = sorted({d["item"] for d in manifest["source_boms"]})
    return {item: frappe.db.get_value("Item", item, "default_bom") for item in items}

def _get_uat_bins(warehouses):
    rows = frappe.get_all(
        "Bin",
        filters={"warehouse": ["in", warehouses]},
        fields=["item_code", "warehouse", "actual_qty", "projected_qty", "valuation_rate"]
    )
    return rows

def _validate_stock_buffer(manifest):
    defs_by_item = {d["item"]: d for d in manifest["source_boms"]}
    requirements = {}
    for fg_item, fg_qty in manifest["scenario_quantities"].items():
        if fg_item not in defs_by_item:
            _fail("Scenario quantity references missing UAT BOM: " + fg_item)
        d = defs_by_item[fg_item]
        lane = d["lane"]
        for comp in d["expected_components"]:
            if comp["item_code"].startswith("SA-"):
                if comp["item_code"] not in defs_by_item:
                    _fail("Scenario BOM references missing SA definition: " + comp["item_code"])
                sa_def = defs_by_item[comp["item_code"]]
                for raw in sa_def["expected_components"]:
                    override = next((
                        x for x in manifest.get("component_overrides", [])
                        if x["source_bom_item"] == comp["item_code"]
                        and x["source_component"] == raw["item_code"]
                    ), None)
                    item_code = override["uat_component"] if override else raw["item_code"]
                    key = (lane, item_code)
                    requirements[key] = requirements.get(key, 0.0) + (
                        float(fg_qty) * float(comp["qty"]) * float(raw["qty"])
                    )
            else:
                key = (lane, comp["item_code"])
                requirements[key] = requirements.get(key, 0.0) + float(fg_qty) * float(comp["qty"])

    for extra in manifest.get("scenario_extra_consumption", []):
        key = (extra["lane"], extra["item_code"])
        requirements[key] = requirements.get(key, 0.0) + float(extra["qty"])

    factor = float(manifest["buffer_factor"])
    shortage_item = manifest["shortage_item"]
    summary = []
    for lane, rows in manifest["stock_seed"].items():
        expected_items = {item for (req_lane, item) in requirements if req_lane == lane}
        for item_code in expected_items:
            need = float(requirements[(lane, item_code)])
            expected_stock = 0.0 if item_code == shortage_item else need * factor
            actual_stock = float(rows.get(item_code, -1))
            if actual_stock < 0 or not _close(actual_stock, expected_stock, 0.0001):
                _fail("UAT stock buffer mismatch {} / {}: need={}, factor={}, expected_stock={}, manifest_stock={}".format(
                    lane, item_code, need, factor, expected_stock, actual_stock
                ))
            summary.append({
                "lane":lane, "item_code":item_code, "scenario_requirement":need,
                "buffer_factor":factor, "opening_stock":actual_stock,
                "shortage_exception":item_code == shortage_item
            })
        for item_code, actual_stock in rows.items():
            if item_code not in expected_items and float(actual_stock) != 0:
                _fail("UAT stock seed contains unused positive stock {} / {}".format(lane, item_code))
    return summary

def _validate_static(manifest):
    if frappe.local.site != manifest["site"]:
        _fail("Wrong Frappe site context: expected {}, got {}".format(manifest["site"], frappe.local.site))
    if not frappe.db.exists("Company", COMPANY):
        _fail("Company missing: " + COMPANY)
    company = _get_company_snapshot()
    if company.abbr != "PCMP" or company.default_currency != "IDR":
        _fail("Company abbreviation/currency mismatch: {}".format(company))
    if not int(company.get("enable_perpetual_inventory") or 0):
        _fail("Perpetual Inventory is disabled; UAT stock/GL reconciliation cannot be validated")
    if company.default_inventory_account != INVENTORY_ACCOUNT:
        _fail("Company default inventory account changed/mismatch: {}".format(company.default_inventory_account))
    company_meta = frappe.get_meta("Company")
    target_specs = {
        "default_receivable_account": ("Asset", "Receivable"),
        "default_payable_account": ("Liability", "Payable"),
        "default_operating_cost_account": ("Expense", "Expenses Included In Valuation")
    }
    for fieldname, (root_type, account_type) in target_specs.items():
        if not company_meta.has_field(fieldname):
            _fail("Company.{} field is unavailable".format(fieldname))
        account_name = manifest["company_account_targets"][fieldname]
        if not frappe.db.exists("Account", account_name):
            _fail("Required live Company account target missing: " + account_name)
        account_row = frappe.db.get_value(
            "Account", account_name,
            ["company", "is_group", "disabled", "root_type", "account_type", "account_currency"],
            as_dict=True
        )
        if (not account_row or account_row.company != COMPANY or account_row.is_group or account_row.disabled
            or account_row.root_type != root_type or account_row.account_type != account_type
            or account_row.account_currency != "IDR"):
            _fail("Company account target failed live validation for {}: {}".format(fieldname, account_name))
    account_rows = {}
    for account in [OPENING_ACCOUNT, INVENTORY_ACCOUNT]:
        if not frappe.db.exists("Account", account):
            _fail("Required account missing: " + account)
        a = frappe.db.get_value(
            "Account", account,
            ["company", "is_group", "disabled", "account_type", "report_type"], as_dict=True
        )
        if a.company != COMPANY or a.is_group or a.disabled:
            _fail("Required account is not a valid active leaf account: " + account)
        account_rows[account] = a
    if account_rows[INVENTORY_ACCOUNT].account_type != "Stock":
        _fail("Company inventory account is not Account Type Stock")
    if account_rows[OPENING_ACCOUNT].report_type == "Profit and Loss" or account_rows[OPENING_ACCOUNT].account_type == "Stock":
        _fail("Opening difference account must be a Balance Sheet non-Stock account")
    scrap_account = manifest["scrap_expense_account"]
    if not frappe.db.exists("Account", scrap_account):
        _fail("UAT scrap expense account missing: " + scrap_account)
    scrap_acc = frappe.db.get_value(
        "Account", scrap_account,
        ["company", "is_group", "disabled", "root_type", "account_type", "account_currency"],
        as_dict=True
    )
    if (not scrap_acc or scrap_acc.company != COMPANY or scrap_acc.is_group or scrap_acc.disabled
        or scrap_acc.root_type != "Expense" or scrap_acc.account_type != "Expense Account"
        or scrap_acc.account_currency != "IDR"):
        _fail("UAT scrap expense account is not a valid active IDR Expense Account")
    for fieldname in ["default_income_account", "default_expense_account"]:
        account_name = company.get(fieldname)
        if not account_name or not frappe.db.exists("Account", account_name):
            _fail("Company {} is blank or references a missing Account".format(fieldname))
        a = frappe.db.get_value("Account", account_name, ["company", "is_group", "disabled"], as_dict=True)
        if a.company != COMPANY or a.is_group or a.disabled:
            _fail("Company {} is not a valid active leaf Account".format(fieldname))
    if not frappe.db.exists("Cost Center", COST_CENTER):
        _fail("Cost Center missing: " + COST_CENTER)
    if not frappe.db.exists("Stock Entry Type", "Material Receipt"):
        _fail("Stock Entry Type Material Receipt missing")
    pl = frappe.db.get_value("Price List", manifest["buying_price_list"], ["buying", "enabled", "currency"], as_dict=True)
    if not pl or not pl.buying or not pl.enabled or pl.currency != "IDR":
        _fail("CMP Buying price list is not enabled/buying/IDR")
    selling_pl = frappe.db.get_value("Price List", manifest["selling_price_list"], ["selling", "enabled", "currency"], as_dict=True)
    if not selling_pl or not selling_pl.selling or not selling_pl.enabled or selling_pl.currency != "IDR":
        _fail("CMP Selling price list is not enabled/selling/IDR")
    for item_code, expected_rate in manifest["expected_sales_prices"].items():
        item = _get_item(item_code)
        if item.stock_uom != "Nos":
            _fail("Sales test item must use Nos stock UOM: " + item_code)
        _get_price(item_code, "Nos", manifest["selling_price_list"], expected_rate)
    target_item = _get_item(manifest["target_sales_item"])
    if target_item.stock_uom != "Nos":
        _fail("FG-ECP-004 stock UOM changed; target sales price UOM assumption is invalid")
    customer = frappe.db.get_value("Customer", manifest["target_customer"], ["disabled"], as_dict=True)
    supplier = frappe.db.get_value("Supplier", manifest["target_supplier"], ["disabled"], as_dict=True)
    if not customer or customer.disabled:
        _fail("Target customer missing/disabled")
    if not supplier or supplier.disabled:
        _fail("Target supplier missing/disabled")
    if not frappe.db.exists("Item Supplier", {"parent": manifest["shortage_item"], "supplier": manifest["target_supplier"]}):
        _fail("Target supplier is not linked to the real M02 shortage Item")
    selling = _get_price(manifest["target_sales_item"], "Nos", manifest["selling_price_list"], manifest["target_sales_rate"])
    if not _close(selling, manifest["target_sales_rate"], 0.001):
        _fail("Target selling price mismatch")
    # Check UAT warehouses and company ownership.
    all_wh = []
    for lane, ws in manifest["warehouses"].items():
        for field in ["rm", "wip", "fg", "quarantine"]:
            name = ws[field]
            all_wh.append(name)
            if not frappe.db.exists("Warehouse", name):
                _fail("Required UAT warehouse missing: " + name)
            row = frappe.db.get_value("Warehouse", name, ["company", "is_group", "disabled", "account"], as_dict=True)
            if row.company != COMPANY or row.is_group or row.disabled:
                _fail("Invalid UAT warehouse: " + name)
            if row.account and row.account != INVENTORY_ACCOUNT:
                _fail("UAT warehouse has unexpected account override: {} -> {}".format(name, row.account))
    if not frappe.db.exists("Warehouse", manifest["scrap_warehouse"]):
        _fail("UAT Scrap warehouse missing")
    scrap = frappe.db.get_value("Warehouse", manifest["scrap_warehouse"], ["company", "is_group", "disabled", "account"], as_dict=True)
    if scrap.company != COMPANY or scrap.is_group or scrap.disabled:
        _fail("Invalid UAT Scrap warehouse")
    if scrap.account and scrap.account != INVENTORY_ACCOUNT:
        _fail("UAT Scrap warehouse has unexpected account override")
    # Check all seed materials and their live Item Price. Zero is allowed only for the
    # intentionally-short M02 item; it must not be included in an opening Stock Entry.
    for lane, rows in manifest["stock_seed"].items():
        for item_code, qty in rows.items():
            item = _get_item(item_code)
            if item.stock_uom not in ("Nos", "Meter"):
                _fail("Unexpected stock UOM for {}: {}".format(item_code, item.stock_uom))
            exp = manifest["expected_prices"].get(item_code)
            if not exp or exp["uom"] != item.stock_uom:
                _fail("Missing/mismatched expected price/UOM for " + item_code)
            item_price_list = exp.get("price_list", manifest["buying_price_list"])
            _get_price(item_code, item.stock_uom, item_price_list, exp["rate"])
            if float(qty) < 0 or (float(qty) == 0 and item_code != manifest["shortage_item"]):
                _fail("Invalid seed stock quantity for " + item_code)
    shortage_item = _get_item(manifest["shortage_item"])
    if shortage_item.stock_uom != "Nos":
        _fail("M02 shortage item must use stock UOM Nos")
    shortage_bins = frappe.get_all(
        "Bin", filters={"item_code": manifest["shortage_item"]},
        fields=["warehouse", "actual_qty", "projected_qty"]
    )
    if not frappe.db.exists("Item Supplier", {
        "parent": manifest["shortage_item"],
        "parenttype": "Item",
        "supplier": manifest["target_supplier"]
    }):
        _fail("M02 shortage item has no verified Item Supplier mapping to target supplier")
    uat_buying = frappe.db.get_value(
        "Price List", manifest["shortage_price_list"],
        ["buying", "enabled", "currency"], as_dict=True
    )
    if not uat_buying or not uat_buying.buying or not uat_buying.enabled or uat_buying.currency != "IDR":
        _fail("CMP UAT Buying price list is not enabled/buying/IDR")
    # Verify all source BOMs exactly match the audited live snapshot.
    source_docs = {}
    for d in manifest["source_boms"]:
        source_docs[d["item"]] = _validate_source_bom(d, manifest["buying_price_list"])
    stock_buffer_validation = _validate_stock_buffer(manifest)
    # Every raw component in the UAT BOM graph must have a verified live price and an explicit
    # UAT lane stock row. Subassembly components are supplied by their child UAT BOM.
    for d in manifest["source_boms"]:
        for comp in d["expected_components"]:
            if comp["item_code"].startswith("SA-"):
                continue
            override = next((
                x for x in manifest.get("component_overrides", [])
                if x["source_bom_item"] == d["item"] and x["source_component"] == comp["item_code"]
            ), None)
            uat_code = override["uat_component"] if override else comp["item_code"]
            if uat_code not in manifest["expected_prices"]:
                _fail("No verified Item Price definition for UAT BOM raw component " + uat_code)
            if uat_code not in manifest["stock_seed"][d["lane"]]:
                _fail("No UAT opening stock row for raw component {} in lane {}".format(uat_code, d["lane"]))
    # Ensure each test FG subassembly component can be linked to the UAT SA BOM.
    sa_items = {d["item"] for d in manifest["source_boms"] if d["kind"] == "SA"}
    for d in manifest["source_boms"]:
        if d["kind"] == "FG":
            for c in d["expected_components"]:
                if c["item_code"].startswith("SA-") and c["item_code"] not in sa_items:
                    _fail("UAT SA BOM definition missing for " + c["item_code"])
    # M02 is a dedicated UAT-only substitution. The production BOM keeps RM-PCB-ECP;
    # only the UAT copy of SA-ECP uses RM-PCB-ECP-UAT with zero opening stock.
    target_fg = next(x for x in manifest["source_boms"] if x["item"] == manifest["target_sales_item"])
    fg_sa = next((x for x in target_fg["expected_components"] if x["item_code"] == "SA-ECP"), None)
    sa_def = next(x for x in manifest["source_boms"] if x["item"] == "SA-ECP")
    source_pcb = next((x for x in sa_def["expected_components"] if x["item_code"] == "RM-PCB-ECP"), None)
    override = next((
        x for x in manifest.get("component_overrides", [])
        if x["source_bom_item"] == "SA-ECP" and x["source_component"] == "RM-PCB-ECP"
        and x["uat_component"] == manifest["shortage_item"]
    ), None)
    if not fg_sa or not source_pcb or not override:
        _fail("M02 UAT substitution is not reconciled to the live FG-ECP-004 -> SA-ECP source BOM")
    if (not _close(float(source_pcb["qty"]), float(override["qty_per_bom"]), 0.0001)
        or source_pcb["uom"] != override["uom"]):
        _fail("M02 UAT substitution qty/UOM differs from the live source component")
    required_shortage = float(fg_sa["qty"]) * float(override["qty_per_bom"]) * float(manifest["target_sales_qty"])
    if not _close(required_shortage, manifest["shortage_qty_required"], 0.0001):
        _fail("M02 shortage requirement mismatch: expected {}, manifest {}".format(required_shortage, manifest["shortage_qty_required"]))
    if not _close(manifest["shortage_opening_qty"], 0, 0.0001) or not _close(manifest["shortage_receipt_qty"], required_shortage, 0.0001):
        _fail("M02 must start with zero UAT PCB stock and purchase exactly the shortage quantity")
    if manifest["shortage_item"] in [c["item_code"] for d in manifest["source_boms"] for c in d["expected_components"]]:
        _fail("M02 UAT shortage item must remain out of all production/source BOMs")
    if manifest["excluded_orphan_item"] != manifest["shortage_item"]:
        _fail("M02 shortage item and excluded source-BOM item are inconsistent")
    # Workstation capacity is a real one-machine bottleneck for M03.
    ws03 = frappe.db.get_value("Workstation", "WS03", ["disabled", "production_capacity"], as_dict=True)
    if not ws03 or ws03.disabled or int(ws03.production_capacity or 0) != 1:
        _fail("WS03 must exist, be enabled, and have production_capacity=1")
    # QC templates used by M06 and the optional M02 incoming inspection.
    for name, expected in manifest["quality_templates"].items():
        _validate_template(name, expected)
    # Required doctypes and fields: fail before any write if the live schema differs.
    required = {
        "Custom DocPerm": ["role", "permlevel", "if_owner"],
        "BOM": ["item", "company", "quantity", "uom", "items", "operations", "is_active", "is_default",
                "custom_cmp_uat", "custom_cmp_uat_key", "rm_cost_as_per", "buying_price_list",
                "default_source_warehouse", "default_target_warehouse", "set_rate_of_sub_assembly_item_based_on_bom",
                "inspection_required", "quality_inspection_template", "currency", "conversion_rate"],
        "BOM Item": ["item_code", "qty", "uom", "rate", "amount", "source_warehouse", "bom_no",
                     "do_not_explode", "is_sub_assembly_item", "include_item_in_manufacturing"],
        "BOM Operation": ["operation", "sequence_id", "workstation", "time_in_mins", "hour_rate",
                          "source_warehouse", "wip_warehouse", "fg_warehouse"],
        "BOM Explosion Item": ["item_code", "stock_qty", "rate"],
        "Stock Entry": ["company", "stock_entry_type", "purpose", "posting_date", "posting_time",
                        "set_posting_time", "is_opening", "to_warehouse", "cost_center", "items", "remarks"],
        "Stock Entry Detail": ["item_code", "qty", "uom", "stock_uom", "conversion_factor", "transfer_qty",
                               "t_warehouse", "basic_rate", "allow_zero_valuation_rate", "expense_account", "cost_center"],
        "Warehouse": ["company", "is_group", "is_rejected_warehouse"],
        "CMP UAT BOM Change Request": ["workflow_state", "request_title", "target_bom", "item",
                                        "change_reason", "old_wire_qty_m", "new_wire_qty_m"],
        "Workflow": ["document_type", "is_active", "states", "transitions", "workflow_state_field"],
        "Workflow Transition": ["state", "action", "allowed", "allow_self_approval"],
        "Workflow Document State": ["state", "allow_edit", "doc_status"],
        "User": ["roles", "enabled"],
        "Company": ["default_operating_cost_account"],
        "DocType": ["permissions"]
    }
    for dt, fields in required.items():
        if not frappe.db.exists("DocType", dt):
            _fail("Required DocType missing: " + dt)
        _require_fields(dt, fields)
    rm_field = frappe.get_meta("BOM").get_field("rm_cost_as_per")
    if not rm_field or "Price List" not in str(rm_field.options or ""):
        _fail("BOM.rm_cost_as_per does not support Price List costing")
    purpose_field = frappe.get_meta("Stock Entry").get_field("purpose")
    if not purpose_field or "Material Receipt" not in str(purpose_field.options or ""):
        _fail("Stock Entry purpose does not support Material Receipt")
    # Critical APIs must be present before any write is attempted.
    probe = frappe.new_doc("BOM")
    if not callable(getattr(probe, "calculate_cost", None)):
        _fail("ERPNext BOM.calculate_cost() unavailable; no changes made")
    import frappe.permissions as permissions
    if (not callable(getattr(permissions, "add_permission", None))
        or not callable(getattr(permissions, "setup_custom_perms", None))
        or not callable(getattr(permissions, "get_role_permissions", None))):
        _fail("Frappe Custom DocPerm APIs unavailable; no changes made")
    from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
    if not callable(validate_permissions_for_doctype):
        _fail("Frappe permission validator unavailable; no changes made")
    if not callable(getattr(frappe, "has_permission", None)):
        _fail("Frappe permission checker unavailable; no changes made")
    # UAT roles/users/workflow must exist.
    roles = manifest["roles"]
    for role in [roles["maker_role"], roles["checker_role"], roles["remove_role"]]:
        if not frappe.db.exists("Role", role):
            _fail("Required Role missing: " + role)
    for email in [roles["maker_user"], roles["checker_user"]]:
        if not frappe.db.exists("User", email):
            _fail("Required UAT user missing: " + email)
        if not frappe.db.get_value("User", email, "enabled"):
            _fail("UAT user disabled: " + email)
    if roles["maker_role"] not in frappe.get_roles(roles["maker_user"]):
        _fail("Maker user is not assigned the CMP UAT Maker role")
    if roles["checker_role"] not in frappe.get_roles(roles["checker_user"]):
        _fail("Checker user is not assigned the CMP UAT Checker role")
    wf_cfg = manifest["workflow"]
    if not frappe.db.exists("Workflow", wf_cfg["name"]):
        _fail("UAT BOM approval Workflow missing")
    wf = frappe.get_doc("Workflow", wf_cfg["name"])
    if not wf.is_active or wf.document_type != wf_cfg["doctype"]:
        _fail("UAT BOM workflow is inactive or targets wrong DocType")
    for state in [wf_cfg["draft_state"], wf_cfg["pending_state"], wf_cfg["approved_state"]]:
        if not frappe.db.exists("Workflow State", state):
            _fail("Workflow State missing: " + state)
    maker_trans = [t for t in wf.transitions if t.state == wf_cfg["draft_state"] and t.action == wf_cfg["maker_action"] and t.allowed == roles["maker_role"]]
    checker_trans = [t for t in wf.transitions if t.state == wf_cfg["pending_state"] and t.action == wf_cfg["checker_action"] and t.allowed == roles["checker_role"]]
    if len(maker_trans) != 1 or len(checker_trans) != 1:
        _fail("UAT workflow Maker/Checker transition mapping is not unique")
    if any(t.action == wf_cfg["checker_action"] and t.allowed == roles["maker_role"] for t in wf.transitions):
        _fail("Maker has an approval transition; refusing to build")
    # Existing UAT BOM/stock state must be clean or fully built; partial state is unsafe.
    keys = [d["key"] for d in manifest["source_boms"]]
    existing = frappe.get_all("BOM", filters={"custom_cmp_uat": 1}, fields=["name", "custom_cmp_uat_key", "item", "docstatus", "is_active", "is_default", "total_cost"])
    existing_by_key = {x.custom_cmp_uat_key: x for x in existing if x.custom_cmp_uat_key}
    unknown_uat_boms = [
        x.name for x in existing
        if not x.custom_cmp_uat_key or x.custom_cmp_uat_key not in keys
    ]
    if unknown_uat_boms or len(existing) != len(existing_by_key):
        _fail("Unrecognized or duplicate UAT BOM keys already exist: {}".format(unknown_uat_boms))
    matched = [k for k in keys if k in existing_by_key]
    warehouses = all_wh + [manifest["scrap_warehouse"]]
    bins = _get_uat_bins(warehouses)
    positive_bins = [b for b in bins if float(b.actual_qty or 0) != 0]
    entries = frappe.get_all(
        "Stock Entry", filters={"company": COMPANY},
        fields=["name", "remarks", "docstatus", "purpose", "from_warehouse", "to_warehouse"]
    )
    seed_entries = [e for e in entries if (e.remarks or "").startswith(MARKER)]
    seed_lanes = [str(e.remarks).split("|")[-2] for e in seed_entries if len(str(e.remarks).split("|")) >= 2]
    uat_sle = frappe.get_all(
        "Stock Ledger Entry",
        filters={"warehouse": ["in", warehouses]},
        fields=["name", "voucher_type", "voucher_no", "item_code", "actual_qty", "is_cancelled"]
    )
    non_marker_uat_stock_entries = [
        e for e in entries
        if (e.to_warehouse in warehouses or e.from_warehouse in warehouses)
        and not (e.remarks or "").startswith(MARKER)
    ]
    if matched or seed_entries or positive_bins or uat_sle or non_marker_uat_stock_entries:
        if (len(matched) == len(keys) and len(seed_entries) == 3
            and set(seed_lanes) == set(manifest["stock_seed"].keys())
            and len(set(seed_lanes)) == 3
            and not any(e.docstatus != 1 for e in seed_entries)):
            return {"already_built": True, "existing_by_key": existing_by_key, "seed_entries": seed_entries, "bins": bins,
                    "source_docs": source_docs, "company": company, "warehouses": all_wh,
                    "stock_buffer_validation": stock_buffer_validation}
        _fail("Partial/foreign UAT state detected (UAT BOM keys={}, seed entries={}, nonzero bins={}, UAT SLE={}, non-marker UAT Stock Entries={}); refusing duplicate or repair writes".format(
            len(matched), len(seed_entries), len(positive_bins), len(uat_sle), len(non_marker_uat_stock_entries)
        ))
    if any(abs(float(b.actual_qty or 0)) > 0.0001 or abs(float(b.projected_qty or 0)) > 0.0001 for b in shortage_bins):
        _fail("Fresh M02 UAT shortage item must have zero actual/projected stock in every warehouse: {}".format(shortage_bins))
    return {"already_built": False, "existing_by_key": existing_by_key, "seed_entries": seed_entries, "bins": bins,
            "source_docs": source_docs, "company": company, "warehouses": all_wh,
            "stock_buffer_validation": stock_buffer_validation}

def _clean_child_dict(row):
    data = row.as_dict()
    for key in [
        "name", "parent", "parentfield", "parenttype", "idx", "docstatus",
        "doctype", "creation", "modified", "owner", "modified_by",
        "__islocal", "__unsaved"
    ]:
        data.pop(key, None)
    return data

def _build_bom(defn, sa_docs, manifest):
    source = frappe.get_doc("BOM", defn["source_bom"])
    lane = manifest["warehouses"][defn["lane"]]
    rm_wh = lane["rm"]
    wip_wh = lane["wip"]
    target_wh = lane["wip"] if defn["kind"] == "SA" else lane["fg"]

    doc = frappe.new_doc("BOM")
    parent_data = source.as_dict()
    for key in [
        "name", "doctype", "docstatus", "creation", "modified", "owner", "modified_by",
        "amended_from", "items", "operations", "secondary_items", "exploded_items",
        "raw_material_cost", "base_raw_material_cost", "operating_cost", "base_operating_cost",
        "total_cost", "base_total_cost", "secondary_items_cost", "base_secondary_items_cost",
        "exploded_items"
    ]:
        parent_data.pop(key, None)
    parent_fields = _meta_fields("BOM")
    for key, value in parent_data.items():
        if key in parent_fields and not key.startswith("__"):
            doc.set(key, value)

    # Explicitly override fields that must be UAT-specific.
    doc.company = COMPANY
    doc.item = source.item
    doc.quantity = source.quantity
    doc.uom = source.uom
    doc.with_operations = 1
    doc.is_active = 1
    doc.is_default = 0
    doc.custom_cmp_uat = 1
    doc.custom_cmp_uat_key = defn["key"]
    doc.rm_cost_as_per = "Price List"
    doc.buying_price_list = manifest["buying_price_list"]
    doc.currency = "IDR"
    doc.conversion_rate = 1
    doc.default_source_warehouse = rm_wh
    doc.default_target_warehouse = target_wh
    doc.set_rate_of_sub_assembly_item_based_on_bom = 1
    doc.inspection_required = 1 if defn.get("inspection_template") else 0
    doc.quality_inspection_template = defn.get("inspection_template")

    # Preserve operation rows and their sequence/metadata, but redirect all warehouses to UAT.
    operation_idx_map = {}
    for row in source.operations:
        if not row.operation or not row.workstation:
            _fail("Incomplete operation/workstation in source BOM " + source.name)
        if row.get("bom_no"):
            _fail("Operation-level BOM link found; refusing to clone without explicit UAT mapping: " + source.name)
        op_data = _clean_child_dict(row)
        op_data["source_warehouse"] = rm_wh
        op_data["wip_warehouse"] = wip_wh
        op_data["fg_warehouse"] = target_wh
        new_op = doc.append("operations", op_data)
        operation_idx_map[int(row.idx)] = int(new_op.idx)

    # Preserve component operation mapping and other BOM Item attributes.
    for row in source.items:
        override = next((
            x for x in manifest.get("component_overrides", [])
            if x["source_bom_item"] == defn["item"] and x["source_component"] == row.item_code
        ), None)
        component_code = override["uat_component"] if override else row.item_code
        item = _get_item(component_code)
        if item.stock_uom != row.uom:
            _fail("UOM mismatch while cloning {} component {}".format(source.name, component_code))
        item_data = _clean_child_dict(row)
        if override:
            # Dedicated UAT-only substitute used to prove M02 shortage without altering production BOM.
            item_data["item_code"] = component_code
            item_data["item_name"] = item.item_name
            item_data["description"] = item.description
            item_data["stock_uom"] = item.stock_uom
            item_data["uom"] = row.uom
        if int(row.get("operation_row_id") or 0):
            old_op_idx = int(row.operation_row_id)
            if old_op_idx not in operation_idx_map:
                _fail("BOM component references missing operation row {} in {}".format(old_op_idx, source.name))
            item_data["operation_row_id"] = operation_idx_map[old_op_idx]
        is_sub = component_code.startswith("SA-")
        if is_sub:
            if component_code not in sa_docs:
                _fail("UAT subassembly BOM not built before parent: " + component_code)
            sub_bom = sa_docs[component_code]
            rate = float(sub_bom.total_cost or 0)
            if rate <= 0:
                _fail("UAT subassembly cost is zero: " + component_code)
            item_data["bom_no"] = sub_bom.name
            # ERPNext v16 clears bom_no when do_not_explode=1.
            # Keep the multi-level link explodable so Production Plan can create the SA Work Order.
            item_data["do_not_explode"] = 0
            item_data["is_sub_assembly_item"] = 1
            item_data["include_item_in_manufacturing"] = 1
            item_data["source_warehouse"] = wip_wh
        else:
            if row.get("bom_no") or int(row.get("is_phantom_item") or 0):
                _fail("Unmapped nested/phantom component in selected source BOM: {} / {}".format(source.name, row.item_code))
            price_list = override["price_list"] if override else manifest["buying_price_list"]
            expected_rate = override["rate"] if override else manifest["expected_prices"][component_code]["rate"]
            rate = _get_price(component_code, row.uom, price_list, expected_rate)
            item_data["bom_no"] = ""
            item_data["do_not_explode"] = 0
            item_data["is_sub_assembly_item"] = 0
            item_data["source_warehouse"] = rm_wh
        item_data["rate"] = rate
        item_data["amount"] = float(row.qty) * rate
        doc.append("items", item_data)

    if not doc.items or not doc.operations:
        _fail("BOM requires component and operation rows: " + source.name)

    # Insert, recalculate with ERPNext's BOM controller, and submit in the same transaction.
    doc.insert(ignore_permissions=True)
    doc.calculate_cost()
    expected_raw = sum(float(r.qty) * float(r.rate) for r in doc.items)
    expected_op = sum(float(r.time_in_mins or 0) * float(r.hour_rate or 0) / 60.0 for r in doc.operations)
    if not _close(doc.raw_material_cost, expected_raw, 1.0):
        _fail("BOM raw material cost mismatch for {}: ERPNext={} expected={}".format(source.name, doc.raw_material_cost, expected_raw))
    if not _close(doc.operating_cost, expected_op, 1.0):
        _fail("BOM operating cost mismatch for {}: ERPNext={} expected={}".format(source.name, doc.operating_cost, expected_op))
    if not _close(doc.total_cost, expected_raw + expected_op, 1.0):
        _fail("BOM total cost mismatch for {}: ERPNext={} expected={}".format(source.name, doc.total_cost, expected_raw + expected_op))
    doc.save(ignore_permissions=True)
    doc.submit()
    doc.reload()
    if doc.docstatus != 1 or not doc.is_active or doc.is_default:
        _fail("UAT BOM did not submit as active/non-default: " + doc.name)
    if not int(doc.custom_cmp_uat or 0) or doc.custom_cmp_uat_key != defn["key"]:
        _fail("UAT BOM marker missing after submit: " + doc.name)
    if float(doc.total_cost or 0) <= 0:
        _fail("UAT BOM total cost is zero after submit: " + doc.name)
    expected_cost = manifest.get("expected_bom_costs", {}).get(defn["item"])
    if expected_cost is not None and not _close(doc.total_cost, expected_cost, 1.0):
        _fail("UAT BOM total cost differs from audited live-price baseline for {}: expected {}, got {}".format(
            defn["item"], expected_cost, doc.total_cost
        ))
    return doc

def _build_opening_stock(lane_name, lane, rows, manifest):
    doc = frappe.new_doc("Stock Entry")
    doc.company = COMPANY
    doc.stock_entry_type = "Material Receipt"
    doc.purpose = "Material Receipt"
    doc.posting_date = today()
    doc.posting_time = nowtime()
    doc.set_posting_time = 1
    doc.is_opening = "Yes"
    doc.to_warehouse = lane["rm"]
    doc.cost_center = COST_CENTER
    doc.remarks = "{}|{}|OPENING".format(MARKER, lane_name)
    for item_code, qty in sorted(rows.items()):
        if float(qty) == 0:
            continue
        item = _get_item(item_code)
        expected = manifest["expected_prices"][item_code]
        item_price_list = expected.get("price_list", manifest["buying_price_list"])
        rate = _get_price(item_code, item.stock_uom, item_price_list, expected["rate"])
        doc.append("items", {
            "item_code": item_code,
            "qty": float(qty),
            "uom": item.stock_uom,
            "stock_uom": item.stock_uom,
            "conversion_factor": 1,
            "transfer_qty": float(qty),
            "t_warehouse": lane["rm"],
            "basic_rate": rate,
            "allow_zero_valuation_rate": 0,
            "expense_account": OPENING_ACCOUNT,
            "cost_center": COST_CENTER
        })
    if not doc.items:
        _fail("No opening stock rows for lane " + lane_name)
    doc.insert(ignore_permissions=True)
    doc.submit()
    doc.reload()
    if doc.docstatus != 1:
        _fail("Opening stock receipt failed to submit for " + lane_name)
    return doc

def _set_role_permissions(doctype, role, props, if_owner=0, create_if_missing=True):
    import frappe.permissions as permissions
    setup_fn = getattr(permissions, "setup_custom_perms", None)
    add_fn = getattr(permissions, "add_permission", None)
    if not callable(setup_fn) or not callable(add_fn):
        _fail("Frappe Custom DocPerm APIs unavailable; refusing permission writes")
    setup_fn(doctype)
    # Frappe stores one Custom DocPerm row per DocType/Role/Permlevel. if_owner is
    # a flag on that row, not a second parallel row.
    rows = frappe.get_all(
        "Custom DocPerm",
        filters={"parent": doctype, "role": role, "permlevel": 0},
        fields=["name", "if_owner"]
    )
    if len(rows) > 1:
        _fail("Duplicate Custom DocPerm rows for {} / {} / permlevel 0".format(doctype, role))
    if not rows and not create_if_missing:
        return False
    if not rows:
        if int(if_owner) == 0:
            add_fn(doctype, role, 0)
        else:
            owner_row = frappe.get_doc({
                "doctype": "Custom DocPerm",
                "__islocal": 1,
                "parent": doctype,
                "parenttype": "DocType",
                "parentfield": "permissions",
                "role": role,
                "permlevel": 0,
                "if_owner": 1,
                "read": 1
            })
            owner_row.insert(ignore_permissions=True)
        rows = frappe.get_all(
            "Custom DocPerm",
            filters={"parent": doctype, "role": role, "permlevel": 0},
            fields=["name", "if_owner"]
        )
    if len(rows) != 1:
        _fail("Unable to create unique Custom DocPerm row for {} / {}".format(doctype, role))
    frappe.db.set_value("Custom DocPerm", rows[0].name, "if_owner", int(if_owner))
    for prop, value in props.items():
        if prop not in _meta_fields("Custom DocPerm"):
            _fail("Custom DocPerm field unavailable: " + prop)
        frappe.db.set_value("Custom DocPerm", rows[0].name, prop, int(value))
    from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
    validate_permissions_for_doctype(doctype)
    frappe.clear_cache(doctype=doctype)
    return True

def _verify_maker_checker_permissions(manifest):
    roles = manifest["roles"]
    maker = roles["maker_user"]
    checker = roles["checker_user"]

    # Maker has read-only access to all BOMs.
    if not frappe.has_permission("BOM", "read", user=maker):
        _fail("Maker must retain BOM read permission")
    for p in ["create", "write", "submit", "cancel", "delete", "amend"]:
        if frappe.has_permission("BOM", p, user=maker):
            _fail("Maker still has forbidden global BOM {} permission".format(p))

    # Checker may create a new BOM, but write/submit are owner-only.
    if not frappe.has_permission("BOM", "read", user=checker):
        _fail("Checker must retain BOM read permission")
    if not frappe.has_permission("BOM", "create", user=checker):
        _fail("Checker must be able to create a new BOM")
    for p in ["write", "submit", "cancel", "delete", "amend"]:
        if frappe.has_permission("BOM", p, user=checker):
            _fail("Checker has unsafe global BOM {} permission; owner-only access required".format(p))

    import frappe.permissions as permissions
    checker_owner_perms = permissions.get_role_permissions("BOM", user=checker, is_owner=True)
    checker_nonowner_perms = permissions.get_role_permissions("BOM", user=checker, is_owner=False)
    owner_only = checker_owner_perms.get("if_owner", {})
    if not owner_only.get("write") or not owner_only.get("submit"):
        _fail("Checker owner-only BOM write/submit permissions are not configured")
    if checker_nonowner_perms.get("write") or checker_nonowner_perms.get("submit"):
        _fail("Checker still has non-owner BOM write/submit permissions")
    for p in ["cancel", "delete", "amend"]:
        if owner_only.get(p) or checker_nonowner_perms.get(p):
            _fail("Checker has forbidden BOM {} permission".format(p))

    source_doc = None
    for d in manifest["source_boms"]:
        candidate = frappe.get_doc("BOM", d["source_bom"])
        if (candidate.owner or "").lower() != checker.lower():
            source_doc = candidate
            break
    if not source_doc:
        _fail("Cannot verify Checker isolation from production BOM ownership")
    if frappe.has_permission("BOM", "write", doc=source_doc, user=checker):
        _fail("Checker can edit a production/source BOM; isolation failed")
    if frappe.has_permission("BOM", "submit", doc=source_doc, user=checker):
        _fail("Checker can submit a production/source BOM; isolation failed")
    if frappe.has_permission("BOM", "write", doc=source_doc, user=maker):
        _fail("Maker can edit a production/source BOM; isolation failed")

    if not frappe.has_permission(manifest["workflow"]["doctype"], "create", user=maker):
        _fail("Maker cannot create UAT BOM Change Request")
    if not frappe.has_permission(manifest["workflow"]["doctype"], "write", user=checker):
        _fail("Checker cannot update/approve UAT BOM Change Request")
    return {
        "maker_bom_access": "READ_ONLY",
        "checker_bom_access": "CREATE_PLUS_OWNER_ONLY_WRITE_SUBMIT",
        "checker_production_bom_access": "DENIED",
        "maker_change_request": "CREATE_WRITE",
        "checker_change_request": "READ_WRITE"
    }

def _fix_security_and_workflow(manifest):
    roles = manifest["roles"]
    changed = {"removed_manufacturing_manager": [], "permissions_updated": [], "workflow_self_approval_disabled": []}
    for email in [roles["maker_user"], roles["checker_user"]]:
        user = frappe.get_doc("User", email)
        removed = False
        for row in list(user.roles):
            if row.role == roles["remove_role"]:
                user.remove("roles", row)
                removed = True
        if removed:
            user.save(ignore_permissions=True)
            changed["removed_manufacturing_manager"].append(email)
    # Maker is read-only on BOM; Checker can create/submit a new version but cannot cancel/delete/amend.
    permission_matrix = [
        # BOM Maker: global read only.
        ("BOM", roles["maker_role"], {"read":1,"create":0,"write":0,"submit":0,"cancel":0,"delete":0,"amend":0}, 0, True),
        # BOM Checker: read/create globally; write/submit are owner-only through if_owner=1.
        ("BOM", roles["checker_role"], {"read":1,"create":1,"write":1,"submit":1,"cancel":0,"delete":0,"amend":0}, 1, True),
        # Change Request remains maker-created and checker-approved.
        (manifest["workflow"]["doctype"], roles["maker_role"], {"read":1,"create":1,"write":1,"submit":0,"cancel":0,"delete":0}, 0, True),
        (manifest["workflow"]["doctype"], roles["checker_role"], {"read":1,"create":0,"write":1,"submit":0,"cancel":0,"delete":0}, 0, True)
    ]
    for dt, role, props, if_owner, create_if_missing in permission_matrix:
        changed_row = _set_role_permissions(dt, role, props, if_owner=if_owner, create_if_missing=create_if_missing)
        if changed_row:
            changed["permissions_updated"].append({
                "doctype":dt,"role":role,"if_owner":if_owner,"permissions":props
            })
    for email in [roles["maker_user"], roles["checker_user"]]:
        try:
            frappe.cache.hdel("roles", email)
        except Exception:
            pass
    if hasattr(frappe.local, "role_permissions"):
        try:
            frappe.local.role_permissions.clear()
        except Exception:
            pass
    frappe.clear_cache()
    changed["effective_permission_verification"] = _verify_maker_checker_permissions(manifest)
    wf_cfg = manifest["workflow"]
    wf = frappe.get_doc("Workflow", wf_cfg["name"])
    expected_state_roles = {
        wf_cfg["draft_state"]: roles["maker_role"],
        wf_cfg["pending_state"]: roles["checker_role"],
        wf_cfg["approved_state"]: roles["checker_role"]
    }
    for state_row in wf.states:
        expected_role = expected_state_roles.get(state_row.state)
        if expected_role and state_row.allow_edit != expected_role:
            frappe.db.set_value("Workflow Document State", state_row.name, "allow_edit", expected_role)
            changed.setdefault("workflow_state_edit_roles_updated", []).append(
                {"state":state_row.state,"allow_edit":expected_role}
            )
    wf = frappe.get_doc("Workflow", wf_cfg["name"])
    maker_trans = [t for t in wf.transitions if t.state == wf_cfg["draft_state"] and t.action == wf_cfg["maker_action"] and t.allowed == roles["maker_role"]]
    checker_trans = [t for t in wf.transitions if t.state == wf_cfg["pending_state"] and t.action == wf_cfg["checker_action"] and t.allowed == roles["checker_role"]]
    if len(maker_trans) != 1 or len(checker_trans) != 1:
        _fail("UAT workflow Maker/Checker transition mapping is not unique")
    for t in maker_trans + checker_trans:
        if int(t.allow_self_approval or 0) != 0:
            frappe.db.set_value("Workflow Transition", t.name, "allow_self_approval", 0)
            changed["workflow_self_approval_disabled"].append(t.name)
    frappe.clear_cache()
    return changed

def _ensure_company_accounts(manifest):
    targets = manifest["company_account_targets"]
    result = {}
    changed = False
    for fieldname, account_name in targets.items():
        old_value = frappe.db.get_value("Company", COMPANY, fieldname)
        if old_value != account_name:
            frappe.db.set_value("Company", COMPANY, fieldname, account_name)
            changed = True
        result[fieldname] = {"old":old_value,"new":account_name,"changed":old_value != account_name}
    if changed:
        frappe.clear_cache(doctype="Company")
        frappe.clear_cache()
    return {"accounts":result,"changed":changed}

def _mark_quarantine_warehouses(manifest):
    changed = []
    for lane, ws in manifest["warehouses"].items():
        name = ws["quarantine"]
        current = int(frappe.db.get_value("Warehouse", name, "is_rejected_warehouse") or 0)
        if current != 1:
            frappe.db.set_value("Warehouse", name, "is_rejected_warehouse", 1)
            changed.append(name)
    if int(frappe.db.get_value("Warehouse", manifest["scrap_warehouse"], "is_rejected_warehouse") or 0) != 0:
        _fail("UAT Scrap warehouse must not be marked as rejected; use quarantine warehouses for holds")
    return changed

def _get_warehouse_snapshot(manifest):
    names = sorted(set(
        [w for lane in manifest["warehouses"].values() for w in lane.values()]
        + [manifest["scrap_warehouse"]]
    ))
    available = _meta_fields("Warehouse")
    fields = [f for f in [
        "name", "company", "parent_warehouse", "is_group", "disabled",
        "account", "warehouse_type", "is_rejected_warehouse", "default_in_transit_warehouse"
    ] if f in available]
    rows = frappe.get_all("Warehouse", filters={"name": ["in", names]}, fields=fields)
    return {r.name: {k:r.get(k) for k in fields if k != "name"} for r in rows}

def _capture_existing(manifest):
    return {
        "company": _get_company_snapshot(),
        "transaction_names": _get_transaction_names(),
        "ledger": _get_ledger_snapshot(),
        "source_boms": _get_source_bom_snapshots(manifest),
        "item_default_boms": _get_item_default_boms(manifest),
        "warehouses": _get_warehouse_snapshot(manifest)
    }

def _verify_preservation(before, manifest, stock_names):
    after_company = _get_company_snapshot()
    before_company = dict(before["company"])
    after_company_dict = dict(after_company)
    account_fields = [
        "default_receivable_account", "default_payable_account", "default_operating_cost_account"
    ]
    old_company_accounts = {field: before_company.pop(field, None) for field in account_fields}
    new_company_accounts = {field: after_company_dict.pop(field, None) for field in account_fields}
    if before_company != after_company_dict:
        _fail("Company defaults/configuration changed unexpectedly beyond the three approved account defaults")
    expected_company_accounts = manifest["company_account_targets"]
    if new_company_accounts != expected_company_accounts:
        _fail("Company trade/operating account defaults do not match verified targets: {}".format(new_company_accounts))
    after_warehouses = _get_warehouse_snapshot(manifest)
    quarantine_names = {lane["quarantine"] for lane in manifest["warehouses"].values()}
    if set(before["warehouses"]) != set(after_warehouses):
        _fail("UAT warehouse set changed during build")
    for wh_name, old_fields in before["warehouses"].items():
        old_copy = dict(old_fields)
        new_copy = dict(after_warehouses[wh_name])
        if wh_name in quarantine_names:
            old_copy.pop("is_rejected_warehouse", None)
            new_copy.pop("is_rejected_warehouse", None)
            if int(after_warehouses[wh_name].get("is_rejected_warehouse") or 0) != 1:
                _fail("UAT quarantine warehouse is not marked rejected: " + wh_name)
        if old_copy != new_copy:
            _fail("Unexpected UAT warehouse field change: " + wh_name)
    after_source = _get_source_bom_snapshots(manifest)
    if before["source_boms"] != after_source:
        _fail("A source BOM was modified; build must preserve all source BOMs")
    after_defaults = _get_item_default_boms(manifest)
    if before["item_default_boms"] != after_defaults:
        _fail("An Item.default_bom was changed")
    after_names = _get_transaction_names()
    for dt, old_records in before["transaction_names"].items():
        current = after_names.get(dt, {})
        if not set(old_records).issubset(set(current)):
            _fail("Historical {} documents disappeared".format(dt))
        for name, old_state in old_records.items():
            if current.get(name) != old_state:
                _fail("Historical {} document was modified: {}".format(dt, name))
    new_stock = set(after_names.get("Stock Entry", {})) - set(before["transaction_names"].get("Stock Entry", {}))
    if new_stock != set(stock_names):
        _fail("Unexpected Stock Entry additions: expected {}, got {}".format(sorted(stock_names), sorted(new_stock)))
    after_ledger = _get_ledger_snapshot()
    for dt, old_records in before["ledger"].items():
        current = after_ledger.get(dt, {})
        if not set(old_records).issubset(set(current)):
            _fail("Historical {} entries disappeared".format(dt))
        for name, old_state in old_records.items():
            if current.get(name) != old_state:
                _fail("Historical {} entry was modified: {}".format(dt, name))
    return {
        "all_company_defaults_unchanged_except_three_validated_trade_and_operating_accounts": True,
        "source_boms_unchanged": True,
        "uat_warehouse_fields_preserved_except_quarantine_flags": True,
        "item_default_bom_unchanged": True,
        "historical_transaction_status_and_modified_timestamps_unchanged": True,
        "historical_gl_and_stock_ledger_entries_unchanged": True,
        "only_three_uat_opening_stock_entries_added": True
    }

def _verify_post_build(manifest, uat_boms, stock_entries, check_current_bins=True):
    # Verify UAT BOM structure, sub-BOM links, costs, and non-default status.
    for d in manifest["source_boms"]:
        name = uat_boms[d["key"]]
        doc = frappe.get_doc("BOM", name)
        if doc.docstatus != 1 or not doc.is_active or doc.is_default or not doc.custom_cmp_uat:
            _fail("UAT BOM status/flag invalid: " + name)
        lane = manifest["warehouses"][d["lane"]]
        expected_target_wh = lane["wip"] if d["kind"] == "SA" else lane["fg"]
        if doc.default_source_warehouse != lane["rm"] or doc.default_target_warehouse != expected_target_wh:
            _fail("UAT BOM default warehouse mapping is invalid: " + name)
        for op in doc.operations:
            if (op.source_warehouse != lane["rm"] or op.wip_warehouse != lane["wip"]
                or op.fg_warehouse != expected_target_wh):
                _fail("UAT BOM operation warehouse mapping is invalid: " + name)
        if float(doc.total_cost or 0) <= 0 or float(doc.raw_material_cost or 0) <= 0:
            _fail("UAT BOM has zero raw/total cost: " + name)
        for row in doc.items:
            if row.item_code.startswith("SA-"):
                if row.source_warehouse != lane["wip"]:
                    _fail("Subassembly component must source from UAT WIP warehouse in " + name)
                if not row.bom_no or int(row.do_not_explode or 0) != 0:
                    _fail("Subassembly BOM link missing or marked Do Not Explode in " + name)
                sub = frappe.get_doc("BOM", row.bom_no)
                if sub.item != row.item_code or sub.docstatus != 1 or not sub.custom_cmp_uat:
                    _fail("Invalid UAT subassembly link in " + name)
            else:
                if row.source_warehouse != lane["rm"]:
                    _fail("Raw material component must source from UAT RM warehouse in " + name)
                if not row.rate or float(row.rate) <= 0:
                    _fail("Zero raw material rate in UAT BOM " + name + " component " + row.item_code)
        exploded = frappe.get_all(
            "BOM Explosion Item",
            filters={"parent": name},
            fields=["item_code", "stock_qty", "rate"]
        )
        if not exploded:
            _fail("UAT BOM has no exploded material rows: " + name)
        if any(float(x.rate or 0) <= 0 for x in exploded):
            _fail("UAT BOM exploded materials contain zero rates: " + name)
        if any(str(x.item_code).startswith("SA-") for x in exploded):
            _fail("UAT BOM explosion still contains an unexpanded SA item: " + name)
    # M02 must see the dedicated UAT PCB item once per FG-ECP-004 through the UAT SA BOM.
    ecp_bom_name = uat_boms["UAT:M01-M02-M08:FG-ECP-004:V1"]
    ecp_pcb_rows = frappe.get_all(
        "BOM Explosion Item",
        filters={"parent": ecp_bom_name, "item_code": manifest["shortage_item"]},
        fields=["stock_qty", "rate"]
    )
    ecp_pcb_per_fg = sum(float(x.stock_qty or 0) for x in ecp_pcb_rows)
    if not _close(ecp_pcb_per_fg, manifest["shortage_qty_per_fg"], 0.0001):
        _fail("M02 shortage item is not exploded at the expected quantity per FG-ECP-004: {}".format(ecp_pcb_per_fg))
    if not ecp_pcb_rows or any(not _close(float(x.rate or 0), manifest["expected_prices"][manifest["shortage_item"]]["rate"], 0.001) for x in ecp_pcb_rows):
        _fail("M02 UAT PCB component rate does not match the validated CMP UAT Buying price")
    source_pcb_rows = frappe.get_all(
        "BOM Explosion Item",
        filters={"parent": ecp_bom_name, "item_code": "RM-PCB-ECP"},
        fields=["stock_qty"]
    )
    if source_pcb_rows:
        _fail("Production PCB item RM-PCB-ECP leaked into the M02 UAT BOM explosion")
    sa_ecp_bom_name = uat_boms["UAT:SEED:SA-ECP:V1"]
    sa_uat_rows = frappe.get_all(
        "BOM Item", filters={"parent": sa_ecp_bom_name, "item_code": manifest["shortage_item"]},
        fields=["qty", "rate"]
    )
    if len(sa_uat_rows) != 1 or not _close(float(sa_uat_rows[0].qty or 0), 1.0, 0.0001):
        _fail("UAT SA-ECP BOM does not contain exactly one RM-PCB-ECP-UAT")
    if not _close(float(sa_uat_rows[0].rate or 0), manifest["expected_prices"][manifest["shortage_item"]]["rate"], 0.001):
        _fail("UAT SA-ECP component rate is not the validated CMP UAT Buying rate")
    if frappe.db.exists("BOM Item", {"parent": sa_ecp_bom_name, "item_code": "RM-PCB-ECP"}):
        _fail("UAT SA-ECP BOM still contains production RM-PCB-ECP instead of the UAT shortage item")
    # Verify opening stock quantities from Bin on first build. On an idempotent rerun after
    # M01-M08 have started, current Bin quantities are expected to have changed; the original
    # submitted opening Stock Entries and their GL remain the immutable baseline.
    if check_current_bins:
        for lane, rows in manifest["stock_seed"].items():
            wh = manifest["warehouses"][lane]["rm"]
            for item_code, expected_qty in rows.items():
                actual = frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": wh}, "actual_qty") or 0
                if not _close(actual, expected_qty, 0.0001):
                    _fail("UAT opening Bin mismatch {} @ {}: expected {}, got {}".format(item_code, wh, expected_qty, actual))
    stock_names = [x.name for x in stock_entries]
    gl = frappe.get_all("GL Entry", filters={"voucher_type":"Stock Entry","voucher_no":["in",stock_names]},
                        fields=["debit","credit"])
    debit = sum(float(x.debit or 0) for x in gl)
    credit = sum(float(x.credit or 0) for x in gl)
    if gl and not _close(debit, credit, 0.01):
        _fail("UAT opening stock GL is not balanced: debit={} credit={}".format(debit, credit))
    if not gl:
        _fail("UAT opening stock created no GL entries despite perpetual inventory being enabled")
    expected_value = float(manifest["expected_opening_stock_value_total"])
    if not _close(debit, expected_value, 0.01):
        _fail("UAT opening stock GL value mismatch: expected {}, got {}".format(expected_value, debit))
    return {"gl_debit":debit,"gl_credit":credit,"gl_entries":len(gl),"expected_value":expected_value}

def run(manifest_path):
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    report = {
        "status": "STARTED",
        "site": frappe.local.site,
        "company": COMPANY,
        "built_at": str(today()) + " " + str(nowtime()),
        "manifest_version": manifest.get("manifest_version"),
        "audit_run_id": manifest.get("audit_run_id"),
        "workbook_sha256": manifest.get("workbook", {}).get("sha256"),
        "uat_boms": [],
        "stock_entries": [],
        "permissions": {},
        "quarantine_warehouses_updated": [],
        "preservation_checks": {},
        "scenario_status": "PREPARED_NOT_EXECUTED",
        "workbook_bom_reconciliation": manifest.get("workbook_bom_reconciliation", {})
    }
    try:
        pre = _validate_static(manifest)
        if pre["already_built"]:
            report["company_account_setup"] = _ensure_company_accounts(manifest)
            report["stock_buffer_validation"] = pre["stock_buffer_validation"]
            roles = manifest["roles"]
            uat_bom_map = {k: v.name for k, v in pre["existing_by_key"].items()}
            stock_docs = [frappe.get_doc("Stock Entry", e.name) for e in pre["seed_entries"]]
            report["stock_ledger_gl_validation"] = _verify_post_build(manifest, uat_bom_map, stock_docs, check_current_bins=False)
            for d in manifest["source_boms"]:
                row = pre["existing_by_key"].get(d["key"])
                if not row or row.docstatus != 1 or not row.is_active or row.is_default or float(row.total_cost or 0) <= 0:
                    _fail("Existing UAT BOM is not valid: " + d["key"])
                report["uat_boms"].append({"key":d["key"],"name":row.name,"item":row.item,"cost":float(row.total_cost or 0)})
            report["stock_entries"] = [
                {"lane":str(e.remarks).split("|")[-2],"name":e.name,"warehouse":e.to_warehouse,"items":len(e.items)}
                for e in stock_docs
            ]
            for lane, ws in manifest["warehouses"].items():
                if int(frappe.db.get_value("Warehouse", ws["quarantine"], "is_rejected_warehouse") or 0) != 1:
                    _fail("Existing UAT quarantine warehouse not marked rejected: " + ws["quarantine"])
            report["permissions"] = _verify_maker_checker_permissions(manifest)
            wf = frappe.get_doc("Workflow", manifest["workflow"]["name"])
            state_map = {s.state: s.allow_edit for s in wf.states}
            expected_state_roles = {
                manifest["workflow"]["draft_state"]: roles["maker_role"],
                manifest["workflow"]["pending_state"]: roles["checker_role"],
                manifest["workflow"]["approved_state"]: roles["checker_role"]
            }
            if any(state_map.get(state) != role for state, role in expected_state_roles.items()):
                _fail("Existing UAT workflow state edit-role mapping is not correct")
            report["status"] = "ALREADY_BUILT_VERIFIED"
            report["note"] = "Existing UAT build and stock markers verified. No new documents created."
            report["uat_bom_map"] = uat_bom_map
            report["company_account_targets"] = manifest.get("company_account_targets", {})
            report["expected_bom_costs"] = manifest.get("expected_bom_costs", {})
            report["expected_opening_stock_value_total"] = manifest.get("expected_opening_stock_value_total")
            report["scrap_expense_account"] = manifest.get("scrap_expense_account")
            report["status"] = "ALREADY_BUILT_VERIFIED"
            report["commit_status"] = "PENDING"
            _write_report(report)
            frappe.db.commit()
            report["commit_status"] = "COMMITTED"
            try:
                _write_report(report)
            except Exception as report_exc:
                print("CMP_UAT_REPORT_FINALIZATION_WARNING=" + str(report_exc))
            print("CMP_UAT_BUILD_STATUS=SUCCESS")
            print("CMP_UAT_BUILD_RESULT=" + json.dumps(report, ensure_ascii=False, default=_json_default))
            return report
        before = _capture_existing(manifest)
        # One DB transaction: any exception before commit rolls back all UAT changes.
        frappe.db.savepoint("cmp_uat_environment_build")
        report["company_account_setup"] = _ensure_company_accounts(manifest)
        report["stock_buffer_validation"] = pre["stock_buffer_validation"]
        sa_docs = {}
        uat_bom_map = {}
        for d in manifest["source_boms"]:
            if d["kind"] == "SA":
                doc = _build_bom(d, sa_docs, manifest)
                sa_docs[d["item"]] = doc
                uat_bom_map[d["key"]] = doc.name
                report["uat_boms"].append({"key":d["key"],"name":doc.name,"item":doc.item,"cost":float(doc.total_cost or 0)})
        for d in manifest["source_boms"]:
            if d["kind"] == "FG":
                doc = _build_bom(d, sa_docs, manifest)
                uat_bom_map[d["key"]] = doc.name
                report["uat_boms"].append({"key":d["key"],"name":doc.name,"item":doc.item,"cost":float(doc.total_cost or 0)})
        # Only the three dedicated UAT quarantine warehouses are marked as rejected.
        report["quarantine_warehouses_updated"] = _mark_quarantine_warehouses(manifest)
        # Maker cannot write/submit BOM; Checker can create/submit a new approved version.
        report["permissions"] = _fix_security_and_workflow(manifest)
        # Seed isolated UAT raw-material warehouses; one intentional shortage remains for M02.
        stock_docs = []
        for lane, rows in manifest["stock_seed"].items():
            doc = _build_opening_stock(lane, manifest["warehouses"][lane], rows, manifest)
            stock_docs.append(doc)
            report["stock_entries"].append({
                "lane":lane,"name":doc.name,"warehouse":manifest["warehouses"][lane]["rm"],"items":len(doc.items)
            })
        report["preservation_checks"] = _verify_preservation(before, manifest, [d.name for d in stock_docs])
        report["stock_ledger_gl_validation"] = _verify_post_build(manifest, uat_bom_map, stock_docs)
        report["uat_bom_map"] = uat_bom_map
        report["stock_seed"] = manifest["stock_seed"]
        report["expected_bom_costs"] = manifest.get("expected_bom_costs", {})
        report["expected_sales_prices"] = manifest.get("expected_sales_prices", {})
        report["company_account_targets"] = manifest.get("company_account_targets", {})
        report["expected_opening_stock_value_by_lane"] = manifest.get("expected_opening_stock_value_by_lane", {})
        report["expected_opening_stock_value_total"] = manifest.get("expected_opening_stock_value_total")
        report["scrap_expense_account"] = manifest.get("scrap_expense_account")
        report["m02_shortage"] = {
            "item":manifest["shortage_item"],
            "required_for_order":manifest["shortage_qty_required"],
            "opening_stock":manifest["shortage_opening_qty"],
            "shortage":manifest["shortage_qty_required"] - manifest["shortage_opening_qty"],
            "receipt_to_resolve":manifest["shortage_receipt_qty"],
            "supplier":manifest["target_supplier"],
            "price_list":manifest["shortage_price_list"],
            "unit_rate":manifest["expected_prices"][manifest["shortage_item"]]["rate"]
        }
        report["status"] = "SETUP_READY_FOR_UAT_EXECUTION"
        report["note"] = "Environment prepared only. M01-M08 transactions have not been executed."
        report["commit_status"] = "PENDING"
        _write_report(report)
        frappe.db.commit()
        report["commit_status"] = "COMMITTED"
        try:
            _write_report(report)
        except Exception as report_exc:
            print("CMP_UAT_REPORT_FINALIZATION_WARNING=" + str(report_exc))
        print("CMP_UAT_BUILD_STATUS=SUCCESS")
        print("CMP_UAT_BUILD_RESULT=" + json.dumps(report, ensure_ascii=False, default=_json_default))
        return report
    except BaseException as exc:
        try:
            frappe.db.rollback()
        except Exception:
            pass
        report["status"] = "BUILD_FAILED_ROLLED_BACK"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        try:
            _write_report(report)
        except Exception as report_exc:
            print("CMP_UAT_REPORT_WRITE_FAILED=" + str(report_exc))
        print("CMP_UAT_BUILD_STATUS=FAILED")
        print("CMP_UAT_BUILD_ERROR=" + str(exc))
        raise
