# CMP Stage 2 Repair Package — controlled execution

## Scope
- ERPNext site: `frontend` only
- Company: `PT Cakrawala Manufaktur Presisi` (`PCMP`)
- Default backend container: `erpnext-backend-1`
- Does not issue commands to `client1`.
- Uses Frappe ORM `doc.save()` and normal validation. No SQL writes, no validation bypass.

## What this package changes
Only three empty, dedicated UAT quarantine warehouses:
- `CMP UAT ECP Karantina - PCMP`
- `CMP UAT HMI Karantina - PCMP`
- `CMP UAT PLC Karantina - PCMP`

Set `is_rejected_warehouse` from `0` to `1`, but only if runtime preflight confirms:
1. exact site and company;
2. Warehouse metadata contains required fields;
3. each target is a leaf warehouse;
4. each target has zero Stock Ledger Entry rows and zero Bin rows.

The production/shared `CMP Karantina - PCMP` is deliberately excluded because it has Stock Ledger and Bin history.

## Run
Upload/extract this directory to the VPS, then:

```bash
bash installer.sh --dry-run
bash installer.sh --apply
```

`--apply` requires the explicit phrase `APPLY-FRONTEND-PCMP`. The installer defaults to dry-run. If live state differs from extraction, it stops.

## Backup and rollback
On apply, a JSON backup and after-state file are created under:
`sites/frontend/private/files/cmp_stage2_backups/`

Copy the backup JSON from the container to a safe host location before rollback. Then run:
```bash
bash rollback.sh /absolute/path/to/warehouse_quarantine_before_YYYYMMDD_HHMMSS.json
```
Rollback requires `ROLLBACK-FRONTEND-PCMP` and restores only the `is_rejected_warehouse` field, with fail-closed identity and drift checks.

## Important HOLD items
- Maker–Checker: the only active Workflow references `CMP UAT BOM Change Request`, but extraction reports that DocType missing. This package does not fabricate the DocType or rewire the Workflow. Install/verify the custom DocType and field metadata first, then design maker-checker on actual supported DocTypes.
- QC runtime gate: templates and submitted inspections exist, but the purchase-receipt and delivery/stock-entry gating paths must be tested in the live UI.
- Company defaults, accounts, BOM, item prices, UOM, operations, workstations and BOM costing are already reconciled in the extraction; they are not rewritten.
- 132 submitted Purchase Orders have no Purchase Receipt or Purchase Invoice in the extracted site. Historical transactions are preserved.

## Costing finding
`BOM-SA-ECP-001` currently has:
- RM-PCB-ECP: 1 × Rp820.000 = Rp820.000
- RM-TERM: 2 × Rp4.000 = Rp8.000
- Raw material = Rp828.000
- OP-PREP-A: 6 min × Rp60.000/hour = Rp6.000
- OP-SUB-A: 12 min × Rp90.000/hour = Rp18.000
- Operating = Rp24.000
- Total = Rp852.000

Rp32.000 is exactly Rp8.000 terminal + Rp24.000 operation; the Rp820.000 PCB line is omitted in that calculation. Live `Item Price` contains `RM-PCB-ECP` on `CMP Buying` at Rp820.000. The separate `CMP UAT Buying` price row belongs to `RM-PCB-ECP-UAT`, not `RM-PCB-ECP`. Do not alter expected cost or current BOM to force a match.

## Static checks performed
- Python syntax: checked with `py_compile`.
- Bash syntax: checked with `bash -n`.
- Package hashes: `SHA256SUMS.txt`.
- Runtime validation: NOT performed here. Run dry-run on VPS first.


Version 1.0.2 fixes bench console execution scope by using `runpy.run_path` instead of bare `exec(open(...).read())`. Always run `--dry-run` and inspect all output before any `--apply`.
