# CMP ERPNext Project — Permanent Instructions

## 1. Project Identity
Project: PT Cakrawala Manufaktur Presisi (CMP)
Platform: ERPNext v16 / Frappe v16
ERPNext version baseline: 16.54.0
Frappe version baseline: 16.55.2
Primary site: frontend
Excluded site: client1

## 2. Primary Objective — STRICT
The primary objective is ERPNext environment preparation
and company data preparation for business process testing.

This project is NOT an ERPNext source-code development project.

The objective includes:
- Company and ERP configuration.
- Master data preparation.
- Item, Customer, Supplier, Warehouse and UOM.
- Manufacturing configuration.
- BOM, Workstation and Operation preparation.
- Opening stock and required initial data.
- UAT transaction preparation.
- Data integrity and relationship validation.
- Post-preparation audit.
- M01-M08 UAT execution.

## 3. Strict Prohibitions
Do not modify Frappe core source code.
Do not modify ERPNext core source code.
Do not create custom applications without explicit approval.
Do not create unnecessary patches.
Do not modify production configuration without approval.
Do not execute historical scripts without reviewing them.
Do not repeat imports or repairs without checking existing state.

## 4. Environment Safety
- Work only on the explicitly authorized CMP site.
- The primary target is frontend.
- Never modify client1.
- Preserve existing valid business data.
- Never assume that a clean environment means deleting existing data.
- Never perform destructive operations without explicit approval.
- Do not expose credentials, tokens or private configuration.

## 5. Historical Materials
07_SOURCE_INTAKE is an evidence and reference collection.

It may contain:
- Multiple versions of scripts.
- Historical packages.
- Old repair procedures.
- Superseded manifests.
- Experimental and failed installers.
- Duplicate files.

Their presence does NOT mean they are approved or final.

Inspect, compare and classify them before use.

## 6. Project Execution Roadmap

Stage 0 — Master Definition
Stage 1 + 2 — Reconciliation and Repair
Stage 3 + 4 — Environment and Preparation
Stage 5 — Post-Preparation Audit
Stage 6 — M01-M08 UAT

Every stage requires:
- Defined scope.
- Verified inputs.
- Execution plan.
- Risk assessment.
- Acceptance criteria.
- Evidence.
- Final status.
- Explicit approval gate.

## 7. Evidence and Decision Discipline

Separate:
1. Verified facts.
2. Approved decisions.
3. Assumptions.
4. Unresolved questions.
5. Conflicting historical information.
6. Completed work.
7. Pending work.

Never invent missing company data or business rules.
Never declare PASS without verifiable evidence.
Never assume the newest file is automatically authoritative.

## 8. Workflow
Begin with repository-wide inventory and Stage 0.
Do not execute Stage 1-6 before Stage 0 is approved.
Do not skip approval gates.
Do not automatically deploy GitHub changes to the VPS.

## 9. Expected Outcome
A correctly prepared ERPNext CMP environment
with validated company data and reproducible
M01-M08 business process testing.
