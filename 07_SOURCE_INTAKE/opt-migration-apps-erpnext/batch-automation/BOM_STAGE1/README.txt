ERPNext PT Cakrawala Manufaktur Presisi — BOM Master Stage 1

Isi:
- CMP_SubBOM_Manifest.json: definisi 8 sub-BOM dari sheet IMPOR - BOM Sub workbook Revisi 80.
- 01_SubBOM_Stage1.py: Frappe Console script, default DRY RUN.

PENTING:
1. Transfer hanya melalui Cloudflare Tunnel, bukan SSH/SCP/SFTP.
2. Ekstrak file dan salin manifest + script ke container backend.
3. Jalankan script di bench --site frontend console.
4. Mode default APPLY=False: hanya validasi, tidak membuat/mengubah dokumen.
5. Review output. Jika semua 8 sub-BOM lolos, ubah APPLY=False menjadi APPLY=True dan jalankan ulang.
6. Script akan mempertahankan BOM SA-PLC jika komponen dan operasinya cocok. Jika ada mismatch, berhenti.
7. Script hanya membuat sub-BOM yang belum ada sebagai active default. Tidak mengubah BOM FG, transaksi, stok, atau akuntansi.
8. Setelah 8 sub-BOM valid, tahap berikutnya adalah amend BOM FG untuk menghubungkan komponen SA ke BOM No yang tepat. Itu tahap terpisah karena BOM FG existing sudah Submitted dan tidak boleh diubah langsung.
