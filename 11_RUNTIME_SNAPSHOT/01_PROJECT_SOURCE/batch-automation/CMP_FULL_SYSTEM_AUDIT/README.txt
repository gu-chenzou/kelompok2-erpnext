CMP FULL SYSTEM AUDIT — READ ONLY
PT Cakrawala Manufaktur Presisi | ERPNext site: frontend

TUJUAN
Paket ini menjalankan audit menyeluruh yang bersifat READ ONLY untuk memetakan:
- Site, aplikasi, DocType, field, dan schema yang benar-benar tersedia.
- Company, Account, Cost Center, Customer, Supplier, Item, UOM, Price List, Item Price.
- 13 UAT warehouses, 8 Workstations, 8 Operations, Workstation Type.
- Seluruh BOM aktif/default, komponen, sub-BOM, operasi, costing, missing link, dan siklus BOM.
- QC Parameters, Parameter Groups, Quality Inspection Templates, dan Quality Inspections.
- Bin, Stock Ledger Entry, rekonsiliasi saldo Bin vs Stock Ledger.
- Sales Order, Purchase Order, Purchase Receipt, Purchase Invoice, Work Order, Job Card,
  Stock Entry, Material Request, Production Plan, Delivery Note, Sales Invoice, GL Entry.
- Maker–Checker, Workflow transitions, role assignment, dan effective permissions.
- Prasyarat struktural M01–M08, tanpa mengklaim skenario sudah lulus.

PENTING
1. Script tidak melakukan INSERT, UPDATE, DELETE, SUBMIT, CANCEL, COMMIT, atau Stock Reconciliation.
2. Script tidak mengubah data historis.
3. Script memakai Frappe ORM melalui bench console; tidak menjalankan SQL modifikasi.
4. Script tidak menggunakan SSH.
5. Audit read-only tidak dapat membuktikan transaksi M01–M08 lulus. Status eksekusi selalu NOT_TESTED.
6. Jangan jalankan script setup V2.4 atau script APPLY lain bersamaan dengan audit ini.
7. Jangan menjalankan perbaikan sampai laporan JSON diperiksa.

UPLOAD KE VPS VIA CLOUDFLARE TRANSFER
Dari PowerShell Windows:
$URL = "https://erp-transfer.muzenstudio.biz.id"
$TOKEN = "<TOKEN YANG SUDAH ADA DI POWERSHELL>"
$FILE = "$env:USERPROFILE\Downloads\CMP_FULL_SYSTEM_AUDIT_READONLY.tar.gz"
$NAME = "CMP_FULL_SYSTEM_AUDIT_READONLY.tar.gz"

curl.exe -f -X PUT "$URL/upload/$NAME" `
  -H "X-Upload-Token: $TOKEN" `
  --data-binary "@$FILE"

EKSTRAK DI VPS
mkdir -p /kelompok/erpnext/batch-automation/CMP_FULL_SYSTEM_AUDIT
tar -xzf /root/backups/erpnext-transfers/CMP_FULL_SYSTEM_AUDIT_READONLY.tar.gz \
  -C /kelompok/erpnext/batch-automation/CMP_FULL_SYSTEM_AUDIT

JALANKAN DI VPS
cd /kelompok/erpnext/batch-automation/CMP_FULL_SYSTEM_AUDIT
sha256sum -c SHA256SUMS.txt
chmod +x run_full_system_audit.sh
bash run_full_system_audit.sh

CONTAINER
Script otomatis mencari container bernama erpnext-backend-1.
Jika nama container berbeda, tentukan setelah melihat `docker ps`:
ERP_CONTAINER=<CONTAINER_ID> bash run_full_system_audit.sh

HASIL
Folder laporan berada di:
  /root/backups/cmp-full-system-audit/<RUN_ID>/

File utama:
  CMP_FULL_SYSTEM_AUDIT.json
  CMP_FULL_SYSTEM_AUDIT.txt
  CMP_FULL_SYSTEM_AUDIT_RESULT_<RUN_ID>.tar.gz

Jika transfer service lokal aktif dan token tersedia, paket hasil audit otomatis diunggah
ke layanan transfer dan nama file ditampilkan di terminal.

KEPUTUSAN
- SETUP_BLOCKED: ada temuan yang harus diperbaiki.
- AUDIT_INCOMPLETE: ada query/runtime error; laporan tidak boleh dianggap lengkap.
- STRUCTURAL_PRECHECK_CLEAR: prasyarat struktural tidak menemukan blocker, tetapi belum final.
Final UAT sign-off hanya boleh diberikan setelah environment diperbaiki dan transaksi M01–M08
benar-benar diuji serta direkonsiliasi.
