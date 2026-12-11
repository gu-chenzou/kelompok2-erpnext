CMP UAT SETUP V2.2 — PT CAKRAWALA MANUFAKTUR PRESISI
ERPNext v16 | Site frontend

ISI PAKET
- cmp_uat_setup_v2_2.sh
- README.txt
- SHA256SUMS.txt

PENTING
1. Paket ini TIDAK menyertakan workbook Excel.
2. Paket ini menggunakan desain simulasi UAT yang ditetapkan berdasarkan kondisi ERPNext aktual dan keputusan terbaru, bukan mengimpor workbook.
3. Script tidak menghapus/mengubah Sales Order, Purchase Order, Work Order, Stock Entry, Delivery Note, Sales Invoice, atau BOM default historis.
4. Script tidak mengubah Company default account, default warehouse Company, maupun Stock Settings global.
5. Script membuat gudang UAT, BOM salinan UAT, item UAT khusus untuk incoming QC/serial QC, QC template, workflow BOM UAT M04, dua akun UAT, dan saldo pembukaan stok UAT.
6. Stok UAT tetap tercatat dalam Company PCMP dan GL melalui Stock Reconciliation opening stock, tetapi ditempatkan di gudang UAT terpisah.
7. M02 sengaja memulai RM-PCB-ECP-UAT dengan stok nol. Material ini dibeli manual saat simulasi dari PT Sirkuit Nusa Simulasi.
8. Stok normal M03-M07 disiapkan 3x kebutuhan agregat. M02 shortage tidak diberlakukan pada stok M03-M07.
9. Script tidak membuat dokumen transaksi demo (SO, MR, PO, PR, QI, WO, Job Card, Manufacture, DN, SI). Dokumen tersebut dibuat saat presentasi mengikuti panduan operasional.

DESAIN UJI YANG DISIAPKAN
- M01 + M02 + M08: satu SO PT Tirta Investama untuk FG-ECP-004, 2 unit x Rp5.400.000 = Rp10.800.000.
- M01: BOM UAT FG-ECP-004 terhubung ke sub-BOM SA-ECP-UAT sehingga Production Plan dapat menghasilkan WO sub-rakitan dan WO produk jadi.
- M02: RM-PCB-ECP-UAT mulai nol, batch-tracked, incoming inspection required, QI template 5.00 V, supplier PT Sirkuit Nusa Simulasi.
- M08: QI output 24 V dilakukan terhadap Stock Entry Manufacture; pengiriman dan invoice dibuat dari dokumen sumber.
- M03: FG-PLC-001 dan FG-HMI-001 menggunakan WS03 (18 menit); jadwal yang overlap diperbaiki manual.
- M04: V1 memakai BOM PLC aktif saat ini (RM-WIRE 2,5 m); V2 UAT draft menaikkan RM-WIRE menjadi 3,0 m. Workflow Maker -> Checker hanya berlaku pada BOM dengan custom_cmp_uat=1. V2 tidak menjadi default.
- M05: dua PLC, standar kabel 5 m (2,5 m/unit), aktual 6 m, selisih 1 m x Rp9.000 = Rp9.000.
- M06: item clone FG-PLC-001-M06-UAT memakai serial number dan outgoing QC 24 V; satu unit dapat diuji gagal 22 V dan satu lulus 24 V tanpa mengubah item asli.
- M07: Work Order 6 unit, Manufacture parsial 2 unit, sisa 4.

CARA TRANSFER
Upload file cmp_uat_setup_v2_2.tar.gz ke server transfer Cloudflare yang sudah digunakan:
https://erp-transfer.muzenstudio.biz.id
Gunakan header X-Upload-Token dan endpoint /upload/<filename> seperti prosedur transfer sebelumnya.

CARA EKSTRAK DI VPS
mkdir -p /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_2
tar -xzf /root/backups/erpnext-transfers/cmp_uat_setup_v2_2.tar.gz -C /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_2
cd /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_2
sha256sum -c SHA256SUMS.txt

CARA MENJALANKAN
chmod +x cmp_uat_setup_v2_2.sh
bash cmp_uat_setup_v2_2.sh

V2.2 memperbaiki eksekusi Bench Console dengan namespace eksplisit (mengatasi NameError SITE/REPORT) dan menggunakan akun Stock Adjustment yang memang terkonfirmasi ada di site: 5110.020 - Penyesuaian Stock - PCMP. Akun 1171.000 dan 5110.007 yang tidak terkonfirmasi tidak digunakan.

Script melakukan read-only preflight terlebih dahulu. Jika PASS, script meminta konfirmasi APPLY. Backup database dan files dibuat sebelum perubahan UAT.

OUTPUT
- /root/backups/cmp-uat-v2/<timestamp>/setup.log
- /root/backups/cmp-uat-v2/<timestamp>/reports/preflight.json
- /root/backups/cmp-uat-v2/<timestamp>/reports/result.json
- /root/backups/cmp-uat-v2/<timestamp>/CMP_UAT_SETUP_V2_USERS.txt (jika akun baru dibuat)

BATASAN
Script belum membuat SO/PO/PR/WO/DN/SI demo. Script menyiapkan environment UAT agar transaksi tersebut dapat dibuat manual. Keberhasilan akhir baru dinyatakan setelah script dijalankan dan laporan runtime menunjukkan PASS.


V2.2 WORKFLOW SCHEMA FIX
- Workflow.condition and Workflow.allow_self_approval are no longer assumed to be parent fields.
- Preflight detects the site's Workflow schema and validates Workflow Condition, Workflow Transition,
  and Workflow Document State child fields before proceeding.
- Modern schema: Workflow.conditions child table filters custom_cmp_uat = 1.
- Legacy schema: uses Workflow.condition expression only if the field exists.
- allow_self_approval is assigned on each Workflow Transition:
  Maker Submit for Approval = 1; Checker Approve = 0.
- No business data is changed by the patch itself. Preflight remains read-only.
