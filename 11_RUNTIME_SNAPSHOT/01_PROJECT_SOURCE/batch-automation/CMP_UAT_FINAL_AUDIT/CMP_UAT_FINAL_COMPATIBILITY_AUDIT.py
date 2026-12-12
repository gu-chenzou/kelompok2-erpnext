# Read-only compatibility snapshot for CMP UAT V2.4 repair planning.
# No insert/update/delete/submit/cancel/commit operations are performed.
import frappe, json, traceback
from frappe.utils import now

COMPANY = "PT Cakrawala Manufaktur Presisi"
SITE = "frontend"
SOURCE = {
    "ECP": {"fg": "FG-ECP-004", "fg_bom": "BOM-FG-ECP-004-001", "sa": "SA-ECP", "sa_bom": "BOM-SA-ECP-001"},
    "PLC": {"fg": "FG-PLC-001", "fg_bom": "BOM-FG-PLC-001-004", "sa": "SA-PLC", "sa_bom": "BOM-SA-PLC-001"},
    "HMI": {"fg": "FG-HMI-001", "fg_bom": "BOM-FG-HMI-001-001", "sa": "SA-HMI", "sa_bom": "BOM-SA-HMI-001"},
}
SPECIAL_ITEM = "RM-PCB-ECP-UAT"
UAT_WH_PREFIX = "CMP UAT"
TARGET_DOCTYPES = [
    "Company", "Customer", "Supplier", "Item", "Item Default", "UOM",
    "Warehouse", "Bin", "Stock Ledger Entry", "Stock Reconciliation", "Stock Reconciliation Item",
    "Price List", "Item Price", "Account", "Cost Center",
    "BOM", "BOM Item", "BOM Operation", "Operation", "Workstation",
    "Quality Inspection Parameter", "Quality Inspection Parameter Group",
    "Quality Inspection Template", "Item Quality Inspection Parameter",
    "Quality Inspection", "Quality Inspection Reading",
    "Workflow", "Workflow Document State", "Workflow Transition", "Workflow State", "Workflow Action Master",
    "Role", "User", "Custom Field", "CMP UAT BOM Change Request",
    "Sales Order", "Sales Order Item", "Production Plan", "Production Plan Item",
    "Work Order", "Job Card", "Stock Entry", "Stock Entry Detail",
    "Purchase Receipt", "Purchase Invoice", "Delivery Note", "Sales Invoice",
]
REPORT = {
    "site": getattr(frappe.local, "site", None),
    "company": COMPANY,
    "generated_at": str(now()),
    "read_only": True,
    "schema": {},
    "records": {},
    "qc_templates": {},
    "source_boms": {},
    "uat_stock": {},
    "workflow": {},
    "change_request": {},
    "checks": [],
    "errors": [],
}

def doctype_exists(dt):
    try:
        return bool(frappe.db.exists("DocType", dt))
    except Exception:
        return False

def scalar_fields(meta):
    excluded = {"Table", "Section Break", "Column Break", "Tab Break", "HTML", "Button", "Fold"}
    return [f.fieldname for f in meta.fields if f.fieldtype not in excluded and f.fieldname]

def snapshot_rows(dt, filters=None, limit=100):
    if not doctype_exists(dt):
        return {"exists": False, "rows": []}
    meta = frappe.get_meta(dt)
    fields = ["name"] + [x for x in scalar_fields(meta) if x != "name"]
    fields = fields[:24]
    try:
        rows = frappe.get_all(dt, filters=filters or {}, fields=fields, limit_page_length=limit)
        return {"exists": True, "fields": fields, "rows": rows}
    except Exception as e:
        return {"exists": True, "fields": fields, "query_error": str(e), "rows": []}

# 1) Actual DocType schema, including required/link/table fields.
for dt in TARGET_DOCTYPES:
    try:
        if not doctype_exists(dt):
            REPORT["schema"][dt] = {"exists": False}
            continue
        meta = frappe.get_meta(dt)
        REPORT["schema"][dt] = {
            "exists": True,
            "autoname": getattr(meta, "autoname", None),
            "is_submittable": getattr(meta, "is_submittable", None),
            "istable": getattr(meta, "istable", None),
            "fields": [{
                "fieldname": f.fieldname,
                "label": f.label,
                "fieldtype": f.fieldtype,
                "options": f.options,
                "reqd": int(getattr(f, "reqd", 0) or 0),
                "unique": int(getattr(f, "unique", 0) or 0),
                "default": getattr(f, "default", None),
            } for f in meta.fields if f.fieldname]
        }
    except Exception as e:
        REPORT["schema"][dt] = {"exists": None, "error": str(e)}

# 2) Relevant master and UAT records.
for dt, filters in [
    ("Quality Inspection Parameter", None),
    ("Quality Inspection Parameter Group", None),
    ("Quality Inspection Template", None),
    ("Price List", None),
    ("Role", [["name", "in", ["CMP UAT Maker", "CMP UAT Checker", "Manufacturing User", "Manufacturing Manager"]]]),
    ("User", [["name", "in", ["cmp.uat.maker@example.com", "cmp.uat.checker@example.com"]]]),
    ("Warehouse", [["name", "like", "CMP UAT%"]]),
    ("BOM", {"custom_cmp_uat": 1} if doctype_exists("BOM") and frappe.get_meta("BOM").has_field("custom_cmp_uat") else [["name", "like", "%UAT%"]]),
    ("Stock Reconciliation", [["name", "like", "%UAT%"]]),
]:
    try:
        REPORT["records"][dt] = snapshot_rows(dt, filters, 200)
    except Exception as e:
        REPORT["records"][dt] = {"error": str(e)}

# 3) Exact existing QC template child rows and linked parameter validity.
try:
    if doctype_exists("Quality Inspection Template"):
        tm = frappe.get_meta("Quality Inspection Template")
        table_fields = [f for f in tm.fields if f.fieldtype == "Table"]
        for template_name in ["CMP PLC Outgoing", "CMP PCB Incoming", "CMP UAT QC ECP", "CMP UAT QC PLC", "CMP UAT QC HMI"]:
            if not frappe.db.exists("Quality Inspection Template", template_name):
                continue
            doc = frappe.get_doc("Quality Inspection Template", template_name)
            rows_by_table = {}
            for tf in table_fields:
                rows_by_table[tf.fieldname] = [r.as_dict() for r in doc.get(tf.fieldname)]
            REPORT["qc_templates"][template_name] = {
                "fields": {f.fieldname: doc.get(f.fieldname) for f in tm.fields if f.fieldtype != "Table" and f.fieldname},
                "tables": rows_by_table,
            }
except Exception as e:
    REPORT["errors"].append("QC template inspection: " + str(e))

# 4) Source BOM structure and component/operation details.
raw_items = set()
for lane, cfg in SOURCE.items():
    REPORT["source_boms"][lane] = {}
    for key in ["fg_bom", "sa_bom"]:
        name = cfg[key]
        try:
            if not frappe.db.exists("BOM", name):
                REPORT["source_boms"][lane][key] = {"exists": False, "name": name}
                REPORT["errors"].append("Missing source BOM: " + name)
                continue
            b = frappe.get_doc("BOM", name)
            components = []
            for r in b.items:
                raw_items.add(r.item_code)
                components.append({
                    "item_code": r.item_code, "qty": r.qty, "uom": r.uom,
                    "rate": r.rate, "amount": r.amount,
                    "bom_no": getattr(r, "bom_no", None),
                    "source_warehouse": getattr(r, "source_warehouse", None),
                })
            operations = [{
                "operation": r.operation,
                "workstation": r.workstation,
                "time_in_mins": getattr(r, "time_in_mins", None),
                "operating_cost": getattr(r, "operating_cost", None),
            } for r in b.operations]
            REPORT["source_boms"][lane][key] = {
                "name": name, "item": b.item, "docstatus": b.docstatus,
                "is_active": b.is_active, "is_default": b.is_default,
                "quantity": b.quantity, "with_operations": getattr(b, "with_operations", None),
                "components": components, "operations": operations,
            }
            if b.docstatus != 1 or not b.is_active:
                REPORT["errors"].append("Source BOM not submitted/active: " + name)
        except Exception as e:
            REPORT["source_boms"][lane][key] = {"error": str(e)}
            REPORT["errors"].append("Source BOM inspection failed: " + name + " / " + str(e))

# 5) Item price and item master for all source BOM materials.
raw_items.add("RM-PCB-ECP")
raw_items.add(SPECIAL_ITEM)
REPORT["records"]["source_material_items"] = {}
for code in sorted(raw_items):
    try:
        if not frappe.db.exists("Item", code):
            REPORT["records"]["source_material_items"][code] = {"exists": False}
            continue
        item = frappe.get_doc("Item", code)
        price_rows = frappe.get_all("Item Price", filters={"item_code": code, "buying": 1},
            fields=["name", "price_list", "price_list_rate", "uom", "currency", "valid_from", "valid_upto"],
            order_by="valid_from desc", limit=5)
        REPORT["records"]["source_material_items"][code] = {
            "exists": True, "stock_uom": item.stock_uom, "is_stock_item": item.is_stock_item,
            "item_group": item.item_group, "valuation_rate": getattr(item, "valuation_rate", None),
            "default_warehouse": getattr(item, "default_warehouse", None),
            "buying_prices": price_rows,
        }
    except Exception as e:
        REPORT["records"]["source_material_items"][code] = {"error": str(e)}

# 6) Company, accounts, cost center, customer/supplier and selling price.
for dt, name, wanted in [
    ("Company", COMPANY, ["abbr", "default_currency", "default_warehouse", "default_cost_center", "default_expense_account", "default_income_account", "default_inventory_account"]),
    ("Customer", "PT Tirta Investama", ["customer_name", "customer_group", "territory", "disabled"]),
    ("Supplier", "PT Sirkuit Nusa Simulasi", ["supplier_name", "supplier_group", "country", "disabled"]),
    ("Cost Center", "Main - PCMP", ["cost_center_name", "company", "is_group"]),
    ("Warehouse", "All Warehouses - PCMP", ["warehouse_name", "company", "parent_warehouse", "is_group"]),
    ("Item", SPECIAL_ITEM, ["item_name", "stock_uom", "is_stock_item", "item_group", "default_bom", "valuation_rate"]),
]:
    try:
        if not frappe.db.exists(dt, name):
            REPORT["records"][dt + ":" + name] = {"exists": False}
            continue
        meta = frappe.get_meta(dt)
        fields = [f for f in wanted if meta.has_field(f)]
        doc = frappe.get_doc(dt, name)
        REPORT["records"][dt + ":" + name] = {"exists": True, "name": name,
            "values": {f: doc.get(f) for f in fields}}
    except Exception as e:
        REPORT["records"][dt + ":" + name] = {"error": str(e)}

try:
    REPORT["records"]["selling_price_FG-ECP-004"] = snapshot_rows(
        "Item Price", {"item_code": "FG-ECP-004", "price_list": "CMP Selling", "selling": 1}, 20)
except Exception as e:
    REPORT["records"]["selling_price_FG-ECP-004"] = {"error": str(e)}

# 7) Maker-checker workflow and custom request fields/transitions.
try:
    wf_name = "CMP UAT BOM Change Request Approval"
    if frappe.db.exists("Workflow", wf_name):
        wf = frappe.get_doc("Workflow", wf_name)
        REPORT["workflow"] = {
            "name": wf.name, "document_type": wf.document_type, "is_active": wf.is_active,
            "workflow_state_field": wf.workflow_state_field,
            "states": [r.as_dict() for r in wf.states],
            "transitions": [r.as_dict() for r in wf.transitions],
        }
    else:
        REPORT["workflow"] = {"exists": False}
except Exception as e:
    REPORT["workflow"] = {"error": str(e)}

try:
    dt = "CMP UAT BOM Change Request"
    if doctype_exists(dt):
        m = frappe.get_meta(dt)
        REPORT["change_request"] = {
            "exists": True, "is_submittable": getattr(m, "is_submittable", None),
            "fields": [{"fieldname": f.fieldname, "label": f.label, "fieldtype": f.fieldtype,
                        "options": f.options, "reqd": int(getattr(f, "reqd", 0) or 0)}
                       for f in m.fields if f.fieldname],
            "existing": snapshot_rows(dt, None, 50),
        }
    else:
        REPORT["change_request"] = {"exists": False}
except Exception as e:
    REPORT["change_request"] = {"error": str(e)}

# 8) Workstations and current UAT Bin balances; no stock changes.
for ws in ["WS03", "WS04"]:
    try:
        if frappe.db.exists("Workstation", ws):
            d = frappe.get_doc("Workstation", ws)
            m = frappe.get_meta("Workstation")
            wanted = [f for f in ["workstation_name", "workstation_type", "production_capacity", "hour_rate", "holiday_list", "disabled"] if m.has_field(f)]
            REPORT["records"]["Workstation:" + ws] = {"exists": True, "values": {f: d.get(f) for f in wanted}}
        else:
            REPORT["records"]["Workstation:" + ws] = {"exists": False}
    except Exception as e:
        REPORT["records"]["Workstation:" + ws] = {"error": str(e)}

try:
    if doctype_exists("Bin"):
        bm = frappe.get_meta("Bin")
        fields = [f for f in ["item_code", "warehouse", "actual_qty", "projected_qty", "reserved_qty", "ordered_qty", "valuation_rate"] if bm.has_field(f)]
        REPORT["uat_stock"]["bins"] = frappe.get_all("Bin", filters=[["warehouse", "like", UAT_WH_PREFIX + "%"]],
            fields=fields, limit_page_length=500)
    else:
        REPORT["uat_stock"]["bins"] = []
except Exception as e:
    REPORT["uat_stock"]["error"] = str(e)

# 9) Structural checks only; no records are created or modified.
def has_field(dt, field):
    return doctype_exists(dt) and frappe.get_meta(dt).has_field(field)

required_fields = {
    "Stock Reconciliation": ["company", "purpose", "posting_date", "posting_time", "set_posting_time", "expense_account", "cost_center", "items"],
    "Stock Reconciliation Item": ["item_code", "warehouse", "qty", "valuation_rate"],
    "Item Price": ["item_code", "price_list", "price_list_rate", "buying", "selling", "uom", "currency"],
    "Warehouse": ["warehouse_name", "company", "parent_warehouse", "is_group"],
    "BOM": ["item", "quantity", "items", "operations", "is_active", "is_default", "custom_cmp_uat", "custom_cmp_uat_key"],
    "BOM Item": ["item_code", "qty", "uom", "rate", "source_warehouse", "bom_no"],
}
for dt, fields in required_fields.items():
    for f in fields:
        ok = has_field(dt, f)
        REPORT["checks"].append({"check": dt + "." + f, "pass": ok})
        if not ok:
            REPORT["errors"].append("Missing required field: " + dt + "." + f)

# Specific QC Link validation.
try:
    if doctype_exists("Quality Inspection Template"):
        tm = frappe.get_meta("Quality Inspection Template")
        qc_tables = [f for f in tm.fields if f.fieldtype == "Table"]
        REPORT["checks"].append({"check": "Quality Inspection Template has child table", "pass": bool(qc_tables)})
        for tf in qc_tables:
            child_dt = tf.options
            child_meta = frappe.get_meta(child_dt)
            link_fields = [{"fieldname": f.fieldname, "options": f.options}
                           for f in child_meta.fields if f.fieldtype == "Link"]
            REPORT["checks"].append({"check": "QC child table " + child_dt + " link schema", "pass": bool(link_fields), "links": link_fields})
            for lf in link_fields:
                if lf["options"] and not doctype_exists(lf["options"]):
                    REPORT["errors"].append("QC child Link target missing: " + lf["options"])
except Exception as e:
    REPORT["errors"].append("QC schema check: " + str(e))

REPORT["error_count"] = len(REPORT["errors"])
REPORT_PATH = "/tmp/CMP_UAT_FINAL_COMPATIBILITY.json"
with open(REPORT_PATH, "w") as f:
    json.dump(REPORT, f, indent=2, default=str)
print("CMP UAT FINAL COMPATIBILITY SNAPSHOT COMPLETE")
print("SITE:", REPORT["site"])
print("SCHEMA DOCTYPES:", len(REPORT["schema"]))
print("QC TEMPLATES INSPECTED:", list(REPORT["qc_templates"].keys()))
print("SOURCE BOM LANES:", list(REPORT["source_boms"].keys()))
print("UAT BIN ROWS:", len(REPORT.get("uat_stock", {}).get("bins", [])))
print("STRUCTURAL ERRORS:", REPORT["error_count"])
print("OUTPUT:", REPORT_PATH)
print("READ ONLY: NO DATABASE MODIFICATIONS")
print(json.dumps({
    "qc_templates": REPORT["qc_templates"],
    "qc_parameter_records": REPORT["records"].get("Quality Inspection Parameter", {}),
    "qc_parameter_groups": REPORT["records"].get("Quality Inspection Parameter Group", {}),
    "change_request": REPORT["change_request"],
    "workflow": REPORT["workflow"],
    "uat_warehouses": REPORT["records"].get("Warehouse", {}),
    "uat_boms": REPORT["records"].get("BOM", {}),
    "uat_stock": REPORT["uat_stock"],
    "errors": REPORT["errors"],
}, indent=2, default=str))
