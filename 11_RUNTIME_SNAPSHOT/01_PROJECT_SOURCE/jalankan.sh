mkdir -p /root/backups/erpnext-transfers

cat > /root/backups/erpnext-transfers/CMP_SOURCE_DISCOVERY_AUDIT.sh <<'BASH'
#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# ============================================================
# CMP COMPLETE SOURCE & ENVIRONMENT DISCOVERY AUDIT
# Project : PT Cakrawala Manufaktur Presisi
# Mode    : READ ONLY
# Target  : ERPNext site frontend only
# ============================================================

BACKEND="erpnext-backend-1"
BENCH="/home/frappe/frappe-bench"
BENCH_EXE="/usr/local/bin/bench"
SITE="frontend"
TRANSFER="/root/backups/erpnext-transfers"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$TRANSFER/CMP_SOURCE_DISCOVERY_AUDIT_$STAMP"
ARCHIVE="$TRANSFER/CMP_SOURCE_DISCOVERY_AUDIT_$STAMP.tar.gz"

CONTAINERS=(
  erpnext-backend-1
  erpnext-frontend-1
  erpnext-queue-long-1
  erpnext-queue-short-1
  erpnext-websocket-1
  erpnext-scheduler-1
  erpnext-db-1
  erpnext-redis-queue-1
  erpnext-redis-cache-1
  erpnext-configurator-1
)

HOST_DIRS=(
  /opt/migration/apps/erpnext
  /root/migration-staging/erpnext
  /kelompok/erpnext
  /home/ubuntu/kelompok
  /root/CMP_CHAT2_COMPLETION
  /root/backups/erpnext-transfers
)

SOURCE_HOST_DIRS=(
  /opt/migration/apps/erpnext
  /root/migration-staging/erpnext
  /kelompok/erpnext
  /home/ubuntu/kelompok
  /root/CMP_CHAT2_COMPLETION
)

die() {
    echo "[STOP] $*" >&2
    exit 1
}

section() {
    printf '\n============================================================\n'
    printf '%s\n' "$1"
    printf '============================================================\n'
}

mkdir -p "$TRANSFER"
mkdir -m 700 "$OUT"

[[ "$(id -u)" -eq 0 ]] || die "Jalankan dari VPS MAIN sebagai root."
command -v docker >/dev/null || die "Docker tidak tersedia."
command -v python3 >/dev/null || die "Python3 tidak tersedia."
command -v find >/dev/null || die "find tidak tersedia."
command -v tar >/dev/null || die "tar tidak tersedia."
command -v sha256sum >/dev/null || die "sha256sum tidak tersedia."

docker inspect "$BACKEND" >/dev/null 2>&1 ||
    die "Container backend tidak ditemukan."

[[ "$(docker inspect -f '{{.State.Running}}' "$BACKEND")" == "true" ]] ||
    die "Backend container tidak berjalan."

log() {
    echo "[$(date -u '+%H:%M:%S')] $*"
}

log "Starting CMP read-only discovery audit."

# ============================================================
# 00 - SCOPE AND SAFETY
# ============================================================

cat > "$OUT/00_README_SCOPE.txt" <<EOF
CMP COMPLETE SOURCE & ENVIRONMENT DISCOVERY AUDIT

Project       : PT Cakrawala Manufaktur Presisi
Host          : $(hostname)
Timestamp UTC : $STAMP
Backend       : $BACKEND
Bench         : $BENCH
Site          : $SITE
Mode          : READ ONLY

PURPOSE:
Map the actual ERPNext source, Git repositories,
Docker mounts, deployment files, customizations,
and historical project directories before GitHub migration.

STRICT EXCLUSIONS:
- Site client1 is not inspected.
- No database writes.
- No source modifications.
- No permission changes.
- No Docker restart/build/pull.
- No bench migrate/install/update.
- No backup creation.
- No credentials or secret values exported.

SECURITY:
This report contains metadata and source file paths.
It does not intentionally contain source file contents,
database transaction records, passwords, tokens,
site_config values, or .env values.

IMPORTANT:
Historical paths are candidates, not proof of current state.
Current findings must be distinguished from historical findings.
EOF

# ============================================================
# 01 - HOST SYSTEM AND DOCKER
# ============================================================

{
section "01 - HOST SYSTEM"

date -Is
hostname
hostnamectl 2>/dev/null || true
uname -a
cat /etc/os-release 2>/dev/null || true

echo
echo "=== DISK ==="
df -hT

echo
echo "=== MEMORY ==="
free -h

echo
echo "=== DOCKER VERSION ==="
docker version 2>&1 | head -35

echo
echo "=== DOCKER COMPOSE VERSION ==="
docker compose version 2>&1 || true

echo
echo "=== ERPNext COMPOSE PROJECT ==="
docker compose ls 2>/dev/null |
    awk 'NR==1 || $1=="erpnext"'

echo
echo "=== DOCKER STORAGE ==="
docker info --format \
'Root={{.DockerRootDir}} Driver={{.Driver}}' 2>/dev/null || true

} > "$OUT/01_HOST_SYSTEM_DOCKER.txt" 2>&1

# ============================================================
# 02 - CONTAINER INSPECTION
# Only explicit CMP service allowlist.
# client1 is deliberately excluded.
# ============================================================

{
section "02 - ERPNext CONTAINER INSPECTION"

for C in "${CONTAINERS[@]}"; do

    echo
    echo "------------------------------------------------------------"
    echo "CONTAINER: $C"
    echo "------------------------------------------------------------"

    if ! docker inspect "$C" >/dev/null 2>&1; then
        echo "STATUS: NOT FOUND"
        continue
    fi

    docker inspect "$C" | python3 -c '
import json,sys

d=json.load(sys.stdin)[0]
c=d.get("Config",{})
s=d.get("State",{})
labels=c.get("Labels") or {}

print("Name:",d.get("Name","").lstrip("/"))
print("Container ID:",d.get("Id",""))
print("Status:",s.get("Status",""))
print("Running:",s.get("Running",""))
print("Started:",s.get("StartedAt",""))
print("Image:",c.get("Image",""))
print("Image ID:",d.get("Image",""))
print("User:",c.get("User",""))
print("Working Directory:",c.get("WorkingDir",""))
print("Restart Policy:",d.get("HostConfig",{}).get("RestartPolicy",{}))
print("Compose Project:",labels.get("com.docker.compose.project",""))
print("Compose Service:",labels.get("com.docker.compose.service",""))

print("Environment variable NAMES only:")
for item in sorted(c.get("Env") or []):
    if "=" in item:
        print(" ",item.split("=",1)[0])

print("MOUNTS:")
for m in d.get("Mounts") or []:
    print({
      "type":m.get("Type"),
      "name":m.get("Name"),
      "source":m.get("Source"),
      "destination":m.get("Destination"),
      "rw":m.get("RW")
    })

print("NETWORKS:")
for name,n in (d.get("NetworkSettings",{}).get("Networks") or {}).items():
    print({
      "name":name,
      "ip":n.get("IPAddress")
    })

print("PORTS:")
print(d.get("NetworkSettings",{}).get("Ports",{}))
' || true

done

} > "$OUT/02_CONTAINER_INSPECTION.txt" 2>&1

# ============================================================
# 03 - DOCKER FILESYSTEM DIFF
# Detect changes in container writable layers.
# Only report paths; never export file contents.
# ============================================================

{
section "03 - DOCKER FILESYSTEM DIFFERENCES"

for C in "${CONTAINERS[@]}"; do

    echo
    echo "CONTAINER: $C"

    if docker inspect "$C" >/dev/null 2>&1; then
        echo "Changes related to Bench/apps/sites/frontend:"
        docker diff "$C" 2>/dev/null |
            grep -E '/home/frappe/frappe-bench/(apps|sites/frontend|config)' ||
            echo "No matching changes reported."
    else
        echo "Container unavailable."
    fi

done

} > "$OUT/03_DOCKER_FILESYSTEM_DIFF.txt" 2>&1

# ============================================================
# 04 - HOST PROJECT DIRECTORIES
# ============================================================

{
section "04 - HOST PROJECT DIRECTORY DISCOVERY"

for P in "${HOST_DIRS[@]}"; do

    echo
    echo "------------------------------------------------------------"
    echo "PATH: $P"
    echo "------------------------------------------------------------"

    if [[ ! -d "$P" ]]; then
        echo "NOT FOUND"
        continue
    fi

    ls -ld "$P"

    echo
    echo "DIRECTORY / FILE TREE (maximum depth 5):"

    find "$P" -mindepth 1 -maxdepth 5 \
      \( \
        -name .git -o \
        -name node_modules -o \
        -name __pycache__ -o \
        -name .venv -o \
        -name venv -o \
        -name env -o \
        -name .cache -o \
        -name .pytest_cache -o \
        -name dist -o \
        -name build -o \
        -name .env -o \
        -name '*.pem' -o \
        -name '*.key' -o \
        -name '*.sql' -o \
        -name '*.sql.gz' -o \
        -name '*.tar' -o \
        -name '*.tar.gz' -o \
        -name '*.zip' \
      \) -prune -o \
      -printf '%y | %s bytes | %TY-%Tm-%Td %TH:%TM | %p\n' \
      2>/dev/null | sort

done

} > "$OUT/04_HOST_DIRECTORY_TREE.txt" 2>&1

# ============================================================
# 05 - HOST SOURCE FILE INVENTORY
# ============================================================

{
section "05 - HOST SOURCE FILE INVENTORY"

for P in "${SOURCE_HOST_DIRS[@]}"; do

    [[ -d "$P" ]] || continue

    echo
    echo "SOURCE ROOT: $P"

    find "$P" \
      \( -type d \( \
        -name .git -o \
        -name node_modules -o \
        -name __pycache__ -o \
        -name .venv -o \
        -name venv -o \
        -name env -o \
        -name .cache -o \
        -name dist -o \
        -name build \
      \) -prune \) -o \
      \( -type f \( \
        -iname '*.py' -o \
        -iname '*.js' -o \
        -iname '*.jsx' -o \
        -iname '*.ts' -o \
        -iname '*.tsx' -o \
        -iname '*.mjs' -o \
        -iname '*.cjs' -o \
        -iname '*.css' -o \
        -iname '*.scss' -o \
        -iname '*.html' -o \
        -iname '*.json' -o \
        -iname '*.jsonc' -o \
        -iname '*.md' -o \
        -iname '*.yaml' -o \
        -iname '*.yml' -o \
        -iname '*.toml' -o \
        -iname '*.xml' -o \
        -iname '*.sql' -o \
        -iname '*.sh' -o \
        -iname '*.jinja' -o \
        -iname '*.jinja2' -o \
        -iname '*.vue' -o \
        -iname '*.svelte' \
      \) -printf '%p | %s bytes\n' \) \
      2>/dev/null | sort

done

} > "$OUT/05_HOST_SOURCE_FILES.txt" 2>&1

# ============================================================
# 06 - HOST GIT REPOSITORIES
# ============================================================

{
section "06 - HOST GIT REPOSITORY FORENSICS"

for P in "${SOURCE_HOST_DIRS[@]}"; do
    [[ -d "$P" ]] || continue

    while IFS= read -r -d '' MARKER; do

        REPO="${MARKER%/.git}"

        [[ -f "$MARKER" ]] && REPO="$(dirname "$MARKER")"

        echo
        echo "------------------------------------------------------------"
        echo "REPOSITORY: $REPO"
        echo "------------------------------------------------------------"

        if ! git -C "$REPO" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
            continue
        fi

        echo "ROOT:"
        git -C "$REPO" rev-parse --show-toplevel

        echo
        echo "BRANCH:"
        git -C "$REPO" branch --show-current

        echo
        echo "LATEST COMMITS:"
        git -C "$REPO" log -5 --format='%h | %cs | %s' 2>&1 || true

        echo
        echo "TRACKED FILE COUNT:"
        git -C "$REPO" ls-files | wc -l

        echo
        echo "STATUS:"
        git -C "$REPO" status --short --branch 2>&1 || true

        echo
        echo "DIFF STAT:"
        git -C "$REPO" diff --stat HEAD 2>&1 || true

        echo
        echo "DIFF FILE NAMES:"
        git -C "$REPO" diff --name-status HEAD 2>&1 || true

        echo
        echo "UNTRACKED FILE NAMES:"
        git -C "$REPO" ls-files --others --exclude-standard 2>&1 || true

        echo
        echo "REMOTES (credentials removed):"

        while IFS= read -r REMOTE; do
            RAW="$(git -C "$REPO" remote get-url "$REMOTE" 2>/dev/null || true)"

            SAFE="$(python3 -c '
import sys
from urllib.parse import urlsplit

s=sys.argv[1]
if "://" in s:
    u=urlsplit(s)
    print(f"{u.scheme}://{u.hostname or \"unknown\"}{u.path}")
elif ":" in s and not s.startswith("/"):
    host,path=s.split(":",1)
    host=host.rsplit("@",1)[-1]
    print(f"ssh://{host}/{path.lstrip(chr(47))}")
else:
    print("[local or unknown remote]")
' "$RAW")"

            echo "$REMOTE -> $SAFE"

        done < <(git -C "$REPO" remote)

    done < <(
      find "$P" -maxdepth 7 \
        \( -type d \( \
          -name node_modules -o \
          -name __pycache__ -o \
          -name .venv -o \
          -name venv -o \
          -name env \
        \) -prune \) -o \
        -name .git -print0 2>/dev/null
    )

done

} > "$OUT/06_HOST_GIT_FORENSICS.txt" 2>&1

# ============================================================
# 07 - BENCH AND SITE FRONTEND
# ============================================================

{
section "07 - LIVE BENCH STRUCTURE"

docker exec "$BACKEND" bash -lc "
set +e

BENCH='$BENCH'
BENCH_EXE='$BENCH_EXE'
SITE='$SITE'

echo '=== USER ==='
id

echo
echo '=== BENCH TOP LEVEL ==='
ls -lah \"\$BENCH\"

echo
echo '=== BENCH TOP LEVEL DIRECTORIES ==='
find \"\$BENCH\" -mindepth 1 -maxdepth 1 \
  -printf '%y | %f | %s bytes\n' 2>/dev/null | sort

echo
echo '=== BENCH EXECUTABLE ==='
ls -l \"\$BENCH_EXE\"
\"\$BENCH_EXE\" version 2>&1

echo
echo '=== FRONTEND INSTALLED APPS ==='
cd \"\$BENCH\"
\"\$BENCH_EXE\" --site \"\$SITE\" list-apps 2>&1

echo
echo '=== BENCH APPS.TXT ==='
if [ -f \"\$BENCH/sites/apps.txt\" ]; then
    cat \"\$BENCH/sites/apps.txt\"
fi

echo
echo '=== FRONTEND SITE TOP LEVEL ONLY ==='
if [ -d \"\$BENCH/sites/frontend\" ]; then
    find \"\$BENCH/sites/frontend\" -mindepth 1 -maxdepth 1 \
      -printf '%y | %f | %s bytes\n' 2>/dev/null | sort
fi

echo
echo '=== FRONTEND SITE CONFIG FILE METADATA ONLY ==='
for F in \
  \"\$BENCH/sites/frontend/site_config.json\" \
  \"\$BENCH/sites/common_site_config.json\"; do
    if [ -f \"\$F\" ]; then
        stat -c '%n | %s bytes | %a permissions | %U:%G' \"\$F\"
        echo 'CONTENT NOT READ'
    fi
done

" || true

} > "$OUT/07_BENCH_FRONTEND_STRUCTURE.txt" 2>&1

# ============================================================
# 08 - COMPLETE APP DIRECTORY AND SOURCE INVENTORY
# ============================================================

{
section "08 - ALL BENCH APPLICATION DIRECTORIES"

docker exec "$BACKEND" bash -lc "
APPROOT='$BENCH/apps'

echo '=== APP ROOT ==='
ls -lah \"\$APPROOT\"

echo
echo '=== DIRECT APP DIRECTORIES ==='
find \"\$APPROOT\" -mindepth 1 -maxdepth 1 \
  -printf '%y | %f | %l\n' 2>/dev/null | sort

echo
echo '=== APP SIZE SUMMARY ==='
for A in \"\$APPROOT\"/*; do
    [ -e \"\$A\" ] || continue
    du -sh \"\$A\" 2>/dev/null
done

echo
echo '=== COMPLETE APP DIRECTORY TREE (MAX DEPTH 6) ==='

find \"\$APPROOT\" -mindepth 1 -maxdepth 6 \
  \\( -type d \\( \
    -name .git -o \
    -name node_modules -o \
    -name __pycache__ -o \
    -name .venv -o \
    -name venv -o \
    -name env -o \
    -name .cache -o \
    -name .pytest_cache -o \
    -name dist -o \
    -name build \
  \\) -prune \\) -o \
  \\( -type d -o -type l \\) -printf '%y | %p | %l\n' \
  2>/dev/null | sort
"

} > "$OUT/08_APP_DIRECTORY_TREE.txt" 2>&1

{
section "08B - COMPLETE SOURCE FILE INVENTORY"

docker exec "$BACKEND" bash -lc "
APPROOT='$BENCH/apps'

find \"\$APPROOT\" \
  \\( -type d \\( \
    -name .git -o \
    -name node_modules -o \
    -name __pycache__ -o \
    -name .venv -o \
    -name venv -o \
    -name env -o \
    -name .cache -o \
    -name .pytest_cache -o \
    -name dist -o \
    -name build \
  \\) -prune \\) -o \
  \\( -type f \\( \
    -iname '*.py' -o \
    -iname '*.js' -o \
    -iname '*.jsx' -o \
    -iname '*.ts' -o \
    -iname '*.tsx' -o \
    -iname '*.mjs' -o \
    -iname '*.cjs' -o \
    -iname '*.css' -o \
    -iname '*.scss' -o \
    -iname '*.html' -o \
    -iname '*.json' -o \
    -iname '*.jsonc' -o \
    -iname '*.md' -o \
    -iname '*.yaml' -o \
    -iname '*.yml' -o \
    -iname '*.toml' -o \
    -iname '*.xml' -o \
    -iname '*.sql' -o \
    -iname '*.sh' -o \
    -iname '*.jinja' -o \
    -iname '*.jinja2' -o \
    -iname '*.vue' -o \
    -iname '*.svelte' \
  \\) -printf '%p | %s bytes\n' \\) \
  2>/dev/null | sort
"

} > "$OUT/08B_APP_SOURCE_FILES.txt" 2>&1

# ============================================================
# 09 - APP GIT FORENSICS
# ============================================================

{
section "09 - BENCH APP GIT FORENSICS"

docker exec "$BACKEND" bash -lc "
APPROOT='$BENCH/apps'

for A in \"\$APPROOT\"/*; do

    [ -d \"\$A\" ] || continue

    NAME=\$(basename \"\$A\")

    echo
    echo '------------------------------------------------------------'
    echo \"APP: \$NAME\"
    echo '------------------------------------------------------------'

    if ! command -v git >/dev/null 2>&1; then
        echo 'GIT COMMAND UNAVAILABLE'
        continue
    fi

    if ! git -C \"\$A\" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        echo 'NO GIT REPOSITORY METADATA'
        continue
    fi

    echo 'ROOT:'
    git -C \"\$A\" rev-parse --show-toplevel

    echo
    echo 'BRANCH:'
    git -C \"\$A\" branch --show-current

    echo
    echo 'LATEST COMMITS:'
    git -C \"\$A\" log -5 --format='%h | %cs | %s'

    echo
    echo 'STATUS:'
    git -C \"\$A\" status --short --branch

    echo
    echo 'TRACKED FILE COUNT:'
    git -C \"\$A\" ls-files | wc -l

    echo
    echo 'DIFF STAT:'
    git -C \"\$A\" diff --stat HEAD

    echo
    echo 'DIFF FILE NAMES:'
    git -C \"\$A\" diff --name-status HEAD

    echo
    echo 'UNTRACKED FILE NAMES:'
    git -C \"\$A\" ls-files --others --exclude-standard

    echo
    echo 'REMOTE NAMES:'
    git -C \"\$A\" remote

    echo
    echo 'SUBMODULES:'
    git -C \"\$A\" submodule status 2>&1

done
"

} > "$OUT/09_BENCH_APP_GIT_FORENSICS.txt" 2>&1

# ============================================================
# 10 - CUSTOMIZATION / EXTENSION DISCOVERY
# ============================================================

{
section "10 - CUSTOMIZATION AND EXTENSION DISCOVERY"

docker exec "$BACKEND" bash -lc "
APPROOT='$BENCH/apps'

echo '=== IMPORTANT APP FILES ==='

find \"\$APPROOT\" \
  \\( -type d \\( \
    -name .git -o \
    -name node_modules -o \
    -name __pycache__ -o \
    -name .venv -o \
    -name venv -o \
    -name env -o \
    -name dist -o \
    -name build \
  \\) -prune \\) -o \
  \\( -type f \\( \
    -name hooks.py -o \
    -name patches.txt -o \
    -name modules.txt -o \
    -name setup.py -o \
    -name pyproject.toml -o \
    -name package.json -o \
    -name build.json -o \
    -name vite.config.js -o \
    -name webpack.config.js -o \
    -name MANIFEST.in \
  \\) -printf '%p\n' \\) \
  2>/dev/null | sort

echo
echo '=== CUSTOMIZATION PATTERN FILES (PATHS ONLY) ==='

grep -RIlE \
  'override_doctype_class|override_whitelisted_methods|doc_events|scheduler_events|permission_query_conditions|has_permission|doctype_js|doctype_list_js|app_include_js|app_include_css|extend_doctype_class|boot_session|website_route_rules|fixtures' \
  \"\$APPROOT\" \
  --include='hooks.py' \
  --include='*.py' \
  --exclude-dir=.git \
  --exclude-dir=node_modules \
  --exclude-dir=__pycache__ \
  2>/dev/null | sort

echo
echo '=== CUSTOMIZATION DIRECTORY NAMES ==='

find \"\$APPROOT\" \
  \\( -type d \\( \
    -name .git -o \
    -name node_modules -o \
    -name __pycache__ -o \
    -name .venv -o \
    -name venv -o \
    -name env -o \
    -name dist -o \
    -name build \
  \\) -prune \\) -o \
  \\( -type d \\( \
    -name doctype -o \
    -name report -o \
    -name page -o \
    -name workspace -o \
    -name dashboard -o \
    -name fixtures -o \
    -name patches -o \
    -name public -o \
    -name templates -o \
    -name api -o \
    -name integrations \
  \\) -printf '%p\n' \\) \
  2>/dev/null | sort
"

} > "$OUT/10_CUSTOMIZATION_DISCOVERY.txt" 2>&1

# ============================================================
# 11 - COMPOSE AND DEPLOYMENT ARTIFACTS
# ============================================================

{
section "11 - DEPLOYMENT AND COMPOSE FILES"

FILES=(
  /opt/migration/apps/erpnext/docker-compose.yml
  /opt/migration/apps/erpnext/docker-compose.override.yml
  /root/migration-staging/erpnext/docker-compose.yml
  /root/migration-staging/erpnext/docker-compose.override.yml
  /kelompok/erpnext/docker-compose.yml
  /kelompok/erpnext/docker-compose.override.yml
)

for F in "${FILES[@]}"; do

    echo
    echo "FILE: $F"

    if [[ -f "$F" ]]; then
        stat -c '%n | %s bytes | %a permissions | %U:%G | modified=%y' "$F"
        sha256sum "$F"
        echo "CONTENT NOT EXPORTED: may contain environment references."
    else
        echo "NOT FOUND"
    fi

done

echo
echo "=== DEPLOYMENT SCRIPT INVENTORY ==="

for P in \
  /opt/migration/apps/erpnext \
  /root/migration-staging/erpnext \
  /kelompok/erpnext \
  /root/CMP_CHAT2_COMPLETION; do

    [[ -d "$P" ]] || continue

    find "$P" -maxdepth 7 \
      \( -type d \( \
        -name .git -o \
        -name node_modules -o \
        -name __pycache__ -o \
        -name .venv -o \
        -name venv -o \
        -name env \
      \) -prune \) -o \
      \( -type f \( \
        -name '*.sh' -o \
        -name '*.py' -o \
        -name '*.service' -o \
        -name '*.timer' -o \
        -name 'Dockerfile*' \
      \) -printf '%p | %s bytes\n' \) \
      2>/dev/null

done

} > "$OUT/11_DEPLOYMENT_ARTIFACTS.txt" 2>&1

# ============================================================
# 12 - DATABASE CUSTOMIZATION INDEX
# READ ONLY; site frontend explicitly selected.
# Script contents and database transaction data are NOT exported.
# ============================================================

log "Inspecting frontend customization metadata (read-only)."

if docker exec -i -w "$BENCH" "$BACKEND" \
    "$BENCH_EXE" --site "$SITE" console \
    > "$OUT/12_FRONTEND_CUSTOMIZATION_INDEX.txt" 2>&1 <<'PY'
import frappe
import json

print("\n=== CMP FRONTEND DATABASE CUSTOMIZATION INDEX ===")
print("SITE=frontend")
print("MODE=READ_ONLY")
print("SCRIPT_CONTENTS=NOT_EXPORTED")
print("TRANSACTION_DATA=NOT_EXPORTED")

specs = [
    ("Custom Field", [], [
        "dt", "fieldname", "label", "insert_after", "modified"
    ]),
    ("Property Setter", [], [
        "doc_type", "field_name", "property", "modified"
    ]),
    ("Client Script", [], [
        "dt", "enabled", "modified"
    ]),
    ("Server Script", [], [
        "script_type", "reference_doctype", "disabled", "modified"
    ]),
    ("Workflow", [], [
        "document_type", "is_active", "modified"
    ]),
    ("Custom DocPerm", [], [
        "parent", "role", "permlevel", "read", "write",
        "create", "delete", "submit", "cancel", "amend",
        "report", "export", "share", "print", "email",
        "modified"
    ]),
    ("DocType", [("custom", 1)], [
        "module", "custom", "istable", "issingle", "modified"
    ]),
    ("Print Format", [("custom_format", 1)], [
        "doc_type", "custom_format", "disabled", "modified"
    ]),
    ("Report", [], [
        "ref_doctype", "report_type", "is_standard", "disabled",
        "modified"
    ]),
    ("Notification", [], [
        "document_type", "enabled", "event", "modified"
    ]),
    ("Web Form", [], [
        "doc_type", "published", "modified"
    ]),
    ("Dashboard Chart", [], [
        "chart_name", "document_type", "modified"
    ]),
    ("Number Card", [], [
        "label", "document_type", "modified"
    ]),
    ("Workspace", [], [
        "label", "public", "is_hidden", "module", "modified"
    ]),
    ("Role Profile", [], [
        "modified"
    ]),
]

for doctype, wanted_filters, candidates in specs:
    print("\n--------------------------------------------------")
    print("DOCTYPE:", doctype)

    try:
        if not frappe.db.exists("DocType", doctype):
            print("STATUS: DOCTYPE NOT INSTALLED")
            continue

        meta = frappe.get_meta(doctype)
        fields = ["name"] + [
            field for field in candidates if meta.has_field(field)
        ]

        filters = {}
        for field, value in wanted_filters:
            if meta.has_field(field):
                filters[field] = value

        kwargs = {
            "fields": fields,
            "filters": filters,
            "limit_page_length": 500,
        }

        if meta.has_field("modified"):
            kwargs["order_by"] = "modified desc"

        rows = frappe.get_all(doctype, **kwargs)

        print("COUNT:", len(rows))
        print(json.dumps(rows, indent=2, default=str))

    except Exception as exc:
        print("STATUS: INSPECTION ERROR")
        print(type(exc).__name__, str(exc))

print("\n=== END CUSTOMIZATION INDEX ===")
exit()
PY
then
    echo "DATABASE CUSTOMIZATION INDEX: COMMAND COMPLETED" \
      >> "$OUT/12_FRONTEND_CUSTOMIZATION_INDEX.txt"
else
    echo "DATABASE CUSTOMIZATION INDEX: FAILED; inspect log above" \
      >> "$OUT/12_FRONTEND_CUSTOMIZATION_INDEX.txt"
fi

# ============================================================
# 13 - SUMMARY
# ============================================================

{
section "13 - AUDIT SUMMARY"

echo "PROJECT: PT CAKRAWALA MANUFAKTUR PRESISI"
echo "HOST: $(hostname)"
echo "BACKEND: $BACKEND"
echo "SITE: $SITE"
echo "BENCH: $BENCH"
echo "TIMESTAMP: $STAMP"
echo
echo "REPORT DIRECTORY: $OUT"
echo
echo "REPORT FILES:"

find "$OUT" -maxdepth 1 -type f \
  -printf '%f | %s bytes\n' | sort

echo
echo "IMPORTANT SAFETY:"
echo "- No source files modified."
echo "- No database writes."
echo "- No service restart."
echo "- No Docker build/pull."
echo "- No migration."
echo "- Site frontend only."
echo "- client1 not inspected."
echo "- Credentials not exported."
echo
echo "AUDIT IS AN INVENTORY, NOT A SOURCE CODE EXPORT."
echo "Repository selection must follow manual review."

} > "$OUT/13_AUDIT_SUMMARY.txt" 2>&1

# ============================================================
# 14 - CHECKSUMS AND ARCHIVE
# ============================================================

log "Generating report checksums."

(
    cd "$OUT"
    find . -maxdepth 1 -type f ! -name SHA256SUMS.txt \
      -print0 | sort -z | xargs -0 -r sha256sum \
      > SHA256SUMS.txt
    sha256sum -c SHA256SUMS.txt
) > "$OUT/14_CHECKSUM_VERIFICATION.txt" 2>&1

log "Creating audit archive."

tar -czf "$ARCHIVE" -C "$OUT" .

sha256sum "$ARCHIVE" > "$ARCHIVE.sha256"

echo
echo "============================================================"
echo "CMP SOURCE DISCOVERY AUDIT COMPLETED"
echo "============================================================"
echo
echo "REPORT DIRECTORY:"
echo "$OUT"
echo
echo "REPORT ARCHIVE:"
echo "$ARCHIVE"
echo
echo "ARCHIVE CHECKSUM:"
cat "$ARCHIVE.sha256"
echo
echo "ARCHIVE SIZE:"
du -h "$ARCHIVE"
echo
echo "NO ERPNext SOURCE OR DATABASE WAS MODIFIED."
echo "============================================================"
BASH

chmod 700 /root/backups/erpnext-transfers/CMP_SOURCE_DISCOVERY_AUDIT.sh

bash /root/backups/erpnext-transfers/CMP_SOURCE_DISCOVERY_AUDIT.sh
