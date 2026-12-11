
cat > /tmp/erpnext_batch_supplement.py <<'PY'
import frappe, json
from frappe.utils import now_datetime

C = "PT Cakrawala Manufaktur Presisi"

def extract(dt, headers, tables=None, filters=None):
    out = []
    meta = frappe.get_meta(dt)
    valid = set(meta.get_valid_columns())

    names = frappe.get_all(
        dt,
        filters=filters or {},
        fields=["name"],
        limit_page_length=0
    )

    for n in names:
        d = frappe.get_doc(dt, n["name"])
        h = {k:d.get(k) for k in headers if k in valid}
        h["name"] = d.name
        h["docstatus"] = d.docstatus

        result = {"header":h,"tables":{}}

        for tf, fields in (tables or {}).items():
            if not meta.has_field(tf):
                continue

            result["tables"][tf] = [
                {k:x.get(k) for k in fields if k in x.as_dict()}
                for x in (d.get(tf) or [])
            ]

        out.append(result)

    return out

R = {
    "generated":str(now_datetime()),
    "site":frappe.local.site,
    "company":C,
    "read_only":True
}

R["sales_orders"] = extract(
    "Sales Order",
    ["customer","po_no","po_date","transaction_date",
     "delivery_date","status","per_delivered","per_billed"],
    {"items":["item_code","qty","rate","amount","warehouse",
              "bom_no","delivered_qty","billed_amt"]},
    {"company":C}
)

R["purchase_orders"] = extract(
    "Purchase Order",
    ["supplier","order_confirmation_no","transaction_date",
     "schedule_date","status","per_received","per_billed"],
    {"items":["item_code","qty","rate","amount","warehouse",
              "schedule_date","received_qty","billed_amt"]},
    {"company":C}
)

R["stock_entries"] = extract(
    "Stock Entry",
    ["purpose","stock_entry_type","work_order","production_order",
     "posting_date","from_warehouse","to_warehouse"],
    {"items":["item_code","qty","s_warehouse","t_warehouse",
              "basic_rate","amount","work_order","bom_no",
              "serial_no","batch_no"]},
    {"company":C}
)

R["production_plans"] = extract(
    "Production Plan",
    ["status","posting_date","total_planned_qty"],
    {
      "sales_orders":["sales_order"],
      "po_items":["item_code","sales_order","sales_order_item",
                  "bom_no","planned_qty","pending_qty"],
      "sub_assembly_items":["item_code","bom_no","qty",
                            "required_qty","warehouse"],
      "mr_items":["item_code","qty","warehouse"]
    },
    {"company":C}
)

R["material_requests"] = extract(
    "Material Request",
    ["material_request_type","transaction_date","schedule_date","status"],
    {"items":["item_code","qty","warehouse","sales_order",
              "sales_order_item","bom_no"]},
    {"company":C}
)

R["delivery_notes"] = extract(
    "Delivery Note",
    ["customer","posting_date","status","per_billed"],
    {"items":["item_code","qty","warehouse","against_sales_order",
              "so_detail","quality_inspection","billed_amt"]},
    {"company":C}
)

R["sales_invoices"] = extract(
    "Sales Invoice",
    ["customer","posting_date","status","grand_total",
     "outstanding_amount","debit_to"],
    {"items":["item_code","qty","rate","sales_order",
              "delivery_note","dn_detail","warehouse"]},
    {"company":C}
)

R["bins"] = frappe.get_all(
    "Bin",
    fields=["item_code","warehouse","actual_qty",
            "reserved_qty","ordered_qty","projected_qty",
            "valuation_rate"],
    limit_page_length=0
)

R["stock_ledger"] = frappe.get_all(
    "Stock Ledger Entry",
    filters={"company":C,"is_cancelled":0},
    fields=["item_code","warehouse","posting_date","posting_time",
            "voucher_type","voucher_no","actual_qty",
            "qty_after_transaction","stock_value_difference"],
    order_by="posting_date asc, posting_time asc",
    limit_page_length=0
)

path="/tmp/ERPNext_Batch_Supplement.json"

with open(path,"w",encoding="utf-8") as f:
    json.dump(R,f,ensure_ascii=False,indent=2,default=str)

print("SUPPLEMENT AUDIT COMPLETE")
print("SO:",len(R["sales_orders"]))
print("PO:",len(R["purchase_orders"]))
print("Stock Entries:",len(R["stock_entries"]))
print("Production Plans:",len(R["production_plans"]))
print("Stock Ledger:",len(R["stock_ledger"]))
print("OUTPUT:",path)
print("READ ONLY - NO TRANSACTIONS MODIFIED")
PY

docker cp /tmp/erpnext_batch_supplement.py \
erpnext-backend-1:/tmp/erpnext_batch_supplement.py

docker exec -i erpnext-backend-1 bash -lc \
'cd /home/frappe/frappe-bench && bench --site frontend console' <<'PY'
_ns = {}
_source = open('/tmp/erpnext_batch_supplement.py').read()
exec(compile(_source, '/tmp/erpnext_batch_supplement.py', 'exec'), _ns, _ns)
exit()
PY

docker cp erpnext-backend-1:/tmp/ERPNext_Batch_Supplement.json \
/kelompok/erpnext/ERPNext_Batch_Supplement.json

tar -czf /root/backups/erpnext-transfers/ERPNext_Batch_Supplement.tar.gz \
-C /kelompok/erpnext ERPNext_Batch_Supplement.json

ls -lh /root/backups/erpnext-transfers/ERPNext_Batch_Supplement.tar.gz
