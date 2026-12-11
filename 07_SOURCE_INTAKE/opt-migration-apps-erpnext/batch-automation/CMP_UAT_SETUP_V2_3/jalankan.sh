
BACKEND=$(docker ps --filter "name=erpnext-backend" --format '{{.Names}}' | head -n1)

docker exec -i "$BACKEND" bash -lc \
'cd /home/frappe/frappe-bench && bench --site frontend console' <<'PY'

import frappe, json

company = "PT Cakrawala Manufaktur Presisi"

def show(title, data):
    print("\n========== " + title + " ==========")
    print(json.dumps(data, indent=2, default=str))

# Workflow field
meta = frappe.get_meta("CMP UAT BOM Change Request")
f = meta.get_field("workflow_state")

show("WORKFLOW FIELD", {
    "exists": bool(f),
    "fieldtype": f.fieldtype if f else None
})

# Stock Reconciliation - header
headers = frappe.get_all(
    "Stock Reconciliation",
    filters={"company": company},
    fields=[
        "name", "docstatus", "company",
        "purpose", "posting_date",
        "posting_time", "set_warehouse"
    ],
    limit_page_length=100
)

# Stock Reconciliation - child records
records = []

for h in headers:
    doc = frappe.get_doc("Stock Reconciliation", h.name)
    rows = []

    for r in doc.get("items") or []:
        rows.append({
            "item_code": r.get("item_code"),
            "warehouse": r.get("warehouse"),
            "qty": r.get("qty"),
            "valuation_rate": r.get("valuation_rate"),
            "current_qty": r.get("current_qty")
        })

    records.append({
        "header": h,
        "items": rows
    })

show("STOCK RECONCILIATION", records)

# Existing UAT items
show("UAT ITEMS", frappe.get_all(
    "Item",
    filters={"name": ["like", "%-UAT"]},
    fields=["name", "item_code", "default_bom"],
    limit_page_length=100
))

# Existing UAT BOM
show("UAT BOMS", frappe.get_all(
    "BOM",
    filters={"custom_cmp_uat": 1},
    fields=["name", "item", "is_active", "is_default", "docstatus"],
    limit_page_length=100
))

print("\nFINAL READ ONLY CHECK COMPLETE")
print("NO DATABASE MODIFICATIONS")

exit()
PY
