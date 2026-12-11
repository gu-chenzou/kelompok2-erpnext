# CMP Stage 2 controlled repair - run only through installer.sh
import os, json, datetime, traceback
import frappe

TARGET_SITE = "frontend"
COMPANY = "PT Cakrawala Manufaktur Presisi"
TARGETS = [
    "CMP UAT ECP Karantina - PCMP",
    "CMP UAT HMI Karantina - PCMP",
    "CMP UAT PLC Karantina - PCMP",
]
BACKUP_DIR = os.path.join(frappe.get_site_path(), "private", "files", "cmp_stage2_backups")
STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
BACKUP = os.path.join(BACKUP_DIR, "warehouse_quarantine_before_" + STAMP + ".json")
AFTER = os.path.join(BACKUP_DIR, "warehouse_quarantine_after_" + STAMP + ".json")
APPLY = os.environ.get("CMP_APPLY", "0") == "1"

def stop(msg):
    raise RuntimeError("FAIL-CLOSED: " + msg)

def run():
    site = getattr(frappe.local, "site", None)
    if site != TARGET_SITE:
        stop("current site is %r, expected %r; no changes made" % (site, TARGET_SITE))
    if not frappe.db.exists("Company", COMPANY):
        stop("target Company not found")
    meta = frappe.get_meta("Warehouse")
    if not meta.has_field("is_rejected_warehouse") or not meta.has_field("company"):
        stop("Warehouse metadata does not expose required fields")
    rows = []
    for name in TARGETS:
        if not frappe.db.exists("Warehouse", name):
            stop("required quarantine Warehouse missing: " + name)
        doc = frappe.get_doc("Warehouse", name)
        if doc.company != COMPANY:
            stop("wrong company on " + name)
        if doc.is_group:
            stop("target is a group warehouse: " + name)
        # Fail closed if this warehouse has any historical stock ledger or Bin record.
        sle_count = frappe.db.count("Stock Ledger Entry", {"warehouse": name})
        bin_count = frappe.db.count("Bin", {"warehouse": name})
        if sle_count or bin_count:
            stop("%s has SLE=%s Bin=%s; refusing to modify" % (name, sle_count, bin_count))
        rows.append({
            "doctype": "Warehouse", "name": name, "company": doc.company,
            "is_rejected_warehouse": int(doc.is_rejected_warehouse or 0),
            "disabled": int(doc.disabled or 0), "parent_warehouse": doc.parent_warehouse
        })
    if len(set(x["name"] for x in rows)) != len(TARGETS):
        stop("duplicate target identity")
    print("PREFLIGHT PASS: site=%s company=%s; targets=%d; all targets empty in SLE/Bin" % (site, COMPANY, len(rows)))
    for r in rows:
        print("BEFORE", json.dumps(r, ensure_ascii=False))
    if not APPLY:
        print("DRY-RUN ONLY. No records modified. Re-run installer.sh --apply to apply.")
        return
    # Create backup storage only in APPLY mode; dry-run remains filesystem-read-only
    os.makedirs(BACKUP_DIR, exist_ok=True)
    backup_payload = {"site": site, "company": COMPANY, "created_at": STAMP, "records": rows}
    with open(BACKUP, "x", encoding="utf-8") as f:
        json.dump(backup_payload, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    # Verify backup can be read and exactly matches the captured before-state.
    with open(BACKUP, "r", encoding="utf-8") as f:
        if json.load(f) != backup_payload:
            stop("backup verification failed; no changes made")
    changed = []
    try:
        for r in rows:
            doc = frappe.get_doc("Warehouse", r["name"])
            if int(doc.is_rejected_warehouse or 0) != 1:
                doc.is_rejected_warehouse = 1
                doc.save()  # normal ORM validation retained
                changed.append(r["name"])
        # Verify all saved values inside the current transaction before committing.
        after_rows = []
        for name in TARGETS:
            d = frappe.get_doc("Warehouse", name)
            if d.company != COMPANY or int(d.is_rejected_warehouse or 0) != 1:
                stop("after-save verification failed: " + name)
            after_rows.append({"doctype":"Warehouse","name":name,"company":d.company,
                               "is_rejected_warehouse":int(d.is_rejected_warehouse or 0)})
        frappe.db.commit()
        with open(AFTER, "x", encoding="utf-8") as f:
            json.dump({"site":site,"company":COMPANY,"changed":changed,"records":after_rows},f,indent=2)
            f.flush()
            os.fsync(f.fileno())
        print("APPLY SUCCESS; changed=%s" % json.dumps(changed))
        print("BACKUP=" + BACKUP)
        print("AFTER=" + AFTER)
    except Exception:
        frappe.db.rollback()
        print("APPLY FAILED; transaction rolled back if commit had not completed.")
        traceback.print_exc()
        raise

run()
