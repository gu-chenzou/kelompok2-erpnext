ERPNext PT CAKRAWALA MANUFAKTUR PRESISI - HISTORICAL BATCH PACKAGE

Contents:
1) 01_ERPNext_Historical_Batch_Preflight.sh
   - Creates a site backup for site `frontend` in container `erpnext-backend-1`.
   - Runs a read-only Frappe reconciliation of Sales Orders, Purchase Orders,
     downstream documents, BOMs, warehouses, stock bins, Stock Ledger and GL.
   - Writes a JSON report to /kelompok/erpnext on the VPS host.
   - Does NOT create, submit, cancel, amend, or modify business documents.

2) ERPNext_Historical_Batch_Manifest.json
   - Extracted from workbook ERPNext_Cakrawala_Revisi_80_Final(1).xlsx.
   - Contains 33 historical Sales Order rows, 132 Purchase Order groups
     (264 PO item rows), 33 historical chain definitions, 132 operation rows,
     and 89 BOM definitions.
   - It is a source manifest, NOT proof that documents are posted in ERPNext.

IMPORTANT EXECUTION RULE:
- The workbook's Panduan Historis says to pilot H26-01-01 first, validate it,
  then continue. Follow that rule. Do not mass-submit all 33 chains at once.
- Do not execute M01-M08 as part of this historical batch.
- Do not create duplicate SO/PO/PR/PI/WO/Stock Entry/DN/SI documents.
- Do not add opening stock for quantities already received through Purchase Receipt.
- Historical posting dates are backdated in 2026. Check fiscal periods and
  stock reposting/GL implications before submitting any transaction.
- All data are simulated for the academic case; do not describe them as actual
  real-world company transactions.

Next step:
Run the preflight shell script on the VPS. Retrieve the generated JSON report
and provide it for reconciliation. Only then prepare the idempotent pilot
executor for H26-01-01. The pilot must be validated before any wider batch.
