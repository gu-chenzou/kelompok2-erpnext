CMP UAT ENVIRONMENT BUILD PACKAGE
PT CAKRAWALA MANUFAKTUR PRESISI
Versi paket: 1.0
Target site: frontend
Target tanggal baseline audit: 9 Desember 2026, sekitar 05:38 WIB

TUJUAN
Paket ini menyiapkan environment simulasi M01-M08 berdasarkan kondisi ERPNext live saat ini.
Sheet BOM/Sub-BOM/Komponen/Operasi pada workbook menjadi acuan definisi komponen, qty, UOM,
dan operasi. Namun, BOM sudah ada di ERPNext; karena itu tidak diimpor ulang. Data BOM workbook
direkonsiliasi dengan BOM live, lalu salinan UAT dibuat memakai ID, field, warehouse, price list,
dan relasi yang benar-benar tersedia di site frontend. Kondisi live menjadi acuan untuk master,
harga, schema, permission, dan versi BOM aktif/default. Sheet non-BOM, transaksi, dashboard,
saldo, dan test register workbook tidak menjadi sumber kebenaran. M01-M08 mengikuti skenario
yang telah ditetapkan sebelumnya, bukan test register Excel. Script memeriksa ulang kondisi
live sebelum menulis data; jika site berubah dari baseline audit, script berhenti dengan aman.

KEPUTUSAN DATA
1. Site target tetap `frontend`; tidak membuat site ERPNext baru.
2. Tidak mengimpor ulang 80 BOM FG atau 8 BOM SA yang sudah ada.
3. Membuat 10 salinan BOM khusus UAT: 3 subassembly dan 7 finished goods yang diperlukan
   untuk skenario M01-M07. Semua salinan UAT aktif tetapi BUKAN default. Salinan SA-ECP
   menggunakan substitusi `RM-PCB-ECP-UAT` khusus untuk shortage M02.
4. Header UAT BOM memakai CMP Buying. Harga raw material mengikuti Item Price live;
   pengecualian hanya `RM-PCB-ECP-UAT`, yang rate-nya diverifikasi dari `CMP UAT Buying`
   dan diterapkan khusus pada baris UAT SA-ECP. Costing dihitung oleh ERPNext.
5. Komponen dan operasi dari BOM workbook dicocokkan dengan BOM live untuk 10 produk uji.
   Setelah memilih versi `FG-PLC-001-V2`, jumlah komponen dan spesifikasi operasi terpilih
   cocok dengan live site. Komponen subassembly pada UAT BOM memakai `bom_no` yang menunjuk
   ke UAT SA BOM dan `do_not_explode=0`. Pada ERPNext v16, `do_not_explode=1` mengosongkan
   `bom_no` saat validasi BOM; karena itu nilai 1 tidak dipakai untuk relasi multi-level UAT.
6. M02 memakai item khusus UAT `RM-PCB-ECP-UAT`, sesuai skenario yang telah ditetapkan.
   Pada salinan UAT BOM SA-ECP saja, komponen `RM-PCB-ECP` diganti dengan `RM-PCB-ECP-UAT`;
   BOM produksi tidak diubah. Item UAT tersebut sudah ada di site, memiliki supplier
   `PT Sirkuit Nusa Simulasi`, dan harga Rp820.000 di `CMP UAT Buying`. Opening stock UAT
   wajib 0; untuk SO qty 2 kebutuhan menjadi 2 unit sehingga shortage 2 unit.
7. `FG-001` yang belum memiliki default BOM tidak termasuk produk uji M01-M08 dan tidak
   akan diubah.
8. M05 memakai 2,5 meter RM-WIRE. Workbook memiliki `FG-PLC-001-V1` (2,0 m) dan
   `FG-PLC-001-V2` (2,5 m); BOM aktif/default live `BOM-FG-PLC-001-004` cocok dengan isi
   komponen V2. Karena itu V2/live dipakai, bukan V1. UAT copy tetap non-default.
9. Opening stock UAT memakai buffer 3x kebutuhan skenario, dengan satu pengecualian:
   `RM-PCB-ECP-UAT` sengaja dimulai dari 0 untuk M02. Nilai opening stock yang direncanakan
   Rp22.482.000.

YANG DIBANGUN
- 10 UAT BOM copies dengan `custom_cmp_uat=1` dan `custom_cmp_uat_key` unik.
- UAT SA-ECP mengganti `RM-PCB-ECP` menjadi `RM-PCB-ECP-UAT` hanya pada salinan UAT untuk
  menguji shortage M02; BOM produksi dan item produksi tetap tidak berubah.
- 3 Stock Entry Material Receipt sebagai opening stock pada UAT ECP, PLC, dan HMI RM warehouses.
- Tiga UAT quarantine warehouses ditandai sebagai rejected warehouses.
- Tiga Company defaults untuk transaksi dan costing diarahkan ke Account live yang sudah
  diverifikasi (tanpa membuat Account baru): `default_receivable_account` ke
  `1131.0010 - Piutang Dagang - PCMP`, `default_payable_account` ke
  `2111.001 - Hutang Dagang Dalam Negeri - PCMP`, dan `default_operating_cost_account` ke
  `Beban Operasi Terkapitalisasi Simulasi - PCMP`. Default Company lainnya tidak diubah.
- Hak akses Maker/Checker dibatasi ulang:
  * Maker: read-only BOM; dapat membuat/mengubah BOM Change Request.
  * Checker: dapat membuat BOM baru; write/submit hanya untuk BOM yang dibuat/menjadi miliknya.
    Checker tidak dapat mengubah atau submit BOM produksi milik pihak lain, dan tidak dapat
    cancel/delete/amend BOM.
  * Role `Manufacturing Manager` dilepas dari dua akun UAT agar tidak melewati batas role.
- Workflow state edit-role disetel ke Maker/Checker dan self-approval dinonaktifkan.

YANG TIDAK DILAKUKAN
- Tidak mengubah BOM produksi sumber.
- Tidak mengubah `Item.default_bom`.
- Hanya tiga default Company yang boleh diselaraskan ke Account live yang telah diverifikasi:
  Receivable `1131.0010 - Piutang Dagang - PCMP`, Payable `2111.001 - Hutang Dagang Dalam Negeri - PCMP`,
  dan Operating Cost `Beban Operasi Terkapitalisasi Simulasi - PCMP`. Account harus aktif, leaf,
  milik PCMP, IDR, dan memiliki root/account type yang tepat. Tidak membuat Account baru.
- Default Company lainnya tidak diubah.
- Tidak mengubah Company warehouse, Price List, Item, Customer, Supplier, Workstation, Operation,
  atau master lain yang sudah ada.
- Tidak mengubah transaksi historis.
- Tidak membuat Sales Order, Material Request, Purchase Order, Purchase Receipt, Purchase Invoice,
  Work Order, Job Card, Delivery Note, atau Sales Invoice untuk pengujian.
- Tidak menjalankan M01-M08. Paket hanya menyiapkan environment dan data awal UAT.
- Tidak menjalankan `bench migrate`, tidak restart container, tidak mengubah source code ERPNext.

PERLINDUNGAN
`install_cmp_uat.sh`:
1. Memverifikasi checksum paket.
2. Menemukan container backend ERPNext yang tepat.
3. Memastikan Frappe 16 dan ERPNext 16 pada site frontend.
4. Membuat backup database DAN files sebelum perubahan.
5. Menjalankan preflight live: schema, Company, accounts, price lists, Item Price, BOM source,
   operations, workstation, UAT warehouses, QC templates, Maker/Checker, workflow, dan kondisi stok.
6. Berhenti jika menemukan state parsial, data berubah, field hilang, harga/UOM tidak cocok,
   biaya BOM tidak sesuai, atau permission API tidak cocok.
7. Menjalankan build dalam satu transaksi database. Jika terjadi exception sebelum commit,
   transaksi di-rollback.
8. Memvalidasi BOM Explosion Item, biaya, Bin, Stock Ledger, GL balance, dan pelestarian
   transaksi historis sebelum menyatakan setup siap.

CARA MENJALANKAN DI VPS
Upload arsip ini ke VPS melalui transfer channel yang sudah digunakan pada proyek, lalu:

    tar -xzf CMP_UAT_ENV_BUILD_PACKAGE.tar.gz
    cd CMP_UAT_ENV_BUILD_PACKAGE
    bash install_cmp_uat.sh

Script akan otomatis mencari satu container backend yang sesuai. Jika ada lebih dari satu
kandidat, script berhenti dan tidak menebak container. Dalam kondisi tersebut, set
`ERP_CONTAINER=<container_id>` hanya setelah memastikan ID tersebut adalah backend site frontend.

OUTPUT
Folder `CMP_UAT_ENV_BUILD_OUTPUT_<timestamp>` berisi:
- `CMP_UAT_ENV_BUILD_REPORT.json`
- `CMP_UAT_ENV_BUILD_REPORT.txt`
- `bench-console.log`
- `backup.log`
- `backup-files.txt`
- `container-id.txt`
- `site-apps.txt`

Upload kembali JSON, TXT, dan `bench-console.log` ke chat untuk verifikasi akhir.

STATUS YANG DIHARAPKAN
`SETUP_READY_FOR_UAT_EXECUTION`
Artinya environment dan data awal sudah disiapkan. Ini BUKAN berarti M01-M08 sudah PASS.
Setiap skenario harus dijalankan dan dibuktikan terpisah memakai UAT_RUNBOOK.md.

IDEMPOTENSI
Jika seluruh 10 UAT BOM dan 3 opening stock entries sudah ada serta lolos validasi, script
menghasilkan `ALREADY_BUILT_VERIFIED` tanpa membuat duplikat.
Jika hanya sebagian data UAT ditemukan, script berhenti dan meminta audit kondisi parsial;
script tidak mencoba menghapus atau memperbaiki data secara otomatis.

CATATAN KEAMANAN
Jangan menjalankan import BOM atau opening stock manual setelah script sukses. Jangan menghapus
BOM UAT, Stock Entry UAT, atau custom key sebelum laporan diverifikasi. Jangan menganggap
audit lama yang memiliki temuan di luar scope sebagai bukti bahwa skenario M01-M08 sudah lulus.
