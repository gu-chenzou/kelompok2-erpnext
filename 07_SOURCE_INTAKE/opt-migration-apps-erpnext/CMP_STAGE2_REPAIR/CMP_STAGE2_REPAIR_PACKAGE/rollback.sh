#!/usr/bin/env bash
set -Eeuo pipefail
BACKUP_HOST="${1:-}"
CONTAINER="${CMP_BACKEND_CONTAINER:-erpnext-backend-1}"
[ -n "$BACKUP_HOST" ] || { echo "Usage: bash rollback.sh /path/to/backup.json"; exit 2; }
[ -f "$BACKUP_HOST" ] || { echo "STOP: backup file not found"; exit 3; }
docker inspect "$CONTAINER" >/dev/null 2>&1 || { echo "STOP: backend container not found"; exit 4; }
docker cp "$BACKUP_HOST" "$CONTAINER:/tmp/cmp_stage2_rollback_backup.json"
read -r -p "Type ROLLBACK-FRONTEND-PCMP to continue: " CONFIRM
[ "$CONFIRM" = "ROLLBACK-FRONTEND-PCMP" ] || { echo "Cancelled."; exit 5; }
docker cp "$(dirname "$0")/rollback.py" "$CONTAINER:/tmp/cmp_stage2_rollback.py"
docker exec -i -e CMP_BACKUP_FILE=/tmp/cmp_stage2_rollback_backup.json "$CONTAINER" bash -lc \
  'cd /home/frappe/frappe-bench && bench --site frontend console' \
  <<< 'exec(open("/tmp/cmp_stage2_rollback.py", encoding="utf-8").read())'
