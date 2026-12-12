# RUNBOOK PENGUJIAN UAT ERPNext — PT CMP

## Prinsip pengujian

Pengujian mengikuti skenario M01-M08 yang telah ditetapkan sebelumnya, bukan sheet test/register
dari workbook. M01, M02, dan M08 adalah **satu rangkaian transaksi yang sama**. M03-M07 diuji
sebagai skenario tersendiri.

Gunakan UAT BOM berdasarkan `custom_cmp_uat_key` yang dihasilkan build report. Jangan memakai
BOM produksi default. Semua transaksi uji harus menggunakan warehouse UAT pada lane yang sesuai.

### UAT BOM yang disiapkan

| Produk | `custom_cmp_uat_key` | Biaya BOM baseline |
|---|---|---:|
| SA-ECP | `UAT:SEED:SA-ECP:V1` | Rp852.000 |
| SA-PLC | `UAT:SEED:SA-PLC:V1` | Rp152.000 |
| SA-HMI | `UAT:SEED:SA-HMI:V1` | Rp212.000 |
| FG-ECP-004 | `UAT:M01-M02-M08:FG-ECP-004:V1` | Rp2.770.500 |
| FG-PLC-003 | `UAT:M03:FG-PLC-003:V1` | Rp403.000 |
| FG-HMI-001 | `UAT:M03:FG-HMI-001:V1` | Rp420.000 |
| FG-PLC-005 | `UAT:M04:FG-PLC-005:V1` | Rp446.000 |
| FG-PLC-001 | `UAT:M05:FG-PLC-001:V2` | Rp364.500 |
| FG-PLC-002 | `UAT:M06:FG-PLC-002:V1` | Rp381.500 |
| FG-HMI-002 | `UAT:M07:FG-HMI-002:V1` | Rp441.500 |

Biaya tersebut adalah baseline dari komponen, Item Price CMP Buying, dan operasi live ERPNext.
Biaya aktual pada Work Order/Stock Ledger tetap menjadi bukti akhir, bukan angka baseline semata.

## M01 + M02 + M08 — satu transaksi end-to-end

**Satu Sales Order**
- Customer: `PT Tirta Investama`
- Company: `PT Cakrawala Manufaktur Presisi`
- Item: `FG-ECP-004`
- Qty: 2
- Rate: Rp5.400.000
- Total: Rp10.800.000
- Warehouse FG: `CMP UAT ECP FG - PCMP`

**Urutan uji**

1. Buat satu Sales Order dengan data di atas.
2. Buat Production Plan dari Sales Order.
3. Pilih UAT BOM `UAT:M01-M02-M08:FG-ECP-004:V1` secara eksplisit pada baris FG.
4. Gunakan `CMP UAT ECP WIP - PCMP` untuk subassembly dan `CMP UAT ECP FG - PCMP` untuk finished goods.
5. Jalankan perhitungan kebutuhan material/subassembly sebelum membuat Work Order.
6. Verifikasi M02: UAT BOM SA-ECP menggunakan komponen khusus `RM-PCB-ECP-UAT`.
   Kebutuhan untuk SO qty 2 adalah 2 unit; opening stock pada `CMP UAT ECP RM - PCMP`
   wajib 0. Hasil yang diharapkan adalah shortage 2 unit.
7. Buat Material Request untuk pembelian 2 unit `RM-PCB-ECP-UAT`.
8. Buat Purchase Order kepada `PT Sirkuit Nusa Simulasi`, qty 2, gunakan Price List
   `CMP UAT Buying` (Rp820.000/unit), dengan warehouse tujuan `CMP UAT ECP RM - PCMP`.
9. Buat dan submit Purchase Receipt qty 2 ke warehouse UAT ECP RM. Setelah receipt, stok
   `RM-PCB-ECP-UAT` seharusnya menjadi 2 unit.
10. Jika pengujian incoming QC diperlukan, gunakan template `CMP PCB Incoming` dengan batas
    4,75–5,25 V dan hasil contoh 5,0 V. Buat Quality Inspection manual yang direferensikan
    ke Purchase Receipt; jangan mengubah master Item untuk memaksa QC.
11. Kembali ke Production Plan dan verifikasi shortage sudah terselesaikan.
12. Buat Work Order subassembly `SA-ECP` qty 2 dengan UAT SA BOM, lalu Work Order
    `FG-ECP-004` qty 2 dengan UAT FG BOM. Pastikan seluruh source/WIP/FG warehouse memakai
    lane UAT ECP.
13. Jalankan material transfer/consumption, Job Card/operasi, dan Manufacture Stock Entry
    sesuai proses ERPNext. Pastikan dua FG masuk ke `CMP UAT ECP FG - PCMP`.
14. Buat Delivery Note qty 2 dari Sales Order ke customer yang sama.
15. Buat Sales Invoice dari Delivery Note.

**Hasil yang diharapkan**
- M01: Sales Order menghasilkan proses Production Plan/Work Order dengan UAT BOM.
- M02: shortage 2 unit `RM-PCB-ECP-UAT` terdeteksi sebelum produksi dan hilang setelah receipt.
- M08: dua FG dapat diproduksi, dikirim, dan ditagihkan; biaya dapat ditelusuri dari BOM,
  Work Order, Stock Entry, Stock Ledger, COGS, Sales Invoice, dan GL.
- Nilai penjualan: Rp10.800.000. Baseline biaya BOM: Rp2.770.500/unit; gunakan nilai aktual
  stock valuation untuk menghitung COGS dan margin final.

**Bukti wajib**
Sales Order, Production Plan, material shortage, Material Request, Purchase Order,
Purchase Receipt, Work Order SA/FG, Job Card, Manufacture Stock Entry, Delivery Note,
Sales Invoice, Stock Ledger Entry, dan GL Entry.

## M03 — dua pesanan berbagi workstation

**Dua Sales Order terpisah**
- SO-1: Customer `PT Tirta Investama`, item `FG-PLC-003`, qty 1, rate CMP Selling Rp510.000.
- SO-2: Customer `PT Tirta Investama`, item `FG-HMI-001`, qty 1, rate CMP Selling Rp600.000.
- UAT BOM PLC: `UAT:M03:FG-PLC-003:V1`
- UAT BOM HMI: `UAT:M03:FG-HMI-001:V1`
- Workstation bersama: `WS03`
- Kapasitas workstation: 1

**Urutan uji**
1. Buat dua Sales Order terpisah sesuai data di atas.
2. Buat Production Plan dan Work Order dari masing-masing Sales Order.
3. Pastikan keduanya menggunakan UAT BOM.
4. Buat Job Card dari operasi yang memakai WS03.
5. Jadwalkan kedua Job Card pada waktu yang tumpang tindih.
   Contoh: PLC 09.00–09.24 dan HMI 09.00–09.18.
6. Catat konflik kapasitas/jadwal.
7. Jadwalkan ulang salah satu Job Card ke slot berikutnya, misalnya HMI 09.24–09.42.
8. Periksa kembali bahwa tidak ada overlap pada WS03.

**Hasil yang diharapkan**
Konflik pemakaian WS03 terlihat, kemudian jadwal diperbaiki tanpa mengubah BOM atau kapasitas
workstation. Simpan bukti jadwal sebelum dan sesudah reschedule.

## M04 — persetujuan revisi BOM dan jejak versi

**BOM awal**
- Produk: `FG-PLC-005`
- UAT BOM V1: `UAT:M04:FG-PLC-005:V1`
- Komponen: `RM-WIRE`
- Qty awal live BOM: 4,0 meter/unit
- Qty usulan: 4,5 meter/unit
- Harga live: Rp9.000/meter
- Selisih biaya material: Rp4.500/unit

**Urutan uji**
1. Login sebagai `cmp.uat.maker@example.com`.
2. Pastikan Maker dapat membaca BOM tetapi tidak dapat membuat, mengubah, submit, cancel,
   delete, atau amend BOM secara langsung.
3. Buat dokumen `CMP UAT BOM Change Request` dengan target BOM V1, item FG-PLC-005,
   old_wire_qty_m 4,0, new_wire_qty_m 4,5, dan alasan perubahan.
4. Jalankan aksi `Submit for Approval`.
5. Login sebagai `cmp.uat.checker@example.com`.
6. Periksa dokumen, lalu jalankan aksi `Approve`.
7. Tetap login sebagai Checker. Buat/duplikasi BOM baru sebagai V2 (jangan mengedit V1 yang
   dibuat Administrator) dengan key `UAT:M04:FG-PLC-005:V2`, `custom_cmp_uat=1`,
   `is_active=1`, `is_default=0`, ubah RM-WIRE menjadi 4,5 meter, dan catat ID Change Request
   pada checker notes/description. Hak write/submit Checker sengaja dibatasi hanya untuk BOM
   yang dibuat/menjadi miliknya.
8. Pertahankan V1 tetap tersedia dan tidak dibatalkan. Jangan memakai tombol Amend jika pada
   site tersebut tindakan Amend membatalkan V1.
9. Pastikan `Item.default_bom` FG-PLC-005 tetap menunjuk ke BOM produksi semula; jangan jadikan
   UAT V2 sebagai default. Buat Work Order lama memakai V1 dan Work Order baru memakai V2;
   bandingkan BOM yang direferensikan masing-masing Work Order.

**Hasil yang diharapkan**
Maker tidak dapat mengubah BOM langsung; Checker menyetujui perubahan; V1 dan V2 dapat
ditelusuri; V2 menunjukkan tambahan biaya Rp4.500/unit.

## M05 — konsumsi aktual melebihi BOM

**Produk dan BOM**
- Produk: `FG-PLC-001`
- UAT BOM: `UAT:M05:FG-PLC-001:V2`
- RM-WIRE standar live BOM: 2,5 meter/unit
- Konsumsi aktual uji: 3,5 meter/unit
- Kelebihan: 1 meter
- Harga live: Rp9.000/meter
- Varians material: Rp9.000/unit

Catatan: workbook memiliki dua versi: `FG-PLC-001-V1` memakai 2,0 meter dan
`FG-PLC-001-V2` memakai 2,5 meter. BOM aktif/default live `BOM-FG-PLC-001-004` cocok dengan
komponen V2. Karena itu pengujian memakai 2,5 meter; bukan mengambil V1 atau mengubah BOM produksi.

**Urutan uji**
1. Buat Work Order qty 1 menggunakan UAT BOM.
2. Catat kebutuhan standar RM-WIRE 2,5 meter.
3. Buat transaksi material consumption dengan penggunaan aktual 3,5 meter.
4. Selesaikan produksi sesuai alur ERPNext.
5. Bandingkan qty BOM, qty aktual Stock Entry, valuation, dan varians.

**Hasil yang diharapkan**
Konsumsi aktual lebih 1 meter dan selisih biaya material Rp9.000 dapat ditelusuri.
Pastikan tidak ada double consumption antara Material Transfer, Material Consumption, dan Manufacture.

## M06 — QC gagal, karantina, dan scrap

**Produk dan BOM**
- Produk: `FG-PLC-002`
- UAT BOM: `UAT:M06:FG-PLC-002:V1`
- Qty Work Order: 2
- Template: `CMP PLC Outgoing`
- Parameter: Tegangan Output (V)
- Batas: 23,5–24,5 V
- Hasil uji: satu unit 22,0 V (Reject), satu unit 24,0 V (Accepted)
- Karantina: `CMP UAT PLC Karantina - PCMP`
- Scrap: `CMP UAT Scrap - PCMP`

**Urutan uji**
1. Buat Work Order qty 2 dan selesaikan dua unit.
2. Buat Quality Inspection terpisah untuk unit pertama (qty/sample 1) dengan hasil 22,0 V;
   hasil harus Reject.
3. Buat Quality Inspection terpisah untuk unit kedua (qty/sample 1) dengan hasil 24,0 V;
   hasil harus Accepted. Pemisahan dokumen menjaga identitas hasil tiap unit tanpa mengasumsikan
   Item memakai Serial Number.
4. Pindahkan satu unit Reject ke warehouse karantina UAT PLC.
5. Putuskan scrap untuk unit Reject dan pindahkan ke UAT Scrap. Jika tahap akhir disposal
   dilakukan sebagai Material Issue, gunakan Account `Beban Scrap Simulasi - PCMP`.
6. Pertahankan satu unit Accepted di UAT PLC FG.
7. Pastikan hanya unit Accepted yang dapat dilanjutkan ke Delivery Note.

**Hasil yang diharapkan**
Satu unit gagal inspeksi tertahan di karantina lalu menjadi scrap; satu unit lolos QC tetap
tersedia sebagai barang jadi yang dapat dikirim.

## M07 — produksi parsial

**Produk dan BOM**
- Produk: `FG-HMI-002`
- UAT BOM: `UAT:M07:FG-HMI-002:V1`
- Work Order qty: 6
- Qty diproduksi: 2
- Sisa: 4

**Urutan uji**
1. Buat Work Order qty 6 menggunakan UAT BOM.
2. Transfer material yang dibutuhkan ke UAT WIP.
3. Buat Manufacture Stock Entry hanya untuk qty 2.
4. Jangan menutup atau membatalkan Work Order.
5. Periksa produced_qty, pending_qty, dan status Work Order.

**Hasil yang diharapkan**
Work Order tetap berjalan/partially completed; produced_qty 2 dan sisa qty 4.

## Daftar bukti akhir

- [ ] M01/M02/M08: satu SO yang sama, shortage, pembelian, receipt, produksi, DN, SI, SLE, GL.
- [ ] M03: dua Work Order/Job Card, jadwal overlap, jadwal hasil reschedule.
- [ ] M04: Change Request, workflow history, akses Maker ditolak, approval Checker, BOM V1/V2.
- [ ] M05: BOM requirement, actual consumption, variance 1 meter/Rp9.000.
- [ ] M06: dua Quality Inspection, karantina, scrap, satu unit accepted.
- [ ] M07: Work Order qty6, Manufacture qty2, remaining qty4.
- [ ] Semua dokumen memakai warehouse UAT dan BOM UAT; tidak ada perubahan BOM produksi.
