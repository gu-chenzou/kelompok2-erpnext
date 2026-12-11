# CMP PROJECT CONTEXT

## Project
PT Cakrawala Manufaktur Presisi

## Main Purpose
Prepare the existing ERPNext environment by configuring and
populating company data for controlled business process testing.

## Not the Project Objective
This project is not intended to redesign ERPNext,
modify Frappe core, modify ERPNext core,
or develop custom applications without explicit approval.

## Historical Runtime Baseline
- Host: frodo-17343
- Operating System: Ubuntu 22.04.5 LTS
- ERPNext: 16.54.0
- Frappe: 16.55.2
- Primary site: frontend
- Excluded site: client1

All runtime facts must be reverified before execution.

## Project Stages

Stage 0 — Master Definition
Stage 1 + 2 — Reconciliation and Repair
Stage 3 + 4 — Environment and Preparation
Stage 5 — Post-Preparation Audit
Stage 6 — M01-M08 UAT

## Restart Policy
The project tracking starts again from Stage 0.

Previous work is historical evidence.
It must be verified before being accepted as a valid result.

Do not blindly repeat previous repair, import or setup operations.

## Data Integrity
Preserve existing valid company data.
Do not delete or overwrite existing data without explicit approval.
Reconcile before importing.
Validate relationships and dependencies.
Record every material change.

## Source Materials
07_SOURCE_INTAKE contains selected project materials from:
 /opt/migration/apps/erpnext

The directory is an intake collection.
It is not an approved execution package.

## Required Codex Behavior
First inventory the repository.
Then classify the documents, scripts and manifests.
Identify duplicates and conflicting versions.
Build a source-of-truth register.
Identify missing information.
Prepare Stage 0 for review and approval.

Do not begin execution automatically.
