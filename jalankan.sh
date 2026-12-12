
cat > /root/CMP_GITHUB_UPLOAD_FINAL.sh <<'BASH'
#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

REPO="/root/kelompok2-erpnext"
PKG="/opt/migration/erp-transfer/CMP_ERPNext_FULL_TRANSFER_20261212_023003"
DEST="$REPO/11_RUNTIME_SNAPSHOT"

die() {
    echo "ERROR: $1"
    exit 1
}

echo "=========================================="
echo "CMP ERPNext FINAL GITHUB UPLOAD"
echo "=========================================="

# 1. REPOSITORY VALIDATION

[ -d "$REPO/.git" ] || die "Repository missing"
[ -d "$PKG/02_INSTALLED_APPLICATION_SOURCE/erpnext" ] || die "ERPNext source missing"
[ -d "$PKG/02_INSTALLED_APPLICATION_SOURCE/frappe" ] || die "Frappe source missing"

cd "$REPO"

echo "Repository: $(git remote get-url origin)"
echo "Current branch: $(git branch --show-current)"

[ "$(git branch --show-current)" = "main" ] || die "Wrong branch"

# 2. SYNCHRONIZE WITH GITHUB

echo
echo "=== SYNCHRONIZING GITHUB ==="

git fetch origin
git pull --ff-only origin main

# 3. PRESERVE AND INCLUDE EXISTING AUDIT FILES

echo
echo "=== EXISTING AUDIT FILES ==="

git status --short

# 4. CREATE RUNTIME SNAPSHOT

mkdir -p \
 "$DEST/01_PROJECT_SOURCE" \
 "$DEST/02_INSTALLED_APPLICATION_SOURCE" \
 "$DEST/03_DOCKER_INFRASTRUCTURE" \
 "$DEST/04_DATABASE_BACKUP" \
 "$DEST/05_SITE_FILES_BACKUP" \
 "$DEST/06_HISTORICAL_BACKUPS" \
 "$DEST/07_CONFIG_TEMPLATES" \
 "$DEST/08_INTEGRITY"

# 5. PROJECT SOURCE

echo
echo "=== COPYING PROJECT SOURCE ==="

rsync -a "$PKG/01_PROJECT_SOURCE/" \
 "$DEST/01_PROJECT_SOURCE/"

# 6. INSTALLED FRAPPE AND ERPNEXT

echo
echo "=== COPYING APPLICATION SOURCE ==="

rsync -a \
 --exclude='.git/' \
 --exclude='__pycache__/' \
 --exclude='*.pyc' \
 --exclude='node_modules/' \
 "$PKG/02_INSTALLED_APPLICATION_SOURCE/" \
 "$DEST/02_INSTALLED_APPLICATION_SOURCE/"

# 7. DOCKER CONFIGURATION AND METADATA

echo
echo "=== COPYING DOCKER MATERIALS ==="

rsync -a \
 "$PKG/03_DOCKER_INFRASTRUCTURE/compose/" \
 "$DEST/03_DOCKER_INFRASTRUCTURE/"

for F in runtime_manifest.txt docker_images.txt \
         docker_volumes.txt docker_networks.txt; do
    if [ -f "$PKG/03_DOCKER_INFRASTRUCTURE/$F" ]; then
        cp "$PKG/03_DOCKER_INFRASTRUCTURE/$F" \
           "$DEST/03_DOCKER_INFRASTRUCTURE/"
    fi
done

# Raw docker inspect JSON is intentionally excluded:
# it may contain environment secrets.

# 8. DATABASE

echo
echo "=== COPYING DATABASE BACKUP ==="

rsync -a "$PKG/04_DATABASE_BACKUP/" \
 "$DEST/04_DATABASE_BACKUP/"

# 9. PUBLIC AND PRIVATE FILES

echo
echo "=== COPYING SITE FILES ==="

rsync -a "$PKG/05_SITE_FILES_BACKUP/" \
 "$DEST/05_SITE_FILES_BACKUP/"

# 10. HISTORICAL INVENTORY

rsync -a "$PKG/06_HISTORICAL_BACKUPS/" \
 "$DEST/06_HISTORICAL_BACKUPS/"

# 11. SANITIZED CONFIGURATION TEMPLATES

echo
echo "=== COPYING CONFIGURATION TEMPLATES ==="

rsync -a "$PKG/07_PRIVATE_CONFIGURATION/" \
 "$DEST/07_CONFIG_TEMPLATES/" \
 --include='*.example' --exclude='*'

# Generate safe templates from private configs.
python3 - "$PKG/07_PRIVATE_CONFIGURATION" \
 "$DEST/07_CONFIG_TEMPLATES" <<'PY'
import json, os, sys

src, dst = sys.argv[1:3]

sensitive = (
    "password", "secret", "token", "api_key",
    "encryption_key", "private_key", "access_key"
)

def clean(value):
    if isinstance(value, dict):
        return {
            k: (
                "REPLACE_WITH_SECRET"
                if any(x in k.lower() for x in sensitive)
                else clean(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value

for name in ("site_config.json", "common_site_config.json"):
    path = os.path.join(src, name)
    if not os.path.isfile(path):
        continue

    with open(path) as f:
        data = json.load(f)

    with open(os.path.join(dst, name + ".example"), "w") as f:
        json.dump(clean(data), f, indent=2)
        f.write("\n")

    print("Template created:", name + ".example")
PY

# 12. TRANSFER DOCUMENTATION

cat > "$DEST/TRANSFER_README.txt" <<'EOF'
CMP ERPNext Runtime Snapshot

Primary site: frontend
Excluded site: client1

Contents:
01 Project source
02 Installed Frappe and ERPNext source
03 Docker infrastructure
04 Database backup
05 Public and private site files
06 Historical backup inventory
07 Sanitized configuration templates
08 Integrity evidence

Database and site files are sensitive business data.
Private credentials must not be committed.

This package is a runtime snapshot, not a verified restore.
EOF

# 13. FINAL INVENTORY AND CHECKSUM

echo
echo "=== GENERATING INVENTORY ==="

find "$DEST" -type f \
 ! -path '*/08_INTEGRITY/SHA256SUMS.txt' \
 ! -path '*/08_INTEGRITY/FILE_INVENTORY.tsv' \
 -printf '%P\t%s bytes\n' | sort \
 > "$DEST/08_INTEGRITY/FILE_INVENTORY.tsv"

(
 cd "$DEST"
 find . -type f \
  ! -path './08_INTEGRITY/SHA256SUMS.txt' \
  -print0 | sort -z | xargs -0 sha256sum
) > "$DEST/08_INTEGRITY/SHA256SUMS.txt"

# 14. CHECK FILE SIZE

echo
echo "=== CHECKING LARGE FILES ==="

find . -type f -size +90M -printf '%p (%s bytes)\n' \
 | tee /tmp/cmp_large_files.txt

[ ! -s /tmp/cmp_large_files.txt ] \
 || die "Files exceed 90 MB. Upload stopped."

# 15. STAGE ALL ERPNext MATERIALS

echo
echo "=== STAGING ALL CHANGES ==="

git add -A
git diff --cached --check

echo
echo "=== UPLOAD SUMMARY ==="

git diff --cached --stat

# 16. COMMIT

if ! git diff --cached --quiet; then
    git commit -m "Add complete CMP ERPNext runtime and data snapshot"
else
    echo "No new changes to commit."
fi

# 17. PUSH

echo
echo "=== PUSHING TO GITHUB MAIN ==="

git push origin main

# 18. VERIFY

echo
echo "=========================================="
echo "FINAL GITHUB VERIFICATION"
echo "=========================================="

git fetch origin

LOCAL="$(git rev-parse HEAD)"
REMOTE="$(git rev-parse origin/main)"

echo "LOCAL : $LOCAL"
echo "REMOTE: $REMOTE"

[ "$LOCAL" = "$REMOTE" ] || die "GitHub synchronization failed"

git status -sb

echo
echo "LATEST COMMIT:"
git log -1 --oneline

echo
echo "RUNTIME SNAPSHOT SIZE:"
du -sh "$DEST"

echo
echo "RUNTIME SNAPSHOT FILE COUNT:"
find "$DEST" -type f | wc -l

echo
echo "GITHUB UPLOAD SUCCESSFUL"
BASH

chmod 700 /root/CMP_GITHUB_UPLOAD_FINAL.sh
bash /root/CMP_GITHUB_UPLOAD_FINAL.sh
