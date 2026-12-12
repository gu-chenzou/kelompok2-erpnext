#!/usr/bin/env bash
# CMP UAT Setup V2.3 — PT Cakrawala Manufaktur Presisi
# ERPNext v16 | Site: frontend
# Isolated UAT warehouses; no historical transactions or company defaults are modified.
set -Eeuo pipefail

SITE="frontend"
APP_DIR="/opt/migration/apps/erpnext"
BACKUP_ROOT="/root/backups/cmp-uat-v2_3"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="${BACKUP_ROOT}/${STAMP}"
PY_HOST="/tmp/cmp_uat_setup_v2_3.py"
LOG="${BACKUP_DIR}/setup.log"

fail(){ echo "[FATAL] $*" >&2; exit 1; }
info(){ echo; echo "[$(date '+%F %T')] $*"; }

[[ $EUID -eq 0 ]] || fail "Jalankan sebagai root."
command -v docker >/dev/null 2>&1 || fail "Docker tidak ditemukan."
[[ -f "${APP_DIR}/docker-compose.yml" ]] || fail "Compose ERPNext tidak ditemukan di ${APP_DIR}."

COMPOSE=(docker compose -p erpnext -f "${APP_DIR}/docker-compose.yml")
[[ -f "${APP_DIR}/docker-compose.override.yml" ]] && COMPOSE+=(-f "${APP_DIR}/docker-compose.override.yml")
BACKEND="$("${COMPOSE[@]}" ps -q backend | head -n1)"
[[ -n "${BACKEND}" ]] || fail "Container backend project erpnext tidak ditemukan."
[[ "$(docker inspect -f '{{.State.Running}}' "${BACKEND}")" == "true" ]] || fail "Container backend tidak running."
docker exec "${BACKEND}" test -d "/home/frappe/frappe-bench/sites/${SITE}" || fail "Site ${SITE} tidak ditemukan."

mkdir -p "${BACKUP_DIR}/reports" "${BACKUP_DIR}/site-backup"
chmod 700 "${BACKUP_DIR}"

cat > "${PY_HOST}" <<'PYCODE'
import frappe, json, os, traceback, secrets, string
from frappe.utils import nowdate, nowtime, flt

SITE = "frontend"
COMPANY = "PT Cakrawala Manufaktur Presisi"
CURRENCY = "IDR"
BUYING_PRICE_LIST = "CMP Buying"
STOCK_ACCOUNT = "1141.000 - Persediaan Barang - PCMP"
# Confirmed from the site's Stock Settings audit (2026-12-08).
OPENING_ACCOUNT = "5110.020 - Penyesuaian Stock - PCMP"
COST_CENTER = "Main - PCMP"
CHANGE_REQUEST_DOCTYPE = "CMP UAT BOM Change Request"
MODE = os.environ.get("CMP_UAT_MODE", "PREFLIGHT").upper()
REPORT = "/tmp/CMP_UAT_SETUP_V2_3_RESULT.json"
USERS_FILE = "/tmp/CMP_UAT_SETUP_V2_3_USERS.txt"
PREFLIGHT_MARKER = "/tmp/CMP_UAT_SETUP_V2_3_PREFLIGHT_OK"
APPLY_MARKER = "/tmp/CMP_UAT_SETUP_V2_3_APPLY_OK"

WAREHOUSES = {
    "root": "CMP UAT - PCMP",
    "ecp_rm": "CMP UAT ECP RM - PCMP",
    "ecp_sa": "CMP UAT ECP SA - PCMP",
    "ecp_wip": "CMP UAT ECP WIP - PCMP",
    "ecp_fg": "CMP UAT ECP FG - PCMP",
    "ecp_qa": "CMP UAT ECP Karantina - PCMP",
    "ecp_scrap": "CMP UAT ECP Scrap - PCMP",
    "ops_rm": "CMP UAT OPS RM - PCMP",
    "ops_sa": "CMP UAT OPS SA - PCMP",
    "ops_wip": "CMP UAT OPS WIP - PCMP",
    "ops_fg": "CMP UAT OPS FG - PCMP",
    "ops_qa": "CMP UAT OPS Karantina - PCMP",
    "ops_scrap": "CMP UAT OPS Scrap - PCMP",
}

REQUIRED_CUSTOMERS = [
    "PT Tirta Investama",
    "PT Otomasi Jaya Simulasi",
    "PT Panel Rekayasa Simulasi",
    "PT Sistem Pabrik Simulasi",
]
REQUIRED_SUPPLIERS = ["PT Sirkuit Nusa Simulasi"]
REQUIRED_ITEMS = [
    "FG-ECP-004", "FG-PLC-001", "FG-HMI-001", "SA-ECP", "SA-PLC", "SA-HMI",
    "RM-PCB-ECP", "RM-PCB-PLC", "RM-PCB-HMI", "RM-PS24", "RM-HS",
    "RM-WIRE", "RM-TERM", "RM-SCREW", "RM-ECP-CAB", "RM-ECP-KIT", "RM-ECP-IO",
]
SOURCE_BOMS = {
    "ECP_FG": ("BOM-FG-ECP-004-001", "FG-ECP-004"),
    "ECP_SA": ("BOM-SA-ECP-001", "SA-ECP"),
    "PLC_FG": ("BOM-FG-PLC-001-004", "FG-PLC-001"),
    "PLC_SA": ("BOM-SA-PLC-001", "SA-PLC"),
    "HMI_FG": ("BOM-FG-HMI-001-001", "FG-HMI-001"),
    "HMI_SA": ("BOM-SA-HMI-001", "SA-HMI"),
}
BUY_RATES = {
    "RM-PCB-ECP": 820000,
    "RM-PCB-PLC": 120000,
    "RM-PCB-HMI": 180000,
    "RM-PS24": 85000,
    "RM-HS": 42000,
    "RM-WIRE": 9000,
    "RM-TERM": 4000,
    "RM-SCREW": 1000,
    "RM-ECP-CAB": 670000,
    "RM-ECP-KIT": 480000,
    "RM-ECP-IO": 210000,
}
# Buffer 3x the combined planned usage for M03-M07.
OPS_OPENING = {
    "RM-PCB-PLC": 39,
    "RM-PCB-HMI": 3,
    "RM-PS24": 42,
    "RM-HS": 42,
    "RM-WIRE": 108,
    "RM-TERM": 168,
    "RM-SCREW": 168,
}
# Buffer 3x the ECP two-unit BOM requirement, except PCB deliberately starts at zero for M02.
ECP_OPENING = {
    "RM-PS24": 6,
    "RM-ECP-CAB": 6,
    "RM-ECP-KIT": 6,
    "RM-ECP-IO": 12,
    "RM-WIRE": 21,
    "RM-TERM": 60,
    "RM-SCREW": 24,
}

result = {
    "site": SITE, "company": COMPANY, "mode": MODE, "status": "STARTED",
    "historical_data_modified": False, "company_defaults_modified": False,
    "created": {"warehouses": [], "items": [], "boms": [], "quality_templates": [], "roles": [], "users": [], "stock_reconciliations": [], "change_requests": []},
    "opening_stock": {"ECP": ECP_OPENING, "OPS": OPS_OPENING, "RM-PCB-ECP-UAT": 0},
    "notes": [],
}

def stop(msg):
    raise RuntimeError(msg)

def hasfield(dt, field):
    return frappe.get_meta(dt).has_field(field)

def require_doc(dt, name):
    if not frappe.db.exists(dt, name):
        stop("Master wajib tidak ditemukan: %s / %s" % (dt, name))
    return frappe.get_doc(dt, name)

def ensure_custom_field(fieldname, label, fieldtype, options=None, default=None, insert_after="is_default"):
    name = "BOM-" + fieldname
    if frappe.db.exists("Custom Field", name):
        cf = frappe.get_doc("Custom Field", name)
        if cf.fieldtype != fieldtype or (options and cf.options != options):
            stop("Custom Field konflik: " + name)
        return name
    cf = frappe.new_doc("Custom Field")
    cf.dt = "BOM"
    cf.fieldname = fieldname
    cf.label = label
    cf.fieldtype = fieldtype
    if options:
        cf.options = options
    if default is not None:
        cf.default = str(default)
    if hasfield("BOM", insert_after):
        cf.insert_after = insert_after
    cf.hidden = 0 if fieldtype == "Link" else 1
    cf.insert(ignore_permissions=True)
    frappe.clear_cache(doctype="BOM")
    return name

def validate_source_bom(name, item):
    d = require_doc("BOM", name)
    if d.item != item or int(d.docstatus or 0) != 1 or int(d.is_active or 0) != 1:
        stop("BOM sumber tidak aktif/submit atau item tidak cocok: " + name)
    return d

def validate_preflight():
    if frappe.local.site != SITE:
        stop("Site aktif bukan frontend: " + str(frappe.local.site))
    company = require_doc("Company", COMPANY)
    if company.default_currency != CURRENCY:
        stop("Mata uang Company bukan IDR.")
    for account in [STOCK_ACCOUNT, OPENING_ACCOUNT]:
        a = require_doc("Account", account)
        if a.company != COMPANY or int(a.is_group or 0):
            stop("Akun tidak valid untuk Company: " + account)
    cc = require_doc("Cost Center", COST_CENTER)
    if cc.company != COMPANY:
        stop("Cost Center bukan milik Company.")
    root = require_doc("Warehouse", "All Warehouses - PCMP")
    if root.company != COMPANY or int(root.is_group or 0) != 1:
        stop("Parent warehouse tidak sesuai.")
    for name in REQUIRED_CUSTOMERS:
        c = require_doc("Customer", name)
        if int(c.disabled or 0):
            stop("Customer disabled: " + name)
    for name in REQUIRED_SUPPLIERS:
        s = require_doc("Supplier", name)
        if int(s.disabled or 0):
            stop("Supplier disabled: " + name)
    for code in REQUIRED_ITEMS:
        it = require_doc("Item", code)
        if int(it.disabled or 0) or int(it.is_stock_item or 0) != 1:
            stop("Item tidak aktif atau bukan stock item: " + code)
    pl = require_doc("Price List", BUYING_PRICE_LIST)
    if int(pl.enabled or 0) != 1 or int(pl.buying or 0) != 1:
        stop("CMP Buying tidak aktif sebagai Buying Price List.")
    for item, rate in BUY_RATES.items():
        rows = frappe.get_all("Item Price", filters={
            "item_code": item, "price_list": BUYING_PRICE_LIST, "buying": 1, "uom": "Meter" if item == "RM-WIRE" else "Nos"
        }, fields=["price_list_rate"], order_by="valid_from desc", limit=1)
        if not rows or abs(flt(rows[0].price_list_rate) - rate) > 0.01:
            stop("Harga beli tidak cocok/tidak ditemukan: %s, expected %s" % (item, rate))
    for key, (bom, item) in SOURCE_BOMS.items():
        validate_source_bom(bom, item)
    for ws in ["WS01","WS02","WS03","WS04","WS05","WS06","WS07","WS08"]:
        w = require_doc("Workstation", ws)
        if int(w.disabled or 0):
            stop("Workstation disabled: " + ws)
    for op, ws in [
        ("OP-PREP-A","WS01"),("OP-SUB-A","WS02"),("OP-INTEGRASI-A","WS03"),("OP-UJI-A","WS04"),
        ("OP-PREP-B","WS05"),("OP-SUB-B","WS06"),("OP-INTEGRASI-B","WS07"),("OP-UJI-B","WS08")
    ]:
        o = require_doc("Operation", op)
        if o.workstation != ws:
            stop("Operation-workstation mapping berubah: %s" % op)
    if not hasfield("Warehouse", "account"):
        stop("Field Warehouse.account tidak tersedia; hentikan agar akun persediaan tidak diasumsikan.")
    for f in ["warehouse_name","parent_warehouse","company","is_group","account"]:
        if not hasfield("Warehouse", f):
            stop("Field Warehouse tidak lengkap: " + f)
    sr = frappe.get_meta("Stock Reconciliation")
    for f in ["company","posting_date","posting_time","items"]:
        if not sr.has_field(f):
            stop("Stock Reconciliation tidak mendukung field wajib: " + f)
    if not sr.has_field("expense_account") and not sr.has_field("difference_account"):
        stop("Stock Reconciliation tidak memiliki expense_account/difference_account.")
    child = frappe.get_meta(sr.get_field("items").options)
    for f in ["item_code","warehouse","qty","valuation_rate"]:
        if not child.has_field(f):
            stop("Stock Reconciliation Item tidak memiliki field: " + f)
    for dt in ["Quality Inspection Parameter","Quality Inspection Template","Workflow","Workflow State","Role","User","Custom Field"]:
        if not frappe.db.exists("DocType", dt):
            stop("DocType tidak ditemukan: " + dt)
    qit_meta = frappe.get_meta("Quality Inspection Template")
    if not qit_meta.has_field("item_quality_inspection_parameter"):
        stop("Struktur Quality Inspection Template tidak sesuai versi yang diharapkan.")
    if not hasfield("Item","has_batch_no") or not hasfield("Item","inspection_required_before_purchase"):
        stop("Field QC/batch pada Item tidak tersedia.")
    if not hasfield("Item","has_serial_no") or not hasfield("Item","inspection_required_before_delivery"):
        stop("Field serial/QC outgoing pada Item tidak tersedia.")
    if not frappe.db.exists("Role", "Manufacturing Manager"):
        stop("Role Manufacturing Manager tidak ditemukan; tidak membuat user dengan hak yang salah.")
    # Actual site metadata audit (ERPNext V16 frontend, 2026-12-08):
    # Workflow has no parent condition/conditions field.
    # Workflow Transition contains condition and allow_self_approval.
    # To avoid changing the default Save/Submit lifecycle of every BOM,
    # Maker-Checker is isolated on a dedicated custom DocType.
    wf_meta = frappe.get_meta("Workflow")
    for f in ["workflow_name","document_type","is_active","workflow_state_field","states","transitions"]:
        if not wf_meta.has_field(f):
            stop("Workflow schema tidak mendukung field wajib: " + f)

    transitions_field = wf_meta.get_field("transitions")
    if not transitions_field.options:
        stop("Workflow.transitions tidak memiliki child DocType.")
    transition_meta = frappe.get_meta(transitions_field.options)
    for f in ["state","action","next_state","allowed","allow_self_approval","condition"]:
        if not transition_meta.has_field(f):
            stop("Workflow Transition tidak mendukung field wajib: " + f)
    states_field = wf_meta.get_field("states")
    if not states_field.options:
        stop("Workflow.states tidak memiliki child DocType.")
    state_meta = frappe.get_meta(states_field.options)
    for f in ["state","doc_status","allow_edit"]:
        if not state_meta.has_field(f):
            stop("Workflow Document State tidak mendukung field wajib: " + f)

    # Validate custom DocType creation schema before APPLY.
    doctype_meta = frappe.get_meta("DocType")
    for f in ["module","custom","autoname","istable","issingle","is_submittable","fields","permissions"]:
        if not doctype_meta.has_field(f):
            stop("DocType schema tidak mendukung field wajib: " + f)
    docfield_meta = frappe.get_meta("DocField")
    for f in ["fieldname","label","fieldtype","options","reqd"]:
        if not docfield_meta.has_field(f):
            stop("DocField schema tidak mendukung field wajib: " + f)
    docperm_meta = frappe.get_meta("DocPerm")
    for f in ["role","read","write","create","delete"]:
        if not docperm_meta.has_field(f):
            stop("DocPerm schema tidak mendukung field wajib: " + f)
    if not frappe.db.exists("DocType", "Workflow Action Master"):
        stop("DocType Workflow Action Master tidak ditemukan.")
    wam_meta = frappe.get_meta("Workflow Action Master")
    if not (wam_meta.has_field("workflow_action_name") or wam_meta.has_field("action_name")):
        stop("Workflow Action Master tidak memiliki field nama action yang dikenal.")
    uat_module = "Manufacturing" if frappe.db.exists("Module Def", "Manufacturing") else ("Custom" if frappe.db.exists("Module Def", "Custom") else None)
    if not uat_module:
        stop("Module Def Manufacturing/Custom tidak ditemukan.")
    result["workflow_schema"] = {
        "parent_condition": False,
        "transition_condition": True,
        "maker_checker_scope": CHANGE_REQUEST_DOCTYPE,
        "uat_module": uat_module,
    }
    for f in ["custom_cmp_uat","custom_cmp_uat_state","custom_cmp_uat_key"]:
        cf_name = "BOM-" + f
        if frappe.db.exists("Custom Field", cf_name):
            continue
    # Never create or activate a Workflow on BOM in this site:
    # a DocType-level Workflow overrides normal Save/Submit for all BOM records.
    # If one is already active, stop so the UAT BOM test will not be mixed with it.
    active_wfs = frappe.get_all("Workflow", filters={"document_type":"BOM","is_active":1}, fields=["name"])
    if active_wfs:
        stop("Workflow BOM aktif ditemukan (%s). Perlu ditinjau manual; setup UAT tidak akan mengubah Workflow BOM." %
             ", ".join(x.name for x in active_wfs))
    if frappe.db.exists("DocType", CHANGE_REQUEST_DOCTYPE):
        existing_dt = frappe.get_doc("DocType", CHANGE_REQUEST_DOCTYPE)
        if int(existing_dt.custom or 0) != 1 or int(existing_dt.is_submittable or 0) != 0:
            stop("Custom DocType Change Request existing bukan custom non-submittable.")
    # Existing UAT warehouses must be structurally correct and empty or already seeded by this package.
    for key, name in WAREHOUSES.items():
        if frappe.db.exists("Warehouse", name):
            w = frappe.get_doc("Warehouse", name)
            if w.company != COMPANY:
                stop("Warehouse UAT existing beda Company: " + name)
            if key != "root" and int(w.is_group or 0) != 0:
                stop("Warehouse UAT child bukan leaf: " + name)
    return True

def create_role(name):
    if frappe.db.exists("Role", name):
        return
    d = frappe.new_doc("Role")
    d.role_name = name
    if hasfield("Role","desk_access"):
        d.desk_access = 1
    d.insert(ignore_permissions=True)
    result["created"]["roles"].append(name)

def create_user(email, first_name, extra_role):
    password = None
    if frappe.db.exists("User", email):
        u = frappe.get_doc("User", email)
        if int(u.enabled or 0) != 1:
            u.enabled = 1
        current = {r.role for r in u.roles}
        for role in ["Manufacturing Manager", extra_role]:
            if role not in current:
                u.append("roles", {"role": role})
        u.save(ignore_permissions=True)
        result["created"]["users"].append({"email": email, "created": False, "password": "EXISTING_PASSWORD_UNCHANGED"})
    else:
        password = secrets.token_urlsafe(18)
        u = frappe.new_doc("User")
        u.email = email
        u.first_name = first_name
        u.user_type = "System User"
        u.enabled = 1
        if hasfield("User","send_welcome_email"):
            u.send_welcome_email = 0
        if hasfield("User","new_password"):
            u.new_password = password
        u.append("roles", {"role": "Manufacturing Manager"})
        u.append("roles", {"role": extra_role})
        u.insert(ignore_permissions=True)
        result["created"]["users"].append({"email": email, "created": True})
    return password

def ensure_change_request_doctype():
    name = CHANGE_REQUEST_DOCTYPE
    module = "Manufacturing" if frappe.db.exists("Module Def", "Manufacturing") else "Custom"
    expected_fields = [
        ("request_title","Request Title","Data",None,1),
        ("target_bom","Target BOM","Link","BOM",1),
        ("item","Finished Good","Link","Item",0),
        ("change_reason","Reason for Change","Small Text",None,1),
        ("old_wire_qty_m","Current Wire Qty (m)","Float",None,0),
        ("new_wire_qty_m","Proposed Wire Qty (m)","Float",None,0),
        ("variance_per_unit","Cost Variance per Unit","Currency",None,0),
        ("maker_notes","Maker Notes","Small Text",None,0),
        ("checker_notes","Checker Notes","Small Text",None,0),
    ]
    if frappe.db.exists("DocType", name):
        dt = frappe.get_doc("DocType", name)
        if int(dt.custom or 0) != 1 or dt.module != module or int(dt.is_submittable or 0) != 0:
            stop("Custom DocType Change Request existing memiliki konfigurasi berbeda.")
        by_name = {f.fieldname:f for f in dt.fields}
        for fieldname, label, fieldtype, options, reqd in expected_fields:
            f = by_name.get(fieldname)
            if not f or f.fieldtype != fieldtype or (options and f.options != options):
                stop("Field Change Request existing tidak sesuai: " + fieldname)
        role_names = {p.role for p in dt.permissions}
        if not {"CMP UAT Maker","CMP UAT Checker"}.issubset(role_names):
            stop("Permission Maker/Checker pada Change Request tidak lengkap.")
        return name

    dt = frappe.new_doc("DocType")
    dt.name = name
    dt.module = module
    dt.custom = 1
    dt.autoname = "format:CMP-UAT-BCR-{#####}"
    dt.istable = 0
    dt.issingle = 0
    dt.is_submittable = 0
    if hasfield("DocType","track_changes"):
        dt.track_changes = 1
    if hasfield("DocType","title_field"):
        dt.title_field = "request_title"
    if hasfield("DocType","search_fields"):
        dt.search_fields = "request_title,target_bom,item"
    if hasfield("DocType","sort_field"):
        dt.sort_field = "modified"
    if hasfield("DocType","sort_order"):
        dt.sort_order = "DESC"
    for fieldname, label, fieldtype, options, reqd in expected_fields:
        row = {"fieldname":fieldname,"label":label,"fieldtype":fieldtype,"reqd":reqd}
        if options:
            row["options"] = options
        dt.append("fields", row)
    dt.append("permissions", {
        "role":"CMP UAT Maker","read":1,"write":1,"create":1,"delete":0
    })
    dt.append("permissions", {
        "role":"CMP UAT Checker","read":1,"write":1,"create":0,"delete":0
    })
    dt.insert(ignore_permissions=True)
    frappe.clear_cache(doctype=name)
    result["created"].setdefault("custom_doctypes", []).append(name)
    return name

def ensure_workflow_action(action_name):
    if frappe.db.exists("Workflow Action Master", action_name):
        return action_name
    meta = frappe.get_meta("Workflow Action Master")
    field = "workflow_action_name" if meta.has_field("workflow_action_name") else "action_name"
    d = frappe.new_doc("Workflow Action Master")
    d.set(field, action_name)
    d.insert(ignore_permissions=True)
    return d.name

def ensure_workflow():
    # Workflow applies only to the dedicated UAT Change Request DocType.
    # It must never be attached to BOM because the site's Workflow parent has
    # no conditions field and an active BOM workflow would affect every BOM.
    ensure_change_request_doctype()
    for state, style in [("CMP UAT Draft","Primary"),("CMP UAT Pending Approval","Warning"),("CMP UAT Approved","Success")]:
        if not frappe.db.exists("Workflow State", state):
            d = frappe.new_doc("Workflow State")
            d.workflow_state_name = state
            if hasfield("Workflow State","style"):
                d.style = style
            d.insert(ignore_permissions=True)
    ensure_workflow_action("Submit for Approval")
    ensure_workflow_action("Approve")

    if frappe.db.exists("Workflow", "CMP UAT BOM Change Request Approval"):
        wf = frappe.get_doc("Workflow", "CMP UAT BOM Change Request Approval")
        if wf.document_type != CHANGE_REQUEST_DOCTYPE or wf.workflow_state_field != "workflow_state" or not wf.is_active:
            stop("Workflow UAT Change Request existing memiliki konfigurasi berbeda.")
        expected_maker = any(
            row.state == "CMP UAT Draft" and row.action == "Submit for Approval"
            and row.next_state == "CMP UAT Pending Approval"
            and row.allowed == "CMP UAT Maker" and int(row.allow_self_approval or 0) == 1
            for row in wf.transitions
        )
        expected_checker = any(
            row.state == "CMP UAT Pending Approval" and row.action == "Approve"
            and row.next_state == "CMP UAT Approved"
            and row.allowed == "CMP UAT Checker" and int(row.allow_self_approval or 0) == 0
            for row in wf.transitions
        )
        if not (expected_maker and expected_checker):
            stop("Workflow UAT Change Request existing tidak sesuai Maker-Checker.")
        return

    other = frappe.get_all("Workflow", filters={"document_type":CHANGE_REQUEST_DOCTYPE,"is_active":1}, fields=["name"])
    if other:
        stop("Workflow aktif lain ditemukan pada Change Request: " + ", ".join(x.name for x in other))

    wf = frappe.new_doc("Workflow")
    wf.workflow_name = "CMP UAT BOM Change Request Approval"
    wf.document_type = CHANGE_REQUEST_DOCTYPE
    wf.is_active = 1
    wf.workflow_state_field = "workflow_state"
    wf.append("states", {"state":"CMP UAT Draft","doc_status":0,"allow_edit":"CMP UAT Maker"})
    wf.append("states", {"state":"CMP UAT Pending Approval","doc_status":0,"allow_edit":"CMP UAT Checker"})
    wf.append("states", {"state":"CMP UAT Approved","doc_status":0,"allow_edit":"CMP UAT Checker"})
    wf.append("transitions", {
        "state":"CMP UAT Draft", "action":"Submit for Approval",
        "next_state":"CMP UAT Pending Approval", "allowed":"CMP UAT Maker",
        "allow_self_approval":1
    })
    wf.append("transitions", {
        "state":"CMP UAT Pending Approval", "action":"Approve",
        "next_state":"CMP UAT Approved", "allowed":"CMP UAT Checker",
        "allow_self_approval":0
    })
    wf.insert(ignore_permissions=True)
    frappe.clear_cache(doctype=CHANGE_REQUEST_DOCTYPE)

def ensure_change_request_for_bom(bom):
    existing = frappe.get_all(
        CHANGE_REQUEST_DOCTYPE,
        filters={"target_bom":bom.name},
        fields=["name"],
        limit=1
    )
    if existing:
        d = frappe.get_doc(CHANGE_REQUEST_DOCTYPE, existing[0].name)
        if d.item != "FG-PLC-001" or abs(flt(d.old_wire_qty_m)-2.5) > 0.001 or abs(flt(d.new_wire_qty_m)-3.0) > 0.001:
            stop("Change Request M04 existing tidak cocok dengan revisi BOM.")
        return d.name

    d = frappe.new_doc(CHANGE_REQUEST_DOCTYPE)
    d.request_title = "Revisi BOM PLC: kebutuhan kabel 2,5 m menjadi 3,0 m"
    d.target_bom = bom.name
    d.item = "FG-PLC-001"
    d.change_reason = "Penyesuaian kebutuhan kabel berdasarkan hasil evaluasi proses perakitan."
    d.old_wire_qty_m = 2.5
    d.new_wire_qty_m = 3.0
    d.variance_per_unit = 4500
    d.maker_notes = "Mohon Checker meninjau perubahan kuantitas RM-WIRE sebelum revisi BOM disahkan."
    if hasfield(CHANGE_REQUEST_DOCTYPE, "workflow_state"):
        d.workflow_state = "CMP UAT Draft"
    d.insert(ignore_permissions=True)
    frappe.db.set_value(CHANGE_REQUEST_DOCTYPE, d.name, "owner", "cmp.uat.maker@example.com", update_modified=False)
    d.owner = "cmp.uat.maker@example.com"
    result["created"]["change_requests"].append(d.name)
    return d.name

def ensure_qi_template(name, parameter, minimum, maximum):
    if not frappe.db.exists("Quality Inspection Parameter", parameter):
        p = frappe.new_doc("Quality Inspection Parameter")
        p.parameter = parameter
        p.insert(ignore_permissions=True)
    if frappe.db.exists("Quality Inspection Template", name):
        d = frappe.get_doc("Quality Inspection Template", name)
        rows = [r for r in d.item_quality_inspection_parameter if r.specification == parameter]
        if not rows or abs(flt(rows[0].min_value)-minimum) > 0.001 or abs(flt(rows[0].max_value)-maximum) > 0.001:
            stop("Template QC existing berbeda: " + name)
        return name
    d = frappe.new_doc("Quality Inspection Template")
    d.quality_inspection_template_name = name
    d.append("item_quality_inspection_parameter", {
        "specification": parameter, "numeric": 1, "min_value": minimum, "max_value": maximum
    })
    d.insert(ignore_permissions=True)
    result["created"]["quality_templates"].append(name)
    return name

def ensure_item_clone(source_code, new_code, new_name, config):
    if frappe.db.exists("Item", new_code):
        d = frappe.get_doc("Item", new_code)
        for field, expected in config.items():
            if getattr(d, field, None) != expected:
                stop("Item UAT existing memiliki konfigurasi berbeda: %s (%s)" % (new_code, field))
        return d
    base = require_doc("Item", source_code)
    d = frappe.copy_doc(base)
    d.name = None
    d.item_code = new_code
    d.item_name = new_name
    d.disabled = 0
    for field, value in config.items():
        setattr(d, field, value)
    d.insert(ignore_permissions=True)
    result["created"]["items"].append(new_code)
    return d

def ensure_item_price(item, rate, uom="Nos"):
    rows = frappe.get_all("Item Price", filters={
        "item_code": item, "price_list": BUYING_PRICE_LIST, "buying": 1, "uom": uom
    }, fields=["name","price_list_rate"], order_by="valid_from desc", limit=1)
    if rows:
        if abs(flt(rows[0].price_list_rate)-rate) > 0.01:
            stop("Harga UAT item tidak cocok: " + item)
        return rows[0].name
    d = frappe.new_doc("Item Price")
    d.item_code = item
    d.price_list = BUYING_PRICE_LIST
    d.price_list_rate = rate
    d.currency = CURRENCY
    d.uom = uom
    d.buying = 1
    d.selling = 0
    d.valid_from = nowdate()
    d.insert(ignore_permissions=True)
    return d.name

def ensure_warehouse(name, parent, is_group):
    if frappe.db.exists("Warehouse", name):
        d = frappe.get_doc("Warehouse", name)
        if d.parent_warehouse != parent or int(d.is_group or 0) != int(is_group):
            stop("Struktur Warehouse UAT berbeda: " + name)
        if not is_group and d.account and d.account != STOCK_ACCOUNT:
            stop("Akun persediaan Warehouse UAT berbeda: " + name)
        if not is_group and not d.account:
            d.account = STOCK_ACCOUNT
            d.save(ignore_permissions=True)
        return name
    d = frappe.new_doc("Warehouse")
    d.warehouse_name = name.rsplit(" - ", 1)[0]
    d.company = COMPANY
    d.parent_warehouse = parent
    d.is_group = int(is_group)
    if not is_group:
        d.account = STOCK_ACCOUNT
    d.insert(ignore_permissions=True)
    if d.name != name:
        stop("Nama Warehouse hasil autoname tidak sesuai. Expected %s, got %s" % (name,d.name))
    result["created"]["warehouses"].append(name)
    return name

def set_bom_row_warehouse(row, warehouse):
    if hasfield(row.doctype, "source_warehouse"):
        row.source_warehouse = warehouse

def set_item_default_warehouse(item_code, warehouse):
    d = frappe.get_doc("Item", item_code)
    if not hasfield("Item", "item_defaults"):
        return
    rows = [r for r in d.item_defaults if r.company == COMPANY]
    if rows:
        rows[0].default_warehouse = warehouse
    else:
        d.append("item_defaults", {"company": COMPANY, "default_warehouse": warehouse})
    d.save(ignore_permissions=True)

def create_bom_copy(key, source_name, target_item, source_wh, target_wh, child_links=None,
                    item_replacements=None, wire_qty=None, is_default=0, submit=True,
                    uat_flag=0, workflow_state=None, owner=None):
    existing = frappe.get_all("BOM", filters={"custom_cmp_uat_key":key}, fields=["name","docstatus"], limit=1)
    if existing:
        d = frappe.get_doc("BOM", existing[0].name)
        if submit and int(d.docstatus or 0) != 1:
            stop("BOM key sudah ada tetapi belum submit: " + key)
        result["created"]["boms"].append({"key":key,"name":d.name,"reused":True,"docstatus":d.docstatus})
        return d
    source = require_doc("BOM", source_name)
    d = frappe.copy_doc(source)
    d.name = None
    d.docstatus = 0
    d.amended_from = None
    d.item = target_item
    d.is_active = 1
    d.is_default = int(is_default)
    d.default_source_warehouse = source_wh
    d.default_target_warehouse = target_wh
    if hasfield("BOM","rm_cost_as_per"):
        d.rm_cost_as_per = "Price List"
    if hasfield("BOM","buying_price_list"):
        d.buying_price_list = BUYING_PRICE_LIST
    if hasfield("BOM","set_rate_of_sub_assembly_item_based_on_bom"):
        d.set_rate_of_sub_assembly_item_based_on_bom = 1
    d.custom_cmp_uat_key = key
    d.custom_cmp_uat = int(uat_flag)
    if workflow_state:
        d.custom_cmp_uat_state = workflow_state
    for row in d.items:
        if item_replacements and row.item_code in item_replacements:
            new_code = item_replacements[row.item_code]
            row.item_code = new_code
            row.item_name = frappe.db.get_value("Item", new_code, "item_name")
        if child_links and row.item_code in child_links:
            row.bom_no = child_links[row.item_code]["bom"]
            set_bom_row_warehouse(row, child_links[row.item_code]["warehouse"])
        else:
            set_bom_row_warehouse(row, source_wh)
        if wire_qty is not None and row.item_code == "RM-WIRE":
            row.qty = wire_qty
    d.insert(ignore_permissions=True)
    if owner:
        # Set the draft owner to the Maker so the no-self-approval rule is demonstrable.
        frappe.db.set_value("BOM", d.name, "owner", owner, update_modified=False)
        d.owner = owner
    if submit:
        d.submit()
    result["created"]["boms"].append({"key":key,"name":d.name,"reused":False,"docstatus":d.docstatus})
    return d

def ensure_stock_reconciliation(label, warehouse, opening):
    marker = "CMP UAT V2.3 " + label
    existing = frappe.get_all("Stock Reconciliation", filters={"remarks":marker,"docstatus":1}, pluck="name", limit=1)
    if existing:
        result["created"]["stock_reconciliations"].append({"name":existing[0],"warehouse":warehouse,"reused":True})
        return existing[0]
    # Never overwrite or reconcile an already-populated UAT warehouse.
    bins = frappe.get_all("Bin", filters={"warehouse":warehouse}, fields=["item_code","actual_qty"])
    nonzero = [b for b in bins if abs(flt(b.actual_qty)) > 0.000001]
    if nonzero:
        stop("Warehouse UAT sudah berisi stok tanpa marker setup; tidak akan menimpa: " + warehouse)
    d = frappe.new_doc("Stock Reconciliation")
    d.company = COMPANY
    if hasfield("Stock Reconciliation","purpose"):
        d.purpose = "Opening Stock"
    d.posting_date = nowdate()
    d.posting_time = nowtime()
    if hasfield("Stock Reconciliation","expense_account"):
        d.expense_account = OPENING_ACCOUNT
    elif hasfield("Stock Reconciliation","difference_account"):
        d.difference_account = OPENING_ACCOUNT
    if hasfield("Stock Reconciliation","cost_center"):
        d.cost_center = COST_CENTER
    d.remarks = marker
    for item, qty in opening.items():
        if qty <= 0:
            continue
        rate = BUY_RATES.get(item)
        if rate is None and item == "RM-PCB-ECP-UAT":
            rate = 820000
        if rate is None:
            stop("Valuation rate belum ditetapkan untuk " + item)
        d.append("items", {
            "item_code": item, "warehouse": warehouse,
            "qty": qty, "valuation_rate": rate
        })
    d.insert(ignore_permissions=True)
    d.submit()
    result["created"]["stock_reconciliations"].append({"name":d.name,"warehouse":warehouse,"reused":False})
    return d.name

def create_setup():
    # Add only UAT marker fields to BOM. No Workflow is attached to BOM.
    ensure_custom_field("custom_cmp_uat", "CMP UAT Record", "Check", default=0)
    ensure_custom_field("custom_cmp_uat_key", "CMP UAT Setup Key", "Data", insert_after="custom_cmp_uat")
    create_role("CMP UAT Maker")
    create_role("CMP UAT Checker")
    maker_pw = create_user("cmp.uat.maker@example.com", "CMP UAT Maker", "CMP UAT Maker")
    checker_pw = create_user("cmp.uat.checker@example.com", "CMP UAT Checker", "CMP UAT Checker")
    ensure_workflow()

    # UAT-only QC templates. Original Item QC flags are never changed.
    ensure_qi_template("CMP UAT PCB Incoming 5V", "CMP UAT PCB Output Voltage", 4.8, 5.2)
    ensure_qi_template("CMP UAT ECP Output 24V", "CMP UAT ECP Output Voltage", 23.5, 24.5)
    ensure_qi_template("CMP UAT PLC Output 24V", "CMP UAT PLC Output Voltage", 23.5, 24.5)

    # UAT-specific PCB item: batch traceability and incoming inspection are isolated from the original item.
    ensure_item_clone("RM-PCB-ECP", "RM-PCB-ECP-UAT", "PCB Panel kontrol pompa - UAT",
        {"has_batch_no":1,"create_new_batch":1,"batch_number_series":"CMP-ECP-UAT-.#####",
         "inspection_required_before_purchase":1,"quality_inspection_template":"CMP UAT PCB Incoming 5V"})
    ensure_item_price("RM-PCB-ECP-UAT", 820000, "Nos")

    # UAT-specific ECP subassembly item prevents the UAT PCB clone from entering the production BOM history.
    ensure_item_clone("SA-ECP", "SA-ECP-UAT", "Rakitan PCB Panel kontrol pompa - UAT",
        {"is_stock_item":1,"include_item_in_manufacturing":1})

    # UAT-only serial-tracked PLC product for M06; original FG-PLC-001 is untouched.
    ensure_item_clone("FG-PLC-001", "FG-PLC-001-M06-UAT", "Kontrol logika 24 V DC / 2 terminal / kecil - UAT QC",
        {"has_serial_no":1,"serial_no_series":"CMP-M06-.#####",
         "inspection_required_before_delivery":1,"quality_inspection_template":"CMP UAT PLC Output 24V"})

    # UAT warehouse tree; all leaf warehouses use the existing inventory account.
    ensure_warehouse(WAREHOUSES["root"], "All Warehouses - PCMP", 1)
    for key, name in WAREHOUSES.items():
        if key == "root":
            continue
        ensure_warehouse(name, WAREHOUSES["root"], 0)

    # Set defaults only on UAT-only cloned items. Original Item defaults remain untouched.
    set_item_default_warehouse("RM-PCB-ECP-UAT", WAREHOUSES["ecp_rm"])
    set_item_default_warehouse("SA-ECP-UAT", WAREHOUSES["ecp_sa"])
    set_item_default_warehouse("FG-PLC-001-M06-UAT", WAREHOUSES["ops_fg"])

    # UAT BOM copies. Source BOMs are never edited or made non-default.
    ecp_sa = create_bom_copy("ECP_SA_UAT", "BOM-SA-ECP-001", "SA-ECP-UAT",
        WAREHOUSES["ecp_rm"], WAREHOUSES["ecp_sa"],
        item_replacements={"RM-PCB-ECP":"RM-PCB-ECP-UAT"}, is_default=1)
    ecp_fg = create_bom_copy("ECP_FG_UAT", "BOM-FG-ECP-004-001", "FG-ECP-004",
        WAREHOUSES["ecp_rm"], WAREHOUSES["ecp_fg"],
        child_links={"SA-ECP-UAT":{"bom":ecp_sa.name,"warehouse":WAREHOUSES["ecp_sa"]}},
        item_replacements={"SA-ECP":"SA-ECP-UAT"}, is_default=0)

    plc_sa = create_bom_copy("OPS_PLC_SA_UAT", "BOM-SA-PLC-001", "SA-PLC",
        WAREHOUSES["ops_rm"], WAREHOUSES["ops_sa"], is_default=0)
    hmi_sa = create_bom_copy("OPS_HMI_SA_UAT", "BOM-SA-HMI-001", "SA-HMI",
        WAREHOUSES["ops_rm"], WAREHOUSES["ops_sa"], is_default=0)
    plc_fg = create_bom_copy("OPS_PLC_V1", "BOM-FG-PLC-001-004", "FG-PLC-001",
        WAREHOUSES["ops_rm"], WAREHOUSES["ops_fg"],
        child_links={"SA-PLC":{"bom":plc_sa.name,"warehouse":WAREHOUSES["ops_sa"]}}, is_default=0)
    hmi_fg = create_bom_copy("OPS_HMI_V1", "BOM-FG-HMI-001-001", "FG-HMI-001",
        WAREHOUSES["ops_rm"], WAREHOUSES["ops_fg"],
        child_links={"SA-HMI":{"bom":hmi_sa.name,"warehouse":WAREHOUSES["ops_sa"]}}, is_default=0)

    # M04: current live PLC BOM uses 2.5 m. Controlled UAT revision raises it to 3.0 m.
    # V2 remains a draft under a UAT-only Maker/Checker workflow and does not become default.
    v2 = create_bom_copy("M04_PLC_V2_DRAFT", plc_fg.name, "FG-PLC-001",
        WAREHOUSES["ops_rm"], WAREHOUSES["ops_fg"],
        child_links={"SA-PLC":{"bom":plc_sa.name,"warehouse":WAREHOUSES["ops_sa"]}},
        wire_qty=3.0, is_default=0, submit=False, uat_flag=1,
        owner="cmp.uat.maker@example.com")

    m04_change_request = ensure_change_request_for_bom(v2)

    m06_bom = create_bom_copy("M06_PLC_SERIAL_UAT", plc_fg.name, "FG-PLC-001-M06-UAT",
        WAREHOUSES["ops_rm"], WAREHOUSES["ops_fg"],
        child_links={"SA-PLC":{"bom":plc_sa.name,"warehouse":WAREHOUSES["ops_sa"]}},
        is_default=1)

    # Opening balances: only RM warehouses are seeded. SA/WIP/FG/QA/Scrap remain empty.
    ecp_opening = dict(ECP_OPENING)
    ecp_opening["RM-PCB-ECP-UAT"] = 0
    ops_opening = dict(OPS_OPENING)
    ecp_sr = ensure_stock_reconciliation("ECP OPENING", WAREHOUSES["ecp_rm"], ecp_opening)
    ops_sr = ensure_stock_reconciliation("OPS OPENING", WAREHOUSES["ops_rm"], ops_opening)

    # Runtime verification of posted stock.
    stock_checks = []
    for wh, opening in [(WAREHOUSES["ecp_rm"], ecp_opening),(WAREHOUSES["ops_rm"],ops_opening)]:
        for item, expected in opening.items():
            actual = flt(frappe.db.get_value("Bin", {"warehouse":wh,"item_code":item}, "actual_qty") or 0)
            if abs(actual - expected) > 0.0001:
                stop("Verifikasi stok gagal %s @ %s: expected %s got %s" % (item,wh,expected,actual))
            stock_checks.append({"item":item,"warehouse":wh,"expected":expected,"actual":actual,"status":"PASS"})
    if abs(flt(frappe.db.get_value("Bin", {"warehouse":WAREHOUSES["ecp_rm"],"item_code":"RM-PCB-ECP-UAT"},"actual_qty") or 0)) > 0.0001:
        stop("Shortage M02 gagal: RM-PCB-ECP-UAT harus nol sebelum pembelian.")

    # Validate the two-level BOM links used by M01/M02/M08 and M03-M07.
    for bom in [ecp_fg, plc_fg, hmi_fg, m06_bom]:
        d = frappe.get_doc("BOM", bom.name)
        linked = [r for r in d.items if r.bom_no]
        if not linked:
            stop("BOM UAT tidak memiliki relasi sub-BOM: " + d.name)
    if not any(r.item_code == "RM-PCB-ECP-UAT" for r in frappe.get_doc("BOM", ecp_sa.name).items):
        stop("BOM SA-ECP UAT tidak memakai RM-PCB-ECP-UAT.")
    if not any(r.item_code == "RM-WIRE" and abs(flt(r.qty)-3.0) < 0.001 for r in v2.items):
        stop("Revisi M04 V2 tidak menunjukkan RM-WIRE 3.0 m.")

    result["status"] = "PASS"
    result["boms"] = {
        "ECP_SA": ecp_sa.name, "ECP_FG": ecp_fg.name,
        "OPS_PLC_SA": plc_sa.name, "OPS_HMI_SA": hmi_sa.name,
        "OPS_PLC_V1": plc_fg.name, "OPS_HMI_V1": hmi_fg.name,
        "M04_PLC_V2_DRAFT": v2.name, "M06_PLC_SERIAL": m06_bom.name,
    }
    result["stock_checks"] = stock_checks
    result["stock_reconciliations"] = {"ECP":ecp_sr,"OPS":ops_sr}
    result["workflow"] = "CMP UAT BOM Change Request Approval (isolated custom DocType)"
    result["M04_change_request"] = m04_change_request
    result["M04_process"] = "Maker submits Change Request; Checker approves; Checker then reviews/submits the linked BOM draft separately."
    result["supplier_M02"] = "PT Sirkuit Nusa Simulasi"
    result["customer_M01_M02_M08"] = "PT Tirta Investama"
    result["main_order"] = {"item":"FG-ECP-004","qty":2,"rate":5400000,"amount":10800000}
    result["M04_revision"] = {"wire_v1_m":2.5,"wire_v2_m":3.0,"variance_per_unit":4500}
    result["notes"].extend([
        "Tidak ada Sales Order, Purchase Order, Purchase Receipt, Work Order, Delivery Note, atau Invoice yang dibuat otomatis.",
        "Tidak ada transaksi historis, BOM default historis, Company default, Stock Settings global, atau Item master asli yang diubah.",
        "M01+M02+M08 memakai satu SO PT Tirta Investama untuk FG-ECP-004 qty 2 @ Rp5.400.000.",
        "M02 shortage sengaja hanya pada RM-PCB-ECP-UAT (saldo awal 0); pembelian 2 unit dilakukan manual saat demonstrasi.",
        "M03-M07 memakai stok buffer 3x agregat dan gudang UAT OPS terpisah dari gudang historis.",
        "M04 V2 adalah draft 3.0 m dan tidak menjadi default. Maker-Checker berjalan pada DocType CMP UAT BOM Change Request yang terpisah; tidak ada Workflow aktif yang dipasang pada BOM sehingga lifecycle BOM historis tetap normal.",
        "Setelah Change Request disetujui Checker, Checker meninjau dan melakukan submit BOM draft secara terpisah; persetujuan Change Request menjadi bukti approval, bukan pemicu otomatis perubahan BOM.",
        "M06 memakai item clone serial-tracked FG-PLC-001-M06-UAT agar serial/QC tidak mengubah Item FG-PLC-001 asli.",
        "Stok UAT tetap masuk ke persediaan dan GL Company PCMP melalui Stock Reconciliation opening stock, tetapi dipisahkan per gudang.",
    ])
    if maker_pw or checker_pw:
        lines = [
            "CMP UAT V2.3 — LOGIN UAT",
            "URL: gunakan URL ERPNext frontend yang biasa dipakai",
            "Maker: cmp.uat.maker@example.com",
            "Password Maker: " + (maker_pw or "AKUN SUDAH ADA — PASSWORD TIDAK DIUBAH"),
            "Checker: cmp.uat.checker@example.com",
            "Password Checker: " + (checker_pw or "AKUN SUDAH ADA — PASSWORD TIDAK DIUBAH"),
            "Ganti password setelah login pertama. Jangan bagikan file ini.",
        ]
        with open(USERS_FILE,"w") as f:
            f.write("\n".join(lines) + "\n")
    return result

def write_report(data):
    with open(REPORT, "w") as f:
        json.dump(data, f, indent=2, default=str)

try:
    if MODE == "PREFLIGHT":
        validate_preflight()
        result["status"] = "PREFLIGHT_PASS"
        result["preflight"] = {
            "company": COMPANY, "site": SITE,
            "customers": REQUIRED_CUSTOMERS, "suppliers": REQUIRED_SUPPLIERS,
            "source_boms": SOURCE_BOMS,
            "warehouse_count_to_create": len(WAREHOUSES),
            "opening_stock_policy": "3x buffer for normal test cases; M02 PCB UAT starts at zero",
            "global_settings_change": False,
        }
        write_report(result)
        with open(PREFLIGHT_MARKER,"w") as f: f.write("OK\n")
        print("CMP UAT V2.3 PREFLIGHT PASS")
        print(json.dumps(result["preflight"],indent=2,default=str))
    elif MODE == "APPLY":
        validate_preflight()
        frappe.db.savepoint("cmp_uat_v2")
        try:
            data = create_setup()
            frappe.db.commit()
            write_report(data)
            with open(APPLY_MARKER,"w") as f: f.write("OK\n")
            print("CMP UAT V2.3 APPLY PASS")
            print(json.dumps(data,indent=2,default=str))
        except Exception:
            frappe.db.rollback(save_point="cmp_uat_v2")
            raise
    else:
        stop("CMP_UAT_MODE harus PREFLIGHT atau APPLY.")
except Exception as e:
    frappe.db.rollback()
    result["status"] = "FAIL"
    result["error"] = str(e)
    result["traceback"] = traceback.format_exc()
    write_report(result)
    print("CMP UAT V2.3 FAIL: " + str(e))
    print(result["traceback"])
PYCODE

info "Salin script ke container ERPNext"
docker cp "${PY_HOST}" "${BACKEND}:/tmp/cmp_uat_setup_v2_3.py"

run_console(){
  local mode="$1"
  docker exec -i "${BACKEND}" bash -lc 'cd /home/frappe/frappe-bench && bench --site frontend console' <<PY
import os
os.environ["CMP_UAT_MODE"] = "${mode}"
# Bench Console may execute a cell with separate locals/globals.
# Use one explicit namespace so functions resolve SITE, REPORT, MODE, etc.
_ns = {"__name__": "__cmp_uat_setup_v2_3__"}
_src = open("/tmp/cmp_uat_setup_v2_3.py", "r", encoding="utf-8").read()
exec(compile(_src, "cmp_uat_setup_v2_3.py", "exec"), _ns, _ns)
exit()
PY
}

info "Tahap 1/3 — Read-only preflight"
docker exec "${BACKEND}" rm -f /tmp/CMP_UAT_SETUP_V2_3_PREFLIGHT_OK /tmp/CMP_UAT_SETUP_V2_3_APPLY_OK /tmp/CMP_UAT_SETUP_V2_3_RESULT.json /tmp/CMP_UAT_SETUP_V2_3_USERS.txt
run_console "PREFLIGHT" 2>&1 | tee -a "${LOG}"
docker cp "${BACKEND}:/tmp/CMP_UAT_SETUP_V2_3_RESULT.json" "${BACKUP_DIR}/reports/preflight.json" >/dev/null 2>&1 || true
docker exec "${BACKEND}" test -f /tmp/CMP_UAT_SETUP_V2_3_PREFLIGHT_OK || fail "Preflight gagal. Lihat ${BACKUP_DIR}/setup.log dan reports/preflight.json. Tidak ada perubahan bisnis dilakukan."

echo
echo "PREFLIGHT PASS. Ringkasan sumber:"
cat "${BACKUP_DIR}/reports/preflight.json" 2>/dev/null || true
echo
read -r -p "Lanjut backup dan APPLY UAT? Ketik APPLY: " CONFIRM
[[ "${CONFIRM}" == "APPLY" ]] || fail "Dibatalkan setelah preflight. Database belum diubah."

info "Tahap 2/3 — Backup site frontend"
docker exec "${BACKEND}" bash -lc "cd /home/frappe/frappe-bench && bench --site ${SITE} backup --with-files" 2>&1 | tee -a "${LOG}"
docker cp "${BACKEND}:/home/frappe/frappe-bench/sites/${SITE}/private/backups" "${BACKUP_DIR}/site-backup" >/dev/null 2>&1 || fail "Backup site tidak berhasil disalin ke host."
find "${BACKUP_DIR}/site-backup" -type f -maxdepth 3 -printf '%p %s bytes\n' | tee -a "${LOG}"
[[ -n "$(find "${BACKUP_DIR}/site-backup" -type f -name '*.sql.gz' -print -quit)" ]] || fail "File backup database SQL tidak ditemukan. Tidak lanjut APPLY."

info "Tahap 3/3 — APPLY UAT setup"
run_console "APPLY" 2>&1 | tee -a "${LOG}"
docker cp "${BACKEND}:/tmp/CMP_UAT_SETUP_V2_3_RESULT.json" "${BACKUP_DIR}/reports/result.json" >/dev/null 2>&1 || true
docker exec "${BACKEND}" test -f /tmp/CMP_UAT_SETUP_V2_3_APPLY_OK || fail "APPLY tidak PASS. Periksa ${BACKUP_DIR}/setup.log dan reports/result.json. Backup tersimpan di ${BACKUP_DIR}."
docker cp "${BACKEND}:/tmp/CMP_UAT_SETUP_V2_3_USERS.txt" "${BACKUP_DIR}/CMP_UAT_SETUP_V2_3_USERS.txt" >/dev/null 2>&1 || true
chmod 600 "${BACKUP_DIR}/CMP_UAT_SETUP_V2_3_USERS.txt" 2>/dev/null || true

echo
echo "============================================================"
echo " CMP UAT SETUP V2.3 — SUCCESS"
echo "============================================================"
echo "Site             : ${SITE}"
echo "Backup           : ${BACKUP_DIR}/site-backup"
echo "Result JSON      : ${BACKUP_DIR}/reports/result.json"
echo "Setup log        : ${LOG}"
echo "UAT users        : ${BACKUP_DIR}/CMP_UAT_SETUP_V2_3_USERS.txt (jika akun baru dibuat)"
echo
echo "Tidak ada SO/PO/PR/WO/DN/SI yang dibuat otomatis."
echo "Tidak ada transaksi historis atau default Company/Stock Settings yang diubah."
echo "Stok UAT akan terlihat pada laporan persediaan Company, tetapi berada di gudang CMP UAT."
echo "============================================================"
