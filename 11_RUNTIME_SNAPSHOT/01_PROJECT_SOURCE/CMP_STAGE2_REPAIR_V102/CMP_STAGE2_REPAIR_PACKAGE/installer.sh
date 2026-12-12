#!/usr/bin/env bash
set -Eeuo pipefail
MODE="${1:-dry-run}"
CONTAINER="${CMP_BACKEND_CONTAINER:-erpnext-backend-1}"
SITE="frontend"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/repair.py"

case "$MODE" in dry-run|--dry-run) APPLY=0 ;; apply|--apply) APPLY=1 ;; *) echo "Usage: bash installer.sh [--dry-run|--apply]"; exit 2 ;; esac
command -v docker >/dev/null || { echo "STOP: docker command not found"; exit 10; }
docker inspect "$CONTAINER" >/dev/null 2>&1 || { echo "STOP: backend container not found: $CONTAINER"; exit 11; }
docker cp "$SCRIPT" "$CONTAINER:/tmp/cmp_stage2_repair.py"
echo "Target container=$CONTAINER site=$SITE mode=$([ "$APPLY" = 1 ] && echo APPLY || echo DRY-RUN)"
if [ "$APPLY" = 1 ]; then
  read -r -p "Type APPLY-FRONTEND-PCMP to continue: " CONFIRM
  [ "$CONFIRM" = "APPLY-FRONTEND-PCMP" ] || { echo "Cancelled."; exit 12; }
fi
# bench console is scoped to the explicitly selected site. No command is issued to client1.
# runpy gives the script a dedicated module namespace. This avoids the
# IPython console's exec/local-scope mismatch that hid module constants
# (for example TARGET_SITE) from run().
docker exec -i -e CMP_APPLY="$APPLY" "$CONTAINER" bash -lc \
  'cd /home/frappe/frappe-bench && bench --site frontend console' \
  <<< 'import runpy; runpy.run_path("/tmp/cmp_stage2_repair.py", run_name="__main__")'
