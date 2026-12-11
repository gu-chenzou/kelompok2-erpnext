CMP UAT SETUP V2.4
PT Cakrawala Manufaktur Presisi
Target ERPNext site: frontend

TUJUAN
Memulihkan setup V2.3 secara idempotent dan menyiapkan environment UAT terisolasi.
Tidak ada transaksi historis yang dihapus, dibatalkan, atau diamend.
Tidak ada Sales Order, Work Order, Delivery Note, atau Sales Invoice yang dibuat otomatis.

PERBAIKAN UTAMA DARI V2.3
1. Tidak membuat clone Item SA-ECP/SA-PLC/SA-HMI, sehingga error "Default BOM (SA-ECP) must be active for this item..." dihindari.
2. BOM UAT dibuat sebagai versi aktif NON-DEFAULT dengan custom_cmp_uat_key.
3. Tidak menggunakan SAVEPOINT / rollback-to-savepoint.
4. Setiap dokumen baru disimpan per dokumen; script dapat dijalankan ulang tanpa menggandakan dokumen yang sudah berhasil.
5. Item RM-PCB-ECP-UAT dibuat dengan default_bom dikosongkan sebelum insert dan stok awal sengaja nol untuk M02.
6. Maker tidak lagi memiliki Manufacturing Manager agar tidak dapat melewati approval dengan mengedit BOM langsung.
7. Backup site dibuat sebelum APPLY.

ISI SETUP
- 13 warehouse UAT: RM, WIP, FG, Karantina untuk ECP/PLC/HMI + 1 Scrap.
- 1 Item UAT: RM-PCB-ECP-UAT (stok nol).
- 6 BOM UAT: ECP/PLC/HMI masing-masing Sub-Assembly dan Finished Good.
- 3 Quality Inspection Template UAT.
- CMP UAT Buying Price List dan harga beli item PCB UAT.
- Stock Reconciliation opening stock terpisah untuk masing-masing lane, dihitung dari BOM aktual x 3 unit x buffer 3.
- Draft CMP UAT BOM Change Request untuk M04.
- Workflow maker-checker diperketat.

CATATAN PENTING
- BOM UAT dibuat NON-DEFAULT agar BOM historis tidak terganggu.
- Saat membuat Sales Order / Production Plan / Work Order, pilih BOM UAT yang sesuai dari report JSON.
- Untuk transaksi M01/M02/M08: gunakan customer PT Tirta Investama, item FG-ECP-004, CMP Selling, harga Rp5.400.000/Nos. Rekomendasi quantity 2 unit (total Rp10.800.000).
- M02 sengaja menampilkan kekurangan RM-PCB-ECP-UAT; semua bahan lain di lane ECP disiapkan dengan buffer.
- Data supplier yang sudah tersedia: PT Sirkuit Nusa Simulasi.
- Script tidak mengubah default Company, default warehouse item existing, BOM default existing, atau transaksi historis.

CARA JALAN
1. Ekstrak paket di VPS:
   mkdir -p /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_4
   tar -xzf /root/backups/erpnext-transfers/CMP_UAT_SETUP_V2_4.tar.gz -C /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_4

2. Masuk folder:
   cd /kelompok/erpnext/batch-automation/CMP_UAT_SETUP_V2_4

3. Verifikasi checksum:
   sha256sum -c SHA256SUMS.txt

4. Jalankan:
   chmod +x cmp_uat_setup_v2_4.sh
   bash cmp_uat_setup_v2_4.sh

5. Kirim kembali isi result.json atau terminal output untuk validasi akhir.

BACKUP / LOG
Disimpan otomatis di:
   /root/backups/cmp-uat-v2_4/<timestamp>/

Jika APPLY berhenti di tengah, jangan hapus objek apa pun. Jalankan ulang script yang sama setelah penyebab error diperbaiki; objek yang sudah dibuat akan dikenali.
