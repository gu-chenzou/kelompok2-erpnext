
cat > /tmp/fg_zero_rate_diagnostic.py <<'PY'
import frappe, json
from collections import Counter, defaultdict
from frappe.utils import flt

PROBE = "/tmp/CMP_FG_Cost_Probe.json"
MANIFEST = "/tmp/CMP_FG_BOM_Manifest.json"
OUTPUT = "/tmp/CMP_FG_Zero_Rate_Diagnostic.json"

for p in [PROBE, MANIFEST]:
    import os
    if not os.path.isfile(p):
        raise Exception("INPUT FILE MISSING: " + p)

probe = json.load(open(PROBE))
manifest = json.load(open(MANIFEST))

fg_map = {}
for g in manifest["finished_goods"]:
    fg = g["header"]["Item to Manufacture"]
    fg_map[fg] = {x["item_code"]:x for x in g["components"]}

zeros = [x for x in probe if x.get("result") == "ZERO RATE"]
codes = sorted(set(x["component"] for x in zeros))

items = frappe.get_all(
    "Item",
    filters={"name":["in",codes]},
    fields=["name","item_group","stock_uom","is_stock_item","disabled"],
    limit_page_length=0
)
item_map = {x.name:x for x in items}

prices = frappe.get_all(
    "Item Price",
    filters={"item_code":["in",codes],"price_list":"CMP Buying"},
    fields=["name","item_code","uom","price_list_rate",
            "valid_from","valid_upto","buying"],
    limit_page_length=0
)

price_map = defaultdict(list)
for p in prices:
    price_map[p.item_code].append(p)

details = []
summary = Counter()

for x in zeros:
    fg = x["fg"]
    code = x["component"]
    expected = fg_map.get(fg,{}).get(code,{})
    item = item_map.get(code)

    entry = {
        "fg":fg,
        "component":code,
        "expected_rate":flt(expected.get("rate")),
        "expected_qty":flt(expected.get("qty")),
        "expected_uom":expected.get("uom"),
        "source_warehouse":expected.get("source_warehouse"),
        "item_master":{
            "item_group":item.item_group,
            "stock_uom":item.stock_uom,
            "is_stock_item":item.is_stock_item,
            "disabled":item.disabled
        } if item else None,
        "buying_prices":[
            {
                "name":p.name,
                "uom":p.uom,
                "rate":flt(p.price_list_rate),
                "valid_from":str(p.valid_from) if p.valid_from else None,
                "valid_upto":str(p.valid_upto) if p.valid_upto else None,
                "buying":p.buying
            }
            for p in price_map.get(code,[])
        ]
    }

    details.append(entry)
    summary[code] += 1

result = {
    "site":frappe.local.site,
    "zero_rate_count":len(details),
    "unique_items":len(codes),
    "summary":dict(summary),
    "details":details
}

with open(OUTPUT,"w") as f:
    json.dump(result,f,indent=2,default=str)

print("DIAGNOSTIC SUCCESS")
print("ZERO RATE:",len(details))
print("UNIQUE ITEMS:",len(codes))
print("OUTPUT:",OUTPUT)
print("SIZE:",__import__("os").path.getsize(OUTPUT))
print("READ ONLY")
PY

docker cp /tmp/fg_zero_rate_diagnostic.py \
erpnext-backend-1:/tmp/fg_zero_rate_diagnostic.py

docker exec -i erpnext-backend-1 bash -lc \
'cd /home/frappe/frappe-bench && bench --site frontend console' <<'PY'
_ns = {}
_src = open('/tmp/fg_zero_rate_diagnostic.py').read()
exec(compile(_src,'fg_zero_rate_diagnostic.py','exec'),_ns,_ns)
exit()
PY
