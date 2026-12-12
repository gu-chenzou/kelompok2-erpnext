#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

REPO="/root/kelompok2-erpnext"
BACKEND="erpnext-backend-1"
DB="erpnext-db-1"
FRONTEND="erpnext-frontend-1"
SITE="frontend"

TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$REPO/10_AUDIT_EVIDENCE/CMP_DEEP_MAPPING_$TS"

mkdir -p "$OUT"

echo "=========================================="
echo "CMP ERPNext DEEP MAPPING - READ ONLY"
echo "=========================================="
echo "Host     : $(hostname)"
echo "Site     : $SITE"
echo "Output   : $OUT"
echo

# --------------------------------------------------
# 1. PRE-FLIGHT
# --------------------------------------------------

for c in "$BACKEND" "$DB" "$FRONTEND"; do
    if ! docker inspect "$c" >/dev/null 2>&1; then
        echo "ERROR: Container $c tidak ditemukan."
        exit 1
    fi

    STATE="$(docker inspect -f '{{.State.Status}}' "$c")"

    if [[ "$STATE" != "running" ]]; then
        echo "ERROR: Container $c tidak running: $STATE"
        exit 1
    fi
done

docker exec "$BACKEND" test -f \
  "/home/frappe/frappe-bench/sites/frontend/site_config.json"

# --------------------------------------------------
# 2. RUNTIME AND VOLUME MAPPING
# --------------------------------------------------

{
    echo "CMP ERPNext Runtime Mapping"
    echo "Generated: $(date -Is)"
    echo

    for c in "$BACKEND" "$DB" "$FRONTEND"; do
        docker inspect --format \
        'Container={{.Name}}
Image={{.Config.Image}}
State={{.State.Status}}
{{range .Mounts}}Mount={{.Name}} -> {{.Destination}}
{{end}}' "$c"
        echo "------------------------------------"
    done
} > "$OUT/DOCKER_RUNTIME.txt"

docker volume inspect \
  erpnext_db-data \
  erpnext_sites \
  erpnext_logs \
  > "$OUT/DOCKER_VOLUME_METADATA.json"

# --------------------------------------------------
# 3. INSTALLED ERPNext VERSIONS
# --------------------------------------------------

docker exec "$BACKEND" bash -lc \
  'cd /home/frappe/frappe-bench && bench version' \
  > "$OUT/ERPNext_VERSIONS.txt" 2>&1 || {
    echo "bench version command failed; inspect separately." \
      > "$OUT/ERPNext_VERSIONS_ERROR.txt"
  }

# --------------------------------------------------
# 4. FRONTEND SITE CONFIGURATION AND FILE INVENTORY
# --------------------------------------------------

docker exec -i "$BACKEND" bash -lc \
  'cd /home/frappe/frappe-bench && ./env/bin/python -' \
  > "$OUT/SITE_METADATA.json" <<'PY'
import json
import os
import stat
from pathlib import Path
from collections import defaultdict

site = Path("/home/frappe/frappe-bench/sites/frontend")

if not site.is_dir():
    raise RuntimeError("Authorized site frontend not found")

config_path = site / "site_config.json"
if not config_path.is_file():
    raise RuntimeError("frontend site_config.json not found")

config = json.loads(config_path.read_text())

# Strict allowlist. Never print passwords or encryption keys.
safe_config = {
    "site": "frontend",
    "db_name": config.get("db_name"),
    "db_type": config.get("db_type"),
    "db_host": config.get("db_host"),
    "db_port": config.get("db_port"),
    "host_name": config.get("host_name"),
    "has_db_password": bool(config.get("db_password")),
    "has_encryption_key": bool(config.get("encryption_key")),
}

apps_file = site.parent / "apps.txt"
installed_apps = []

if apps_file.is_file():
    installed_apps = [
        line.strip()
        for line in apps_file.read_text().splitlines()
        if line.strip()
    ]

targets = [
    "public/files",
    "private/files",
    "private/backups",
]

summary = defaultdict(lambda: {
    "file_count": 0,
    "total_bytes": 0
})

totals = {
    "file_count": 0,
    "total_bytes": 0
}

for rel in targets:
    base = site / rel

    if not base.is_dir():
        continue

    for root, dirs, files in os.walk(base, followlinks=False):
        dirs[:] = [
            d for d in dirs
            if not (Path(root) / d).is_symlink()
        ]

        for filename in files:
            path = Path(root) / filename

            try:
                st = path.lstat()
                if not stat.S_ISREG(st.st_mode):
                    continue

                ext = path.suffix.lower() or "[no-extension]"
                key = f"{rel}|{ext}"

                summary[key]["file_count"] += 1
                summary[key]["total_bytes"] += st.st_size

                totals["file_count"] += 1
                totals["total_bytes"] += st.st_size

            except (OSError, PermissionError):
                continue

result = {
    "site": "frontend",
    "site_directory": str(site),
    "sanitized_site_configuration": safe_config,
    "installed_apps": installed_apps,
    "file_inventory": {
        "scope": targets,
        "individual_filenames_recorded": False,
        "totals": totals,
        "by_directory_and_extension": [
            {
                "directory_extension": key,
                **value
            }
            for key, value in sorted(summary.items())
        ]
    }
}

print(json.dumps(result, indent=2, ensure_ascii=False))
PY

# --------------------------------------------------
# 5. DATABASE DISCOVERY
# --------------------------------------------------

docker exec -i "$BACKEND" bash -lc \
  'cd /home/frappe/frappe-bench && ./env/bin/python -' \
  > "$OUT/DATABASE_DISCOVERY.json" <<'PY'
import json
import frappe

frappe.init(site="frontend", sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()

connected = True

try:
    # Enforce read-only transaction for this connection.
    frappe.db.sql("START TRANSACTION READ ONLY")

    db_name = frappe.db.sql(
        "SELECT DATABASE()", as_list=True
    )[0][0]

    tables = frappe.db.sql("""
        SELECT
            TABLE_NAME,
            ENGINE,
            TABLE_ROWS,
            DATA_LENGTH,
            INDEX_LENGTH,
            DATA_FREE
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
        ORDER BY TABLE_NAME
    """, as_dict=True)

    table_names = {
        row["TABLE_NAME"] for row in tables
    }

    columns_cache = {}

    def get_columns(table):
        if table not in columns_cache:
            rows = frappe.db.sql("""
                SELECT COLUMN_NAME
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = %s
            """, (table,), as_dict=True)

            columns_cache[table] = {
                r["COLUMN_NAME"] for r in rows
            }

        return columns_cache[table]

    # Exact counts for important business DocTypes.
    # High-volume ledger tables remain estimated
    # through information_schema in this first pass.

    doctypes = [
        "Company",
        "Account",
        "Cost Center",
        "Fiscal Year",
        "Item",
        "Item Group",
        "UOM",
        "Brand",
        "Customer",
        "Customer Group",
        "Supplier",
        "Supplier Group",
        "Warehouse",
        "Price List",
        "Item Price",
        "Territory",
        "Address",
        "Contact",
        "Employee",
        "Department",
        "Workstation",
        "Operation",
        "Routing",
        "BOM",
        "BOM Item",
        "Material Request",
        "Request for Quotation",
        "Supplier Quotation",
        "Purchase Order",
        "Purchase Receipt",
        "Purchase Invoice",
        "Quotation",
        "Sales Order",
        "Delivery Note",
        "Sales Invoice",
        "Payment Entry",
        "Journal Entry",
        "Stock Entry",
        "Work Order",
        "Job Card",
        "Quality Inspection",
        "Batch",
        "Serial No",
        "Stock Reconciliation",
        "File",
        "Workflow",
        "Workflow Action",
        "User",
        "Role",
    ]

    exact_counts = []

    for doctype in doctypes:
        table = "tab" + doctype

        if table not in table_names:
            exact_counts.append({
                "doctype": doctype,
                "exists": False
            })
            continue

        columns = get_columns(table)

        count = frappe.db.sql(
            f"SELECT COUNT(*) FROM `{table}`",
            as_list=True
        )[0][0]

        status_counts = {}

        if "docstatus" in columns:
            rows = frappe.db.sql(
                f"""
                SELECT docstatus, COUNT(*) AS total
                FROM `{table}`
                GROUP BY docstatus
                ORDER BY docstatus
                """,
                as_dict=True
            )

            status_counts = {
                str(row["docstatus"]): int(row["total"])
                for row in rows
            }

        date_field = next(
            (
                field for field in [
                    "posting_date",
                    "transaction_date",
                    "creation"
                ]
                if field in columns
            ),
            None
        )

        date_range = None

        if date_field:
            result = frappe.db.sql(
                f"""
                SELECT
                    MIN(`{date_field}`) AS first_date,
                    MAX(`{date_field}`) AS last_date
                FROM `{table}`
                """,
                as_dict=True
            )[0]

            date_range = {
                "field": date_field,
                "first": str(result["first_date"])
                    if result["first_date"] else None,
                "last": str(result["last_date"])
                    if result["last_date"] else None
            }

        exact_counts.append({
            "doctype": doctype,
            "exists": True,
            "exact_record_count": int(count),
            "docstatus_counts": status_counts,
            "date_range": date_range
        })

    # Company master data: limited non-sensitive fields.
    companies = []

    if "tabCompany" in table_names:
        cols = get_columns("tabCompany")

        wanted = [
            "name",
            "abbr",
            "default_currency",
            "country"
        ]

        selected = [c for c in wanted if c in cols]

        if selected:
            field_sql = ", ".join(
                f"`{field}`" for field in selected
            )

            companies = frappe.db.sql(
                f"SELECT {field_sql} FROM `tabCompany` ORDER BY `name`",
                as_dict=True
            )

    # Attachment relationship summary.
    # Do not export filenames or attached document names.

    file_relationships = []

    if "tabFile" in table_names:
        cols = get_columns("tabFile")

        if {
            "is_private",
            "attached_to_doctype"
        }.issubset(cols):

            file_relationships = frappe.db.sql("""
                SELECT
                    COALESCE(is_private, 0) AS is_private,
                    COALESCE(attached_to_doctype, '(unattached)')
                        AS attached_to_doctype,
                    COUNT(*) AS total
                FROM `tabFile`
                GROUP BY is_private, attached_to_doctype
                ORDER BY attached_to_doctype, is_private
            """, as_dict=True)

    total_data = sum(
        int(row["DATA_LENGTH"] or 0)
        for row in tables
    )

    total_index = sum(
        int(row["INDEX_LENGTH"] or 0)
        for row in tables
    )

    total_estimated_rows = sum(
        int(row["TABLE_ROWS"] or 0)
        for row in tables
    )

    payload = {
        "scope": {
            "site": "frontend",
            "database": db_name,
            "read_only_transaction": True,
            "client1_inspected": False
        },
        "summary": {
            "table_count": len(tables),
            "estimated_total_rows": total_estimated_rows,
            "data_bytes": total_data,
            "index_bytes": total_index,
            "total_bytes": total_data + total_index,
            "row_estimates_note":
                "information_schema TABLE_ROWS is approximate "
                "for InnoDB tables."
        },
        "tables": tables,
        "business_doctype_exact_counts": exact_counts,
        "companies": companies,
        "file_attachment_relationships": file_relationships
    }

    print(json.dumps(
        payload,
        indent=2,
        ensure_ascii=False,
        default=str
    ))

finally:
    if connected:
        try:
            frappe.db.sql("ROLLBACK")
        except Exception:
            pass

        frappe.destroy()
PY

# --------------------------------------------------
# 6. SITE BACKUP INVENTORY
# --------------------------------------------------

docker exec "$BACKEND" bash -lc '
P="/home/frappe/frappe-bench/sites/frontend/private/backups"
if [ -d "$P" ]; then
    find "$P" -type f \
      -printf "%p\t%s\t%TY-%Tm-%Td %TH:%TM:%TS\n"
fi
' > "$OUT/SITE_BACKUP_INVENTORY.tsv"

# --------------------------------------------------
# 7. HISTORICAL ERPNext BACKUP INVENTORY
# --------------------------------------------------

{
    for d in \
      /root/backups/erpnext-transfers \
      /root/backups/cmp-uat-v2 \
      /root/backups/cmp-uat-v2_3 \
      /root/backups/cmp-uat-v2_4 \
      /root/migration-audit/erpnext/frontend
    do
        if [[ -d "$d" ]]; then
            echo "# DIRECTORY: $d"

            find "$d" -xdev -type f \
              -printf "%p\t%s\t%TY-%Tm-%Td %TH:%TM:%TS\n"
        fi
    done
} > "$OUT/HISTORICAL_BACKUP_INVENTORY.tsv"

# --------------------------------------------------
# 8. CONVERT JSON OUTPUT TO CSV
# --------------------------------------------------

python3 - "$OUT" <<'PY'
import csv
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])

def write_csv(name, fields, rows):
    with (out / name).open(
        "w", newline="", encoding="utf-8"
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=fields, extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(rows)

db = json.loads(
    (out / "DATABASE_DISCOVERY.json").read_text()
)

write_csv(
    "DATABASE_TABLES.csv",
    [
        "TABLE_NAME", "ENGINE", "TABLE_ROWS",
        "DATA_LENGTH", "INDEX_LENGTH", "DATA_FREE"
    ],
    db.get("tables", [])
)

write_csv(
    "BUSINESS_DOCTYPE_COUNTS.csv",
    [
        "doctype", "exists", "exact_record_count",
        "docstatus_counts", "date_range"
    ],
    [
        {
            **row,
            "docstatus_counts": json.dumps(
                row.get("docstatus_counts", {}),
                ensure_ascii=False
            ),
            "date_range": json.dumps(
                row.get("date_range"),
                ensure_ascii=False
            )
        }
        for row in db.get("business_doctype_exact_counts", [])
    ]
)

write_csv(
    "COMPANY_MASTER.csv",
    ["name", "abbr", "default_currency", "country"],
    db.get("companies", [])
)

write_csv(
    "FILE_ATTACHMENTS_BY_DOCTYPE.csv",
    [
        "is_private",
        "attached_to_doctype",
        "total"
    ],
    db.get("file_attachment_relationships", [])
)

site = json.loads(
    (out / "SITE_METADATA.json").read_text()
)

write_csv(
    "SITE_FILE_SUMMARY.csv",
    [
        "directory_extension",
        "file_count",
        "total_bytes"
    ],
    site["file_inventory"]["by_directory_and_extension"]
)
PY

# --------------------------------------------------
# 9. AUDIT README AND CHECKSUMS
# --------------------------------------------------

cat > "$OUT/README.txt" <<EOF
CMP ERPNext Deep Mapping
Generated: $(date -Is)

Target site: frontend
Backend: $BACKEND
Database container: $DB
Frontend: $FRONTEND

Mode: READ ONLY

No database records were exported.
No attachments were copied.
No credentials were exported.
No database or site configuration secrets were printed.
No client1 site contents were inspected.
No Git commit or push was performed.

Database row counts:
- Exact for selected business DocTypes.
- Approximate for general InnoDB table statistics.

File inventory:
- Aggregate by directory and extension.
- Individual attachment filenames were not exported.

This report is discovery evidence, not a full snapshot.
EOF

(
    cd "$OUT"
    find . -maxdepth 1 -type f \
      ! -name "SHA256SUMS.txt" \
      -print0 |
      sort -z |
      xargs -0 sha256sum
) > "$OUT/SHA256SUMS.txt"

# --------------------------------------------------
# 10. FINAL SUMMARY
# --------------------------------------------------

echo
echo "=========================================="
echo "DEEP MAPPING COMPLETED"
echo "=========================================="

echo "Output directory:"
echo "$OUT"

echo
echo "Generated files:"
find "$OUT" -maxdepth 1 -type f \
  -printf '%f | %s bytes\n' | sort

echo
echo "Output size:"
du -sh "$OUT"

echo
echo "Git status:"
cd "$REPO"
git status --short

echo
echo "IMPORTANT:"
echo "No automatic git add, commit, or push."
echo "Review all reports before the next stage."
