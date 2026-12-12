#!/usr/bin/env bash
set -Eeuo pipefail

SITE="frontend"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_STAMP="$(date +%Y%m%d_%H%M%S)"
RUN_DIR="/root/backups/cmp-uat-v2_4/${RUN_STAMP}"
mkdir -p "$RUN_DIR"

echo "=================================================="
echo " CMP UAT V2.4 - SAFE ENVIRONMENT SETUP"
echo " Site: ${SITE}"
echo " Run:  ${RUN_STAMP}"
echo "=================================================="

BACKEND=""
while read -r C; do
  if docker exec "$C" test -d /home/frappe/frappe-bench/apps/frappe >/dev/null 2>&1 \
     && docker exec "$C" test -d /home/frappe/frappe-bench/sites/${SITE} >/dev/null 2>&1; then
    BACKEND="$C"
    break
  fi
done < <(docker ps --format '{{.ID}}')

if [[ -z "$BACKEND" ]]; then
  echo "[FATAL] Container ERPNext backend tidak ditemukan."
  exit 1
fi
echo "[INFO] Backend container: ${BACKEND}"

echo
echo "[1/4] Backup site frontend sebelum perubahan"
docker exec "$BACKEND" bash -lc \
  "cd /home/frappe/frappe-bench && bench --site ${SITE} backup --with-files" \
  2>&1 | tee "$RUN_DIR/backup.log"

mkdir -p "$RUN_DIR/site-backup"
docker exec "$BACKEND" bash -lc \
  "find /home/frappe/frappe-bench/sites/${SITE}/private/backups -maxdepth 1 -type f -mmin -10 -print" \
  > "$RUN_DIR/backup-files.txt" || true

while IFS= read -r P; do
  [[ -z "$P" ]] && continue
  docker cp "${BACKEND}:${P}" "$RUN_DIR/site-backup/" >/dev/null
done < "$RUN_DIR/backup-files.txt"

if ! find "$RUN_DIR/site-backup" -type f | grep -q .; then
  echo "[FATAL] Backup tidak berhasil disalin ke ${RUN_DIR}/site-backup."
  echo "Tidak ada perubahan ERPNext dilakukan."
  exit 1
fi

echo
echo "[2/4] Salin script ke container"
docker cp "$SCRIPT_DIR/cmp_uat_setup_v2_4.py" \
  "${BACKEND}:/tmp/cmp_uat_setup_v2_4.py"

echo
echo "[3/4] Jalankan preflight + apply idempotent"
set +e
docker exec -i "$BACKEND" bash -lc \
  "cd /home/frappe/frappe-bench && bench --site ${SITE} console" \
  2>&1 <<'PY' | tee "$RUN_DIR/setup.log"
ns = {"__name__": "__main__"}
exec(compile(open('/tmp/cmp_uat_setup_v2_4.py').read(),
             '/tmp/cmp_uat_setup_v2_4.py', 'exec'), ns, ns)
exit()
PY
RUN_STATUS=${PIPESTATUS[0]}
set -e

echo
echo "[4/4] Ambil laporan hasil"
docker cp "${BACKEND}:/tmp/cmp_uat_setup_v2_4_report.json" \
  "$RUN_DIR/result.json" >/dev/null 2>&1 || true

if [[ "$RUN_STATUS" -ne 0 ]]; then
  echo "[FATAL] V2.4 gagal/parsial. Backup dan log tersimpan di:"
  echo "$RUN_DIR"
  [[ -f "$RUN_DIR/result.json" ]] && cat "$RUN_DIR/result.json"
  exit "$RUN_STATUS"
fi

if [[ ! -s "$RUN_DIR/result.json" ]]; then
  echo "[FATAL] Report JSON tidak ditemukan. Periksa $RUN_DIR/setup.log"
  exit 1
fi

REPORT_STATUS="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("status","MISSING"))' "$RUN_DIR/result.json")"
if [[ "$REPORT_STATUS" != "APPLY_PASS" ]]; then
  echo "[FATAL] Status setup: $REPORT_STATUS"
  echo "Tidak melanjutkan ke presentasi. Kirim result.json dan setup.log."
  exit 1
fi

echo
echo "=================================================="
echo " CMP UAT V2.4 SELESAI"
echo "=================================================="
cat "$RUN_DIR/result.json"
echo
echo "BACKUP: $RUN_DIR/site-backup"
echo "LOG:    $RUN_DIR/setup.log"
echo "REPORT: $RUN_DIR/result.json"
