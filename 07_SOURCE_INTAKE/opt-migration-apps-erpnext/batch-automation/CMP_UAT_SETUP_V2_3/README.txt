CMP UAT SETUP V2.3 — PT CAKRAWALA MANUFAKTUR PRESISI
ERPNext V16 | Site: frontend

TUJUAN
Menyiapkan environment UAT pada gudang khusus CMP UAT tanpa mengubah transaksi historis,
BOM sumber, default Company, atau Stock Settings global.

PERBAIKAN PENTING V2.3
Audit metadata aktual pada site frontend menunjukkan:
- Workflow parent tidak memiliki field condition atau conditions.
- Workflow Transition memiliki field condition dan allow_self_approval.
Karena Workflow pada DocType BOM akan mengganti alur Save/Submit untuk seluruh BOM,
V2.3 TIDAK membuat Workflow pada BOM.
M04 Maker-Checker menggunakan custom DocType terpisah:
CMP UAT BOM Change Request.
Workflow hanya berlaku pada dokumen Change Request tersebut.
Setelah Checker menyetujui Change Request, Checker meninjau dan submit BOM draft secara terpisah.
Approval request adalah bukti persetujuan, bukan auto-submit BOM.

ISI PAKET
- cmp_uat_setup_v2_3.sh
- README.txt
- CHANGELOG.txt
- SHA256SUMS.txt
Tidak ada workbook Excel.

UPLOAD DARI WINDOWS POWERSHELL
$URL = "https://erp-transfer.muzenstudio.biz.id"
$TOKEN = Read-Host "Token transfer"
$FILE = "$env:USERPROFILE\Downloads\cmp_uat_setup_v2_3.tar.gz"
curl.exe -f -X PUT "$URL/upload/cmp_uat_setup_v2_3.tar.gz" `
  -H "X-Upload-Token: $TOKEN" `
  --data-binary "@$FILE"

EKSTRAK DAN JALANKAN DI VPS
mkdir -p /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_3
tar -xzf /root/backups/erpnext-transfers/cmp_uat_setup_v2_3.tar.gz -C /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_3
cd /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_3
sha256sum -c SHA256SUMS.txt
chmod +x cmp_uat_setup_v2_3.sh
bash cmp_uat_setup_v2_3.sh

KEAMANAN
- Script melakukan read-only preflight terlebih dahulu.
- Jika preflight gagal, tidak ada backup atau perubahan bisnis.
- Jika preflight PASS, script meminta konfirmasi APPLY.
- Jangan ketik APPLY sebelum memeriksa ringkasan preflight.
- Backup database dan files dibuat sebelum APPLY.
- Script tidak membuat Sales Order, Purchase Order, Purchase Receipt, Work Order,
  Delivery Note, atau Sales Invoice otomatis.
- Workflow BOM yang sudah ada akan menyebabkan preflight berhenti agar tidak tertimpa.
