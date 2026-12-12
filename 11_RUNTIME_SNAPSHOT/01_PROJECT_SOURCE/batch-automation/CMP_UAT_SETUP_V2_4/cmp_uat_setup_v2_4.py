# -*- coding: utf-8 -*-
"""CMP UAT V2.4 - safe, idempotent ERPNext setup for site frontend."""
import frappe, json, math, traceback
from frappe.utils import today, nowtime

SITE = "frontend"
COMPANY = "PT Cakrawala Manufaktur Presisi"
ABBR = "PCMP"
CUSTOMER = "PT Tirta Investama"
SUPPLIER = "PT Sirkuit Nusa Simulasi"
REPORT_PATH = "/tmp/cmp_uat_setup_v2_4_report.json"
SPECIAL_ZERO_ITEM = "RM-PCB-ECP-UAT"
BASE_TEST_QTY = 3
BUFFER_MULTIPLIER = 3

SOURCE = {
 "ECP":{"fg":"FG-ECP-004","fg_bom":"BOM-FG-ECP-004-001","sa":"SA-ECP","sa_bom":"BOM-SA-ECP-001"},
 "PLC":{"fg":"FG-PLC-001","fg_bom":"BOM-FG-PLC-001-004","sa":"SA-PLC","sa_bom":"BOM-SA-PLC-001"},
 "HMI":{"fg":"FG-HMI-001","fg_bom":"BOM-FG-HMI-001-001","sa":"SA-HMI","sa_bom":"BOM-SA-HMI-001"},
}
LABELS = {
 "ECP":{"RM":"CMP UAT ECP RM","WIP":"CMP UAT ECP WIP","FG":"CMP UAT ECP FG","QC":"CMP UAT ECP Karantina"},
 "PLC":{"RM":"CMP UAT PLC RM","WIP":"CMP UAT PLC WIP","FG":"CMP UAT PLC FG","QC":"CMP UAT PLC Karantina"},
 "HMI":{"RM":"CMP UAT HMI RM","WIP":"CMP UAT HMI WIP","FG":"CMP UAT HMI FG","QC":"CMP UAT HMI Karantina"},
}
REPORT = {"version":"2.4","site":SITE,"company":COMPANY,"mode":"APPLY","status":"STARTED",
 "created":{"warehouses":[],"items":[],"price_lists":[],"item_prices":[],"quality_templates":[],"boms":[],"stock_reconciliations":[],"change_requests":[]},
 "reused":{"warehouses":[],"items":[],"quality_templates":[],"boms":[],"stock_reconciliations":[]},
 "stock_plan":{},"checks":{},"warnings":[],"errors":[]}
WH = {}

def log(s): print(s)
def write_report():
    with open(REPORT_PATH,"w") as f: json.dump(REPORT,f,indent=2,default=str)
def stop(s):
    REPORT["errors"].append(s); REPORT["status"]="PREFLIGHT_FAILED"; write_report(); raise RuntimeError(s)
def exists(dt,n): return bool(frappe.db.exists(dt,n))
def has(dt,f): return frappe.get_meta(dt).has_field(f)
def commit(): frappe.db.commit()
def rollback():
    try: frappe.db.rollback()
    except Exception: pass
def whname(label): return f"{label} - {ABBR}"

def latest_price(item_code,buying=1,price_list=None):
    filters={"item_code":item_code,"buying":buying}
    if price_list: filters["price_list"]=price_list
    rows=frappe.get_all("Item Price",filters=filters,
        fields=["price_list_rate","uom","currency","valid_from","price_list"],
        order_by="valid_from desc",limit=1)
    if rows: return rows[0]
    item=frappe.get_doc("Item",item_code)
    rate=getattr(item,"valuation_rate",0) or 0
    if rate: return {"price_list_rate":rate,"uom":item.stock_uom,"currency":"IDR"}
    return None

def preflight():
    log("========== CMP UAT V2.4 PREFLIGHT ==========")
    if getattr(frappe.local,"site",None) and frappe.local.site != SITE:
        stop(f"Site aktif {frappe.local.site}, bukan {SITE}.")
    for dt,n in [("Company",COMPANY),("Customer",CUSTOMER),("Supplier",SUPPLIER),
                 ("Warehouse",f"All Warehouses - {ABBR}"),
                 ("Stock Reconciliation","MAT-RECO-2026-00001"),
                 ("Role","CMP UAT Maker"),("Role","CMP UAT Checker"),("Role","Manufacturing User"),
                 ("User","cmp.uat.maker@example.com"),("User","cmp.uat.checker@example.com"),
                 ("DocType","CMP UAT BOM Change Request"),
                 ("Workflow","CMP UAT BOM Change Request Approval")]:
        if not exists(dt,n): stop(f"Prerequisite tidak ditemukan: {dt} / {n}")
    if not frappe.get_doc("Warehouse",f"All Warehouses - {ABBR}").is_group:
        stop("All Warehouses - PCMP bukan warehouse group.")
    for dt,f in [("BOM","custom_cmp_uat"),("BOM","custom_cmp_uat_key"),
                 ("BOM Item","source_warehouse"),("BOM Item","bom_no"),
                 ("Stock Reconciliation","items"),("Stock Reconciliation","expense_account"),
                 ("Stock Reconciliation","cost_center"),("Stock Reconciliation Item","item_code"),
                 ("Stock Reconciliation Item","warehouse"),("Stock Reconciliation Item","qty"),
                 ("Stock Reconciliation Item","valuation_rate")]:
        if not has(dt,f): stop(f"Field wajib tidak ada: {dt}.{f}")
    for lane,cfg in SOURCE.items():
        for k in ("fg","sa"):
            if not exists("Item",cfg[k]): stop(f"Item sumber tidak ada: {cfg[k]}")
        for k in ("fg_bom","sa_bom"):
            if not exists("BOM",cfg[k]): stop(f"BOM sumber tidak ada: {cfg[k]}")
            b=frappe.get_doc("BOM",cfg[k])
            if b.docstatus != 1 or not b.is_active: stop(f"BOM sumber tidak submitted/aktif: {cfg[k]}")
        if not exists("Workstation","WS03") or not exists("Workstation","WS04"):
            stop("WS03/WS04 tidak ditemukan; M03 tidak dapat disiapkan.")
    if not exists("Item","RM-PCB-ECP"): stop("RM-PCB-ECP tidak ditemukan.")
    if not exists("Cost Center","Main - PCMP"): stop("Main - PCMP tidak ditemukan.")
    # Validate buying/valuation rates for every raw component before any APPLY changes.
    for lane,cfg in SOURCE.items():
        for bname in (cfg["fg_bom"],cfg["sa_bom"]):
            b=frappe.get_doc("BOM",bname)
            for row in b.items:
                code=row.item_code
                if code in (cfg["sa"],): 
                    continue
                lookup="RM-PCB-ECP" if (lane=="ECP" and code=="RM-PCB-ECP") else code
                rate=latest_price(lookup)
                if not rate or not float(rate.get("price_list_rate") or 0):
                    stop(f"Buying/valuation rate belum tersedia untuk bahan {lookup} (lane {lane}).")
    for dt,field in [("Price List","price_list_name"),("Price List","currency"),
                     ("Price List","buying"),("Price List","selling"),("Price List","enabled"),
                     ("Item Price","item_code"),("Item Price","price_list"),
                     ("Item Price","price_list_rate"),("Item Price","buying"),("Item Price","selling"),
                     ("Warehouse","warehouse_name"),("Warehouse","parent_warehouse")]:
        if not has(dt,field): stop(f"Schema field tidak tersedia: {dt}.{field}")
    selling=frappe.get_all("Item Price",filters={"item_code":"FG-ECP-004","price_list":"CMP Selling","selling":1},
        fields=["price_list_rate","uom"],limit=1)
    if not selling or float(selling[0].price_list_rate or 0) != 5400000:
        stop("Harga FG-ECP-004 pada CMP Selling bukan Rp5.400.000/Nos; harga historis tidak diubah.")
    reco=frappe.get_doc("Stock Reconciliation","MAT-RECO-2026-00001")
    expense=reco.expense_account
    if not expense:
        accts=frappe.get_all("Account",filters={"company":COMPANY,"is_group":0,"root_type":"Expense"},
            fields=["name","account_name"],limit=500)
        hits=[a["name"] for a in accts if "stock adjustment" in (a.get("account_name") or "").lower()
              or "inventory adjustment" in (a.get("account_name") or "").lower()]
        if not hits: stop("Akun expense untuk Stock Reconciliation tidak ditemukan; stok tidak akan diposting.")
        expense=hits[0]
    if not exists("Account",expense): stop(f"Expense account tidak valid: {expense}")
    qmeta=frappe.get_meta("Quality Inspection Template")
    if not qmeta.has_field("quality_inspection_template_name"):
        stop("Field quality_inspection_template_name tidak ditemukan.")
    qtables=[f for f in qmeta.fields if f.fieldtype=="Table"]
    if not qtables: stop("Quality Inspection Template tidak memiliki child table.")
    qchild=frappe.get_meta(qtables[0].options)
    param=next((f for f in ("specification","parameter","parameter_name") if qchild.has_field(f)),None)
    if not param: stop("Child Quality Inspection Template tidak memiliki field parameter yang dikenali.")
    wf=frappe.get_doc("Workflow","CMP UAT BOM Change Request Approval")
    if not wf.is_active or wf.document_type!="CMP UAT BOM Change Request":
        stop("Workflow Maker-Checker tidak aktif/tidak cocok.")
    for state in ("CMP UAT Draft","CMP UAT Pending Approval","CMP UAT Approved"):
        if not exists("Workflow State",state): stop(f"Workflow State hilang: {state}")
    for action in ("Submit for Approval","Approve"):
        if not exists("Workflow Action Master",action): stop(f"Workflow Action Master hilang: {action}")
    REPORT["checks"]["expense_account"]=expense
    REPORT["checks"]["selling_price"]={"price_list":"CMP Selling","item":"FG-ECP-004","rate":5400000,"uom":"Nos"}
    REPORT["checks"]["quality_template_child"]={"doctype":qtables[0].options,"parameter_field":param}
    REPORT["checks"]["source_boms"]={lane:{k:cfg[k] for k in ("fg","fg_bom","sa","sa_bom")} for lane,cfg in SOURCE.items()}
    REPORT["checks"]["stock_policy"]={"base_test_qty":BASE_TEST_QTY,"buffer_multiplier":BUFFER_MULTIPLIER,
       "zero_stock_item":SPECIAL_ZERO_ITEM,"historical_data_modified":False}
    REPORT["status"]="PREFLIGHT_PASS"; write_report()
    log("PREFLIGHT PASS"); return expense

def ensure_warehouse(label):
    full=whname(label)
    if exists("Warehouse",full):
        w=frappe.get_doc("Warehouse",full)
        if w.company!=COMPANY or w.parent_warehouse!=f"All Warehouses - {ABBR}" or w.is_group:
            raise RuntimeError(f"Warehouse existing tidak sesuai: {full}")
        REPORT["reused"]["warehouses"].append(full); return full
    d=frappe.new_doc("Warehouse"); d.warehouse_name=label; d.company=COMPANY
    d.parent_warehouse=f"All Warehouses - {ABBR}"; d.is_group=0
    d.insert(ignore_permissions=True); commit()
    REPORT["created"]["warehouses"].append(d.name); return d.name

def setup_warehouses():
    for lane,roles in LABELS.items():
        WH[lane]={}
        for role,label in roles.items(): WH[lane][role]=ensure_warehouse(label)
    WH["SCRAP"]=ensure_warehouse("CMP UAT Scrap")
    log("WAREHOUSES READY: 13")

def ensure_special_item():
    code=SPECIAL_ZERO_ITEM
    if exists("Item",code):
        item=frappe.get_doc("Item",code)
        if item.stock_uom!="Nos" or not item.is_stock_item: raise RuntimeError(f"{code} existing tapi bukan stok Nos.")
        REPORT["reused"]["items"].append(code); return
    src=frappe.get_doc("Item","RM-PCB-ECP")
    d=frappe.copy_doc(src); d.name=None; d.item_code=code; d.item_name="PCB Panel kontrol pompa - UAT"
    # V2.3 root cause fix: clear inherited default BOM before Item.insert().
    if d.meta.has_field("default_bom"): d.default_bom=None
    if d.meta.has_field("default_warehouse"): d.default_warehouse=None
    if d.meta.has_field("item_defaults"):
        d.set("item_defaults",[])
        d.append("item_defaults",{"company":COMPANY,"default_warehouse":WH["ECP"]["RM"]})
    d.insert(ignore_permissions=True); commit()
    REPORT["created"]["items"].append(code)

def ensure_price_list(name,buying,selling):
    if exists("Price List",name):
        p=frappe.get_doc("Price List",name)
        if int(p.buying or 0)!=int(buying) or int(p.selling or 0)!=int(selling):
            raise RuntimeError(f"Price List {name} bertipe berbeda.")
        return name
    d=frappe.new_doc("Price List"); d.price_list_name=name; d.currency="IDR"
    d.buying=buying; d.selling=selling; d.enabled=1
    d.insert(ignore_permissions=True); commit()
    REPORT["created"]["price_lists"].append(name); return d.name

def ensure_item_price(item,plist,rate,uom):
    rows=frappe.get_all("Item Price",filters={"item_code":item,"price_list":plist,"buying":1,"selling":0},
        fields=["name","price_list_rate"],limit=3)
    if rows:
        if float(rows[0].price_list_rate or 0)!=float(rate):
            raise RuntimeError(f"Item Price konflik {item}/{plist}; tidak dioverwrite.")
        return
    d=frappe.new_doc("Item Price"); d.item_code=item; d.price_list=plist
    d.price_list_rate=rate; d.currency="IDR"; d.uom=uom or "Nos"; d.buying=1; d.selling=0
    if d.meta.has_field("valid_from"): d.valid_from=today()
    d.insert(ignore_permissions=True); commit(); REPORT["created"]["item_prices"].append(d.name)

def ensure_buying_price():
    src=latest_price("RM-PCB-ECP")
    if not src or not float(src.get("price_list_rate") or 0):
        raise RuntimeError("Harga beli RM-PCB-ECP tidak ditemukan.")
    plist=ensure_price_list("CMP UAT Buying",1,0)
    ensure_item_price(SPECIAL_ZERO_ITEM,plist,float(src["price_list_rate"]),src.get("uom") or "Nos")
    REPORT["checks"]["uat_buying_price"]={"price_list":plist,"item":SPECIAL_ZERO_ITEM,
        "rate":src["price_list_rate"],"uom":src.get("uom")}

def ensure_qc_template(lane,item):
    name=f"CMP UAT QC {lane}"
    if exists("Quality Inspection Template",name):
        REPORT["reused"]["quality_templates"].append(name); return name
    meta=frappe.get_meta("Quality Inspection Template")
    table=next(f for f in meta.fields if f.fieldtype=="Table")
    child=frappe.get_meta(table.options)
    param=next(f for f in ("specification","parameter","parameter_name") if child.has_field(f))
    d=frappe.new_doc("Quality Inspection Template")
    d.quality_inspection_template_name=name
    if meta.has_field("item_code"): d.item_code=item
    if meta.has_field("process_description"):
        d.process_description="Pemeriksaan akhir UAT: visual, kontinuitas, dan fungsi."
    for label in ("Pemeriksaan visual panel","Uji kontinuitas terminal","Uji fungsi produk"):
        row={param:label}
        if child.has_field("value"): row["value"]="Sesuai"
        if child.has_field("numeric"): row["numeric"]=0
        d.append(table.fieldname,row)
    d.insert(ignore_permissions=True); commit()
    REPORT["created"]["quality_templates"].append(d.name); return d.name


def find_uat_bom(key):
    rows=frappe.get_all("BOM",filters={"custom_cmp_uat_key":key},
        fields=["name","item","docstatus","is_active"],limit=3)
    if not rows: return None
    if len(rows)>1: raise RuntimeError(f"Duplikat custom_cmp_uat_key={key}")
    row=rows[0]
    expected={"ECP_SA":"SA-ECP","ECP_FG":"FG-ECP-004",
              "PLC_SA":"SA-PLC","PLC_FG":"FG-PLC-001",
              "HMI_SA":"SA-HMI","HMI_FG":"FG-HMI-001"}[key]
    if row.item!=expected or row.docstatus!=1 or not row.is_active:
        raise RuntimeError(f"BOM UAT {row.name} ada tetapi belum valid; tidak dihapus.")
    REPORT["reused"]["boms"].append(row.name); return row.name

def make_uat_bom(lane,kind,source_name,key,sub_bom=None,qc=None):
    old=find_uat_bom(key)
    if old: return old
    src=frappe.get_doc("BOM",source_name)
    d=frappe.copy_doc(src); d.name=None; d.docstatus=0; d.amended_from=None
    d.is_active=1; d.is_default=0
    if d.meta.has_field("exploded_items"): d.set("exploded_items",[])
    d.custom_cmp_uat=1; d.custom_cmp_uat_key=key
    d.set_rate_of_sub_assembly_item_based_on_bom=1
    d.default_source_warehouse=WH[lane]["RM"]
    d.default_target_warehouse=WH[lane]["WIP"] if kind=="SA" else WH[lane]["FG"]
    if kind=="FG":
        d.inspection_required=1
        if d.meta.has_field("quality_inspection_template"): d.quality_inspection_template=qc
    else:
        d.inspection_required=0
    for row in d.items:
        if lane=="ECP" and kind=="SA" and row.item_code=="RM-PCB-ECP":
            row.item_code=SPECIAL_ZERO_ITEM
        if kind=="FG" and row.item_code==SOURCE[lane]["sa"]:
            row.bom_no=sub_bom; row.source_warehouse=WH[lane]["WIP"]
            if row.meta.has_field("do_not_explode"): row.do_not_explode=0
            if row.meta.has_field("is_sub_assembly_item"): row.is_sub_assembly_item=1
        else:
            row.source_warehouse=WH[lane]["RM"]
    # UAT copies deliberately share the A-line integration/testing bottleneck for M03.
    # Original BOMs and Workstation master records are not changed.
    for op in d.operations:
        op_name=(op.operation or "").upper()
        if "INTEGRASI" in op_name: op.workstation="WS03"
        elif "UJI" in op_name: op.workstation="WS04"
        if op.meta.has_field("source_warehouse"): op.source_warehouse=WH[lane]["RM"]
        if op.meta.has_field("wip_warehouse"): op.wip_warehouse=WH[lane]["WIP"]
        if op.meta.has_field("fg_warehouse"):
            op.fg_warehouse=WH[lane]["WIP"] if kind=="SA" else WH[lane]["FG"]
    try:
        if hasattr(d,"calculate_cost"): d.calculate_cost()
    except Exception as e:
        REPORT["warnings"].append(f"Cost recalculation {key}: {str(e)}")
    d.insert(ignore_permissions=True); d.submit(); commit()
    REPORT["created"]["boms"].append({"key":key,"name":d.name,"item":d.item})
    return d.name

def setup_boms_qc():
    templates={}
    for lane,cfg in SOURCE.items():
        templates[lane]=ensure_qc_template(lane,cfg["fg"])
    boms={}
    for lane,cfg in SOURCE.items():
        boms[lane+"_SA"]=make_uat_bom(lane,"SA",cfg["sa_bom"],lane+"_SA")
    for lane,cfg in SOURCE.items():
        boms[lane+"_FG"]=make_uat_bom(lane,"FG",cfg["fg_bom"],lane+"_FG",
            sub_bom=boms[lane+"_SA"],qc=templates[lane])
    REPORT["checks"]["uat_boms"]=boms
    REPORT["checks"]["quality_templates"]=templates
    return boms

def explode_bom(bom_name,qty,totals,seen=None):
    seen=seen or set()
    if bom_name in seen: raise RuntimeError(f"BOM circular: {bom_name}")
    seen=set(seen); seen.add(bom_name)
    b=frappe.get_doc("BOM",bom_name)
    base=float(b.quantity or 1)
    if base<=0: raise RuntimeError(f"BOM quantity invalid: {bom_name}")
    factor=float(qty)/base
    for row in b.items:
        need=float(row.qty or 0)*factor
        if row.bom_no and exists("BOM",row.bom_no):
            explode_bom(row.bom_no,need,totals,seen)
        else:
            totals[row.item_code]=totals.get(row.item_code,0)+need

def item_rate(item_code):
    src=latest_price(item_code)
    if item_code==SPECIAL_ZERO_ITEM: src=latest_price("RM-PCB-ECP")
    if not src or not float(src.get("price_list_rate") or 0):
        raise RuntimeError(f"Valuation/buying rate tidak ada untuk {item_code}")
    return float(src["price_list_rate"])

def ledger_exists(warehouse):
    filters={"warehouse":warehouse}
    if has("Stock Ledger Entry","is_cancelled"): filters["is_cancelled"]=0
    return bool(frappe.db.exists("Stock Ledger Entry",filters))

def create_opening_stock(lane,bom_name,expense_account):
    warehouse=WH[lane]["RM"]
    if ledger_exists(warehouse):
        REPORT["reused"]["stock_reconciliations"].append(
            {"lane":lane,"warehouse":warehouse,"status":"LEDGER_EXISTS_NO_REPOST"})
        REPORT["stock_plan"][lane]={"status":"existing ledger; no repost"}
        return
    need={}
    explode_bom(bom_name,1,need)
    rows=[]
    for code,per_unit in sorted(need.items()):
        if code==SPECIAL_ZERO_ITEM: continue  # intentional M02 shortage
        qty=math.ceil(float(per_unit)*BASE_TEST_QTY*BUFFER_MULTIPLIER*1000)/1000
        item=frappe.get_doc("Item",code)
        rate=item_rate(code)
        rows.append({"item_code":code,"warehouse":warehouse,"qty":qty,
                     "valuation_rate":rate,"stock_uom":item.stock_uom,
                     "item_name":item.item_name,"item_group":item.item_group})
    if not rows: raise RuntimeError(f"Opening stock lane {lane} kosong.")
    doc=frappe.new_doc("Stock Reconciliation")
    doc.company=COMPANY; doc.purpose="Opening Stock"
    doc.posting_date=today(); doc.posting_time=nowtime(); doc.set_posting_time=1
    doc.expense_account=expense_account; doc.cost_center="Main - PCMP"
    for row in rows: doc.append("items",row)
    doc.insert(ignore_permissions=True); doc.submit(); commit()
    REPORT["created"]["stock_reconciliations"].append(
        {"lane":lane,"name":doc.name,"warehouse":warehouse,"item_count":len(rows)})
    REPORT["stock_plan"][lane]={"status":"created","document":doc.name,
        "warehouse":warehouse,"items":rows,
        "buffer":f"{BASE_TEST_QTY} units x {BUFFER_MULTIPLIER} buffer"}
    log(f"OPENING STOCK {lane}: {doc.name} / {len(rows)} items")

def setup_stock(boms,expense_account):
    for lane in ("ECP","PLC","HMI"):
        create_opening_stock(lane,boms[lane+"_FG"],expense_account)
    REPORT["checks"]["shortage_item"]={"item":SPECIAL_ZERO_ITEM,
        "warehouse":WH["ECP"]["RM"],"opening_stock":0}

def setup_maker_checker():
    maker=frappe.get_doc("User","cmp.uat.maker@example.com")
    checker=frappe.get_doc("User","cmp.uat.checker@example.com")
    if not any(r.role=="Manufacturing User" for r in maker.roles):
        maker.append("roles",{"role":"Manufacturing User"})
    maker.set("roles",[r for r in maker.roles if r.role!="Manufacturing Manager"])
    if not any(r.role=="CMP UAT Maker" for r in maker.roles):
        maker.append("roles",{"role":"CMP UAT Maker"})
    maker.save(ignore_permissions=True); commit()

    if not any(r.role=="Manufacturing Manager" for r in checker.roles):
        checker.append("roles",{"role":"Manufacturing Manager"})
    if not any(r.role=="CMP UAT Checker" for r in checker.roles):
        checker.append("roles",{"role":"CMP UAT Checker"})
    checker.save(ignore_permissions=True); commit()

    wf=frappe.get_doc("Workflow","CMP UAT BOM Change Request Approval")
    for s in wf.states:
        if s.state=="CMP UAT Draft": s.allow_edit="CMP UAT Maker"
        elif s.state in ("CMP UAT Pending Approval","CMP UAT Approved"):
            s.allow_edit="CMP UAT Checker"
    for t in wf.transitions: t.allow_self_approval=0
    wf.save(ignore_permissions=True); commit()
    REPORT["checks"]["maker_roles"]=sorted([r.role for r in frappe.get_doc("User","cmp.uat.maker@example.com").roles])
    REPORT["checks"]["checker_roles"]=sorted([r.role for r in frappe.get_doc("User","cmp.uat.checker@example.com").roles])
    REPORT["checks"]["workflow_allow_self_approval"]=0

def ensure_m04_request(ecp_fg_bom):
    title="M04 - Revisi BOM FG-ECP-004: kabel 3,5 m menjadi 4,0 m"
    rows=frappe.get_all("CMP UAT BOM Change Request",
        filters={"request_title":title},fields=["name"],limit=1)
    if rows:
        REPORT["checks"]["m04_request"]=rows[0]["name"]; return rows[0]["name"]
    d=frappe.new_doc("CMP UAT BOM Change Request")
    d.request_title=title; d.target_bom=ecp_fg_bom; d.item="FG-ECP-004"
    d.change_reason=("Penyesuaian panjang kabel untuk memberi ruang instalasi dan mengurangi risiko kabel terlalu tegang.")
    d.old_wire_qty_m=3.5; d.new_wire_qty_m=4.0; d.variance_per_unit=4500
    d.maker_notes=("Harga RM-WIRE Rp9.000/m; kenaikan 0,5 m menambah biaya Rp4.500 per unit.")
    if d.meta.has_field("workflow_state"): d.workflow_state="CMP UAT Draft"
    d.insert(ignore_permissions=True); commit()
    REPORT["created"]["change_requests"].append(d.name)
    REPORT["checks"]["m04_request"]=d.name
    return d.name

def final_audit(boms):
    audit={"warehouse_count":13,"warehouses":WH,"boms":{}}
    for key,name in boms.items():
        b=frappe.get_doc("BOM",name)
        audit["boms"][key]={"name":name,"item":b.item,"docstatus":b.docstatus,
            "active":b.is_active,"default":b.is_default,"components":len(b.items),
            "operations":len(b.operations),"uat_key":getattr(b,"custom_cmp_uat_key",None)}
    audit["selling_price"]=frappe.get_all("Item Price",
        filters={"item_code":"FG-ECP-004","price_list":"CMP Selling","selling":1},
        fields=["price_list_rate","uom"],limit=1)
    audit["special_zero_item_exists"]=exists("Item",SPECIAL_ZERO_ITEM)
    audit["m04_request"]=REPORT["checks"].get("m04_request")
    REPORT["checks"]["final_audit"]=audit

def main():
    try:
        expense=preflight()
        log("========== APPLY V2.4 ==========")
        setup_warehouses()
        ensure_special_item()
        ensure_buying_price()
        boms=setup_boms_qc()
        setup_maker_checker()
        setup_stock(boms,expense)
        ensure_m04_request(boms["ECP_FG"])
        final_audit(boms)
        REPORT["status"]="APPLY_PASS"
        REPORT["historical_data_modified"]=False
        REPORT["company_defaults_modified"]=False
        REPORT["transactions_created"]=[]
        write_report()
        log("========== CMP UAT V2.4 APPLY PASS ==========")
        log(json.dumps(REPORT,indent=2,default=str))
        log("Historical transactions untouched; no SO/WO/DN/SI created.")
    except Exception as e:
        rollback()
        REPORT["status"]="PARTIAL_OR_FAILED"
        REPORT["errors"].append(str(e))
        REPORT["traceback"]=traceback.format_exc()
        write_report()
        log("CMP UAT V2.4 FAILED/PARTIAL: "+str(e))
        log(traceback.format_exc())
        raise

main()
