# CMP Stage 2 rollback - run through rollback.sh <backup-json-path>
import os, json, sys, traceback
import frappe

TARGET_SITE = "frontend"
COMPANY = "PT Cakrawala Manufaktur Presisi"
backup_path = os.environ.get("CMP_BACKUP_FILE")
if getattr(frappe.local, "site", None) != TARGET_SITE:
    raise RuntimeError("FAIL-CLOSED: rollback target site is not frontend")
if not backup_path or not os.path.isfile(backup_path):
    raise RuntimeError("FAIL-CLOSED: provide valid CMP_BACKUP_FILE path inside container")
data = json.load(open(backup_path, encoding="utf-8"))
if data.get("site") != TARGET_SITE or data.get("company") != COMPANY:
    raise RuntimeError("FAIL-CLOSED: backup identity mismatch")
for row in data.get("records", []):
    if row.get("doctype") != "Warehouse" or row.get("company") != COMPANY:
        raise RuntimeError("FAIL-CLOSED: unexpected record in backup")
    doc = frappe.get_doc("Warehouse", row["name"])
    if doc.company != COMPANY:
        raise RuntimeError("FAIL-CLOSED: current company mismatch on " + row["name"])
    # Only restore the one field this package owns.
    if int(doc.is_rejected_warehouse or 0) != 1:
        raise RuntimeError("FAIL-CLOSED: current field drift; refusing rollback on " + row["name"])
try:
    for row in data["records"]:
        doc = frappe.get_doc("Warehouse", row["name"])
        doc.is_rejected_warehouse = int(row["is_rejected_warehouse"])
        doc.save()
    frappe.db.commit()
    for row in data["records"]:
        doc = frappe.get_doc("Warehouse", row["name"])
        if int(doc.is_rejected_warehouse or 0) != int(row["is_rejected_warehouse"]):
            raise RuntimeError("rollback verification failed: " + row["name"])
    print("ROLLBACK SUCCESS; restored original is_rejected_warehouse values.")
except Exception:
    frappe.db.rollback()
    traceback.print_exc()
    raise
