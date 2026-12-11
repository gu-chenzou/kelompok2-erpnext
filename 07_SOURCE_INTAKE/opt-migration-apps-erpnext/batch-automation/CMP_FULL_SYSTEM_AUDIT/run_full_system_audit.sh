#!/usr/bin/env bash
set -Eeuo pipefail

SITE="${ERP_SITE:-frontend}"
CONTAINER="${ERP_CONTAINER:-}"
RUN_ID="$(date -u +%Y%m%d_%H%M%S)"
ROOT="/root/backups/cmp-full-system-audit"
RUN_DIR="$ROOT/$RUN_ID"
PACKAGE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYFILE="cmp_full_system_audit.py"
REPORT_JSON="CMP_FULL_SYSTEM_AUDIT.json"
REPORT_TXT="CMP_FULL_SYSTEM_AUDIT.txt"

mkdir -p "$RUN_DIR"
LOG="$RUN_DIR/audit.log"
exec > >(tee -a "$LOG") 2>&1

echo "=================================================="
echo " CMP FULL SYSTEM AUDIT — READ ONLY"
echo " Site: $SITE"
echo " Run:  $RUN_ID"
echo "=================================================="

cd "$PACKAGE_DIR"

if [[ -f SHA256SUMS.txt ]]; then
  echo "[1/7] Verifikasi integritas paket"
  sha256sum -c SHA256SUMS.txt
else
  echo "[FATAL] SHA256SUMS.txt tidak ditemukan."
  exit 1
fi

command -v docker >/dev/null || { echo "[FATAL] Docker tidak tersedia."; exit 1; }
command -v python3 >/dev/null || { echo "[FATAL] python3 tidak tersedia di host."; exit 1; }

if [[ -z "$CONTAINER" ]]; then
  mapfile -t MATCHES < <(docker ps --format '{{.ID}} {{.Names}}' | awk '$2 ~ /erpnext-backend-1/ {print $1}')
  if [[ "${#MATCHES[@]}" -eq 1 ]]; then
    CONTAINER="${MATCHES[0]}"
  elif [[ "${#MATCHES[@]}" -gt 1 ]]; then
    echo "[FATAL] Lebih dari satu container cocok dengan erpnext-backend-1:"
    docker ps --format '{{.ID}} {{.Names}}' | grep 'erpnext-backend-1' || true
    echo "Set ERP_CONTAINER secara eksplisit setelah memastikan container backend yang benar."
    exit 1
  else
    echo "[FATAL] Container erpnext-backend-1 tidak ditemukan."
    echo "Container aktif:"
    docker ps --format '  {{.ID}} {{.Names}}'
    exit 1
  fi
fi

echo "[2/7] Memastikan container dan site"
docker inspect "$CONTAINER" >/dev/null
docker exec "$CONTAINER" bash -lc "test -d /home/frappe/frappe-bench/sites/$SITE"
echo "Container: $CONTAINER"
echo "Site: $SITE"

echo "[3/7] Memeriksa aplikasi terpasang"
docker exec "$CONTAINER" bash -lc \
  "cd /home/frappe/frappe-bench && bench --site '$SITE' list-apps"

echo "[4/7] Menyalin audit Python ke container"
docker cp "$PACKAGE_DIR/$PYFILE" "$CONTAINER:/tmp/$PYFILE"

echo "[5/7] Menjalankan audit read-only melalui Frappe ORM"
docker exec -i "$CONTAINER" bash -lc \
  "cd /home/frappe/frappe-bench && bench --site '$SITE' console" <<'PY'
ns = {"__name__": "__main__"}
path = "/tmp/cmp_full_system_audit.py"
source = open(path, "r", encoding="utf-8").read()
exec(compile(source, path, "exec"), ns, ns)
exit()
PY

echo "[6/7] Mengambil dan memvalidasi laporan"
docker cp "$CONTAINER:/tmp/CMP_FULL_SYSTEM_AUDIT.json" "$RUN_DIR/$REPORT_JSON"
docker cp "$CONTAINER:/tmp/CMP_FULL_SYSTEM_AUDIT.txt" "$RUN_DIR/$REPORT_TXT"
python3 -m json.tool "$RUN_DIR/$REPORT_JSON" >/dev/null
test -s "$RUN_DIR/$REPORT_JSON"
test -s "$RUN_DIR/$REPORT_TXT"

echo "[7/7] Membuat paket hasil audit"
tar -czf "$RUN_DIR/CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.tar.gz" \
  -C "$RUN_DIR" "$REPORT_JSON" "$REPORT_TXT" "audit.log"

sha256sum "$RUN_DIR/CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.tar.gz" \
  > "$RUN_DIR/CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.sha256"

echo
echo "========== AUDIT OUTPUT =========="
ls -lh "$RUN_DIR/$REPORT_JSON" "$RUN_DIR/$REPORT_TXT" \
  "$RUN_DIR/CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.tar.gz"
python3 - "$RUN_DIR/$REPORT_JSON" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8"))
print("DECISION:", d.get("decision"))
print("SUMMARY:", json.dumps(d.get("summary", {}), ensure_ascii=False))
print("FINAL SIGNOFF:", json.dumps(d.get("final_signoff", {}), ensure_ascii=False))
PY

echo
echo "REPORT_DIR=$RUN_DIR"
echo "RESULT_ARCHIVE=$RUN_DIR/CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.tar.gz"

# Upload hasil ke layanan transfer lokal bila token dan service tersedia.
if [[ -r /etc/erpnext-transfer.env ]] && curl -fsS --max-time 3 http://127.0.0.1:47212/health >/dev/null; then
  TOKEN="$(grep '^TOKEN=' /etc/erpnext-transfer.env | head -n1 | cut -d= -f2-)"
  if [[ -n "$TOKEN" ]]; then
    ARCHIVE="$RUN_DIR/CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.tar.gz"
    UPLOAD_NAME="CMP_FULL_SYSTEM_AUDIT_RESULT_$RUN_ID.tar.gz"
    echo
    echo "[OPTIONAL TRANSFER] Mengirim hasil audit ke layanan transfer lokal"
    curl -f -X PUT "http://127.0.0.1:47212/upload/$UPLOAD_NAME" \
      -H "X-Upload-Token: $TOKEN" \
      --data-binary "@$ARCHIVE"
    echo "UPLOAD_FILENAME=$UPLOAD_NAME"
  else
    echo "[INFO] Token transfer kosong; hasil tetap tersimpan di $RUN_DIR."
  fi
else
  echo "[INFO] Transfer service tidak aktif/konfigurasi tidak tersedia; hasil tetap tersimpan di $RUN_DIR."
fi

echo
echo "DONE: READ ONLY. Tidak ada transaksi, stok, BOM, workflow, atau master data yang diubah."
