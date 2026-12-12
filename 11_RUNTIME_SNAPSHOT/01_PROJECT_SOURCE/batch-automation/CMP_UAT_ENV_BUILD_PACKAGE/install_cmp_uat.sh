#!/usr/bin/env bash
set -Eeuo pipefail

PACKAGE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="$PACKAGE_DIR/CMP_UAT_ENV_BUILD_OUTPUT_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUT_DIR"

die() { echo "[STOP] $*" >&2; exit 1; }
trap 'rc=$?; echo "[STOP] install_cmp_uat.sh failed at line ${LINENO} (exit ${rc}). No further steps were run." >&2' ERR

command -v docker >/dev/null 2>&1 || die "Docker CLI not found."
command -v sha256sum >/dev/null 2>&1 || die "sha256sum not found."
command -v comm >/dev/null 2>&1 || die "comm not found."
[[ -f "$PACKAGE_DIR/cmp_uat_build.py" ]] || die "cmp_uat_build.py missing."
[[ -f "$PACKAGE_DIR/cmp_uat_manifest.json" ]] || die "cmp_uat_manifest.json missing."
[[ -f "$PACKAGE_DIR/SHA256SUMS.txt" ]] || die "SHA256SUMS.txt missing."

cd "$PACKAGE_DIR"
sha256sum -c SHA256SUMS.txt
python3 -m json.tool cmp_uat_manifest.json >/dev/null

if [[ -n "${ERP_CONTAINER:-}" ]]; then
  C="$ERP_CONTAINER"
  docker inspect "$C" >/dev/null 2>&1 || die "ERP_CONTAINER does not exist: $C"
  [[ "$(docker inspect -f '{{.State.Running}}' "$C")" == "true" ]] || die "ERP_CONTAINER is not running: $C"
  docker exec "$C" bash -lc 'command -v bench >/dev/null 2>&1 && test -d /home/frappe/frappe-bench && test -d /home/frappe/frappe-bench/sites/frontend && cd /home/frappe/frappe-bench && bench --site frontend list-apps >/dev/null' \
    || die "Selected container does not contain the expected Frappe bench/site."
else
  mapfile -t DOCKER_IDS < <(docker ps --filter 'label=com.docker.compose.service=backend' -q)
  if [[ ${#DOCKER_IDS[@]} -eq 0 ]]; then
    mapfile -t DOCKER_IDS < <(docker ps --format '{{.ID}} {{.Names}}' | awk '$2 ~ /backend/ {print $1}')
  fi
  if [[ ${#DOCKER_IDS[@]} -eq 0 ]]; then
    mapfile -t DOCKER_IDS < <(docker ps -q)
  fi
  CANDIDATES=()
  for id in "${DOCKER_IDS[@]}"; do
    [[ -n "$id" ]] || continue
    if docker exec "$id" bash -lc 'command -v bench >/dev/null 2>&1 && test -d /home/frappe/frappe-bench && test -d /home/frappe/frappe-bench/sites/frontend && cd /home/frappe/frappe-bench && bench --site frontend list-apps >/dev/null' \
      >/dev/null 2>&1; then
      CANDIDATES+=("$id")
    fi
  done
  [[ "${#CANDIDATES[@]}" -eq 1 ]] || {
    printf 'Detected candidate containers: %s\n' "${CANDIDATES[*]:-none}" >&2
    die "Expected exactly one running ERPNext backend container. Set ERP_CONTAINER=<container_id> only if the correct backend is unambiguous."
  }
  C="${CANDIDATES[0]}"
fi

echo "$C" > "$OUT_DIR/container-id.txt"
echo "[OK] ERPNext backend container: $C"

APPS="$(docker exec "$C" bash -lc 'cd /home/frappe/frappe-bench && bench --site frontend list-apps')"
printf '%s\n' "$APPS" > "$OUT_DIR/site-apps.txt"
grep -Eq 'frappe[[:space:]]+16\.' <<<"$APPS" || die "Site frontend is not running Frappe 16."
grep -Eq 'erpnext[[:space:]]+16\.' <<<"$APPS" || die "Site frontend is not running ERPNext 16."

docker exec "$C" mkdir -p /tmp/CMP_UAT_BUILD_PACKAGE
docker cp "$PACKAGE_DIR/cmp_uat_build.py" "$C:/tmp/CMP_UAT_BUILD_PACKAGE/cmp_uat_build.py"
docker cp "$PACKAGE_DIR/cmp_uat_manifest.json" "$C:/tmp/CMP_UAT_BUILD_PACKAGE/cmp_uat_manifest.json"

docker exec "$C" bash -lc \
  'python3 -m py_compile /tmp/CMP_UAT_BUILD_PACKAGE/cmp_uat_build.py && python3 -m json.tool /tmp/CMP_UAT_BUILD_PACKAGE/cmp_uat_manifest.json >/dev/null' \
  || die "Python syntax or manifest JSON validation failed inside ERPNext container."

BACKUP_DIR="/home/frappe/frappe-bench/sites/frontend/private/backups"
docker exec "$C" mkdir -p "$BACKUP_DIR"
docker exec "$C" bash -lc "find '$BACKUP_DIR' -maxdepth 1 -type f -name '*database.sql*' -printf '%f\n' | sort" > "$OUT_DIR/db-before.txt"
docker exec "$C" bash -lc "find '$BACKUP_DIR' -maxdepth 1 -type f -name '*files.tar*' -printf '%f\n' | sort" > "$OUT_DIR/files-before.txt"

echo "[BACKUP] Creating database and files backup for site frontend..."
docker exec "$C" bash -lc 'cd /home/frappe/frappe-bench && bench --site frontend backup --with-files' \
  > "$OUT_DIR/backup.log" 2>&1 || {
    cat "$OUT_DIR/backup.log" >&2
    die "Backup command failed. Environment build was not started."
  }

docker exec "$C" bash -lc "find '$BACKUP_DIR' -maxdepth 1 -type f -name '*database.sql*' -size +0c -printf '%f\n' | sort" > "$OUT_DIR/db-after.txt"
docker exec "$C" bash -lc "find '$BACKUP_DIR' -maxdepth 1 -type f -name '*files.tar*' -size +0c -printf '%f\n' | sort" > "$OUT_DIR/files-after.txt"
comm -13 "$OUT_DIR/db-before.txt" "$OUT_DIR/db-after.txt" > "$OUT_DIR/new-db-backups.txt"
comm -13 "$OUT_DIR/files-before.txt" "$OUT_DIR/files-after.txt" > "$OUT_DIR/new-files-backups.txt"
[[ -s "$OUT_DIR/new-db-backups.txt" ]] || die "Fresh non-empty database backup was not verified. Environment build was not started."
[[ -s "$OUT_DIR/new-files-backups.txt" ]] || die "Fresh files backup was not verified. Environment build was not started."
{
  echo "Database backup:"
  cat "$OUT_DIR/new-db-backups.txt"
  echo
  echo "Files backup:"
  cat "$OUT_DIR/new-files-backups.txt"
} > "$OUT_DIR/backup-files.txt"

echo "[OK] Fresh database and files backups verified."
echo "[BUILD] Running fail-closed live preflight and UAT environment build..."

set +e
docker exec -i "$C" bash -lc 'cd /home/frappe/frappe-bench && bench --site frontend console' \
  > "$OUT_DIR/bench-console.log" 2>&1 <<'PY'
import runpy
import sys
import traceback

try:
    ns = runpy.run_path("/tmp/CMP_UAT_BUILD_PACKAGE/cmp_uat_build.py")
    ns["run"]("/tmp/CMP_UAT_BUILD_PACKAGE/cmp_uat_manifest.json")
except BaseException:
    traceback.print_exc()
    print("CMP_UAT_BUILD_STATUS=FAILED")
    sys.exit(2)
exit()
PY
RUN_RC=$?
set -e

if ! grep -q 'CMP_UAT_BUILD_STATUS=SUCCESS' "$OUT_DIR/bench-console.log" || [[ "$RUN_RC" -ne 0 ]]; then
  docker cp "$C:/tmp/CMP_UAT_ENV_BUILD_REPORT.json" "$OUT_DIR/" >/dev/null 2>&1 || true
  docker cp "$C:/tmp/CMP_UAT_ENV_BUILD_REPORT.txt" "$OUT_DIR/" >/dev/null 2>&1 || true
  echo "[FAILED] Build did not report success. Review:" >&2
  echo "  $OUT_DIR/bench-console.log" >&2
  echo "  $OUT_DIR/CMP_UAT_ENV_BUILD_REPORT.txt (if generated)" >&2
  exit 1
fi

docker cp "$C:/tmp/CMP_UAT_ENV_BUILD_REPORT.json" "$OUT_DIR/" >/dev/null 2>&1 || true
docker cp "$C:/tmp/CMP_UAT_ENV_BUILD_REPORT.txt" "$OUT_DIR/" >/dev/null 2>&1 || true

# Recover the final report from the console result line if the post-commit file refresh failed.
python3 - "$OUT_DIR/bench-console.log" "$OUT_DIR/CMP_UAT_ENV_BUILD_REPORT.json" <<'PYRECOVER'
import json, os, sys
log_path, report_path = sys.argv[1], sys.argv[2]
try:
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("CMP_UAT_BUILD_RESULT="):
                data = json.loads(line.split("=", 1)[1])
                with open(report_path, "w", encoding="utf-8") as out:
                    json.dump(data, out, ensure_ascii=False, indent=2)
                break
except Exception:
    pass
PYRECOVER

python3 - "$OUT_DIR/CMP_UAT_ENV_BUILD_REPORT.json" <<'PYVERIFY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    report = json.load(f)
if report.get("status") not in ("SETUP_READY_FOR_UAT_EXECUTION", "ALREADY_BUILT_VERIFIED"):
    raise SystemExit("Build report is not in a committed-ready state: " + str(report.get("status")))
if report.get("commit_status") != "COMMITTED":
    raise SystemExit("Database commit is not verified in the build report")
PYVERIFY

echo
echo "=============================================================="
echo "CMP UAT ENVIRONMENT BUILD COMPLETED"
echo "Site: frontend"
echo "Container: $C"
echo "Output: $OUT_DIR"
echo "Status: $(grep '\"status\"' "$OUT_DIR/CMP_UAT_ENV_BUILD_REPORT.json" | head -n 1 | tr -d '",')"
echo
echo "IMPORTANT:"
echo "- M01-M08 business transactions have NOT been executed."
echo "- Source BOMs, Item.default_bom, all Company defaults except the three verified trade/operating accounts, and historical transactions were protected."
echo "- Do not run a second manual import of the same UAT BOMs or opening stock."
echo "- Upload the JSON/TXT report and bench-console.log back to the project chat."
echo "=============================================================="
