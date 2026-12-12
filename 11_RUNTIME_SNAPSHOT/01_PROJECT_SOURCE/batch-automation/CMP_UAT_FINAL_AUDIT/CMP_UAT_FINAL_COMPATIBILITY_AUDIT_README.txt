CMP UAT FINAL COMPATIBILITY AUDIT
Read-only diagnostic for ERPNext site frontend.

Purpose:
- Inspect actual DocType schema used by CMP UAT V2.4.
- Inspect Quality Inspection Parameter masters and existing QC template rows.
- Inspect M04 custom DocType and Workflow fields/states/transitions.
- Inspect source BOMs, operations, workstations, prices, warehouses and UAT Bin balances.
- Produce /tmp/CMP_UAT_FINAL_COMPATIBILITY.json.

Safety:
- READ ONLY. Does not insert, update, submit, cancel, delete, or commit business documents.
- Run only on site frontend.

Run on VPS:
1. Copy this .py file into the backend container:
   docker cp CMP_UAT_FINAL_COMPATIBILITY_AUDIT.py <BACKEND_CONTAINER>:/tmp/
2. Open bench console:
   docker exec -i <BACKEND_CONTAINER> bash -lc 'cd /home/frappe/frappe-bench && bench --site frontend console'
3. At the In [ ] prompt, run this SINGLE LINE:
   exec(open('/tmp/CMP_UAT_FINAL_COMPATIBILITY_AUDIT.py').read())
4. Then run:
   exit()
5. Copy report back to host:
   docker cp <BACKEND_CONTAINER>:/tmp/CMP_UAT_FINAL_COMPATIBILITY.json /kelompok/erpnext/CMP_UAT_FINAL_COMPATIBILITY.json

Do not rerun cmp_uat_setup_v2_4.sh while this report is being reviewed.
