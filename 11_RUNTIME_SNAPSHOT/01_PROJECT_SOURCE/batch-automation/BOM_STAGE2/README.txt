PT Cakrawala Manufaktur Presisi — Stage 2 FG BOM Link Preflight

This package is READ-ONLY.
It does not create, amend, cancel, submit, or update ERPNext documents.

Inputs:
- CMP_FG_BOM_Manifest.json: 80 FG BOM definitions from workbook sheet IMPOR - BOM FG.
- 7 new child BOM IDs plus existing SA-PLC BOM ID.
- Explicit M04 override: FG-PLC-001 RM-WIRE quantity 2.5, from FORM - Revisi M04.

Important implementation adjustment:
Workbook uses Do Not Explode=1 for subassembly rows while also instructing the operator to select a child BOM No.
ERPNext v16 source behavior in BOM.set_bom_material_details() clears BOM Item.bom_no when do_not_explode=1.
Production Plan's get_sub_assembly_items() requires BOM Item.bom_no to identify and create subassembly work orders.
Therefore this implementation uses:
- BOM Item.bom_no = exact submitted child BOM
- BOM Item.do_not_explode = 0
- BOM.set_rate_of_sub_assembly_item_based_on_bom = 1
This is an explicit implementation adaptation, not a silent workbook alteration.

The preflight checks current active default FG BOMs, component/operation rows, linked child BOMs, rates, warehouse, and existing Work Order references.
It only prints a proposed action: create a new BOM version, preserving all old BOM documents and their Work Order references.
No actual FG BOM changes occur in this stage.

Run via Cloudflare transfer, then:
docker cp 02_FG_BOM_Link_Preflight.py erpnext-backend-1:/tmp/
docker cp CMP_FG_BOM_Manifest.json erpnext-backend-1:/tmp/
bench --site frontend console
exec(compile(open('/tmp/02_FG_BOM_Link_Preflight.py').read(), '02_FG_BOM_Link_Preflight.py', 'exec'), globals(), globals())
exit()

Output: /tmp/CMP_FG_BOM_Preflight.json
