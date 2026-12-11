PT CAKRAWALA MANUFAKTUR PRESISI — CMP UAT TRANSFER PACKAGE

CONTENTS
- cmp_uat_setup_final.sh : current candidate setup script
- ERPNext_Cakrawala_Revisi_80_Final.xlsx : workbook used as the intended source reference

IMPORTANT SAFETY STATUS
REVIEW / TRANSFER ONLY — DO NOT EXECUTE cmp_uat_setup_final.sh yet.
The script has known mismatches against the workbook and the latest agreed UAT design.
It must be corrected and revalidated before execution. Uploading/extracting this package
will not modify ERPNext. Do not run the script until a corrected package is provided.

TRANSFER TARGET (based on the previously configured ERPNext transfer service)
Expected upload directory on VPS: /root/backups/erpnext-transfers/
The transfer service endpoint is https://erp-transfer.muzenstudio.biz.id

After upload, on the VPS verify and extract with:
  ls -lh /root/backups/erpnext-transfers/CMP_UAT_Setup_Transfer_Package.tar.gz
  mkdir -p /kelompok/erpnext/batch-automation/CMP_UAT_SETUP
  tar -tzf /root/backups/erpnext-transfers/CMP_UAT_Setup_Transfer_Package.tar.gz
  tar -xzf /root/backups/erpnext-transfers/CMP_UAT_Setup_Transfer_Package.tar.gz \
    -C /kelompok/erpnext/batch-automation/CMP_UAT_SETUP

Again: do not execute the .sh file from this package. It is included for transfer/review only.
