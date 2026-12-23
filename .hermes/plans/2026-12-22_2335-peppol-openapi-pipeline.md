# Peppol BIS 3.0 CSV→OpenAPI Pipeline Hardening Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Turn the working `dev/peppol-openapi/` artifacts (csv + two generators + spec) into a
re-runnable, gate-verified pipeline: one command regenerates everything from a fresh zip, and a
deterministic checker proves the spec still obeys every locked ruling.

**Architecture:** Keep the two-script stdlib design exactly as built (`generate_csv.py` → csv →
`generate_openapi.py` → spec). Add (1) a gate script that encodes the locked rulings as
machine-checked assertions, (2) a sample-validation step using the repo's own example XMLs,
(3) one `run_all` entry point. No new infrastructure, no new languages.

**Tech Stack:** Python 3 stdlib only. Project dir: `C:\Users\deepa\dev\peppol-openapi\`.

---

## Scope decisions (locked by user / rulings)

- CSV is the single source of truth; header is fixed:
  `doc,schema,bt_bg,xml_name,json_name,json_type,cardinality,description,example,attribute,xpath,jsonpath,codelist`.
- Generators stay simple stdlib scripts (~100 / ~190 lines); no frameworks, no deps.
- Attribute rows fold as plain child keys; `#text` reserved key on attribute-bearing parents,
  type read per element from the csv `json_type` (never hardcoded).
- TaxTotal: plain array `maxItems:2`, BR note in description, no discriminator.
- Codelist→enum cutoff ≤30 values (data-driven from `codelists/`); above → string + name in description.
- Empty descriptions omitted, never `""`.
- Dedupe into `components/schemas`; shared structures hoisted, both roots `$ref` them.

## Current state (verified 2026-12-22)

- `peppol-bis-3.0-elements.csv` — 554 rows (278 invoice / 276 creditnote), 76 attribute rows.
- `openapi.json` — valid; 49 inline `#text` nodes (zero in `components/schemas`), 36 per doc,
  41 number / 31 string types; TaxTotal `array,maxItems:2`; 8 enums; 30 shared components;
  zero empty descriptions.
- Source zips/examples live in scratch: `…\Temp\peppol-csv\src\peppol-bis-invoice-3-3.1.0\`
  (examples at `rules/examples/*.xml`, 10 files).

---

## Phase 1 — Gate script (the rulings become checks)

**NOT in this phase:** sample validation, run_all, national extensions.

### Task 1.1: Create `gate.py`

**Create:** `C:\Users\deepa\dev\peppol-openapi\gate.py`

Assertions (each exits non-zero with a named failure on mismatch):
1. Spec parses as JSON; `openapi` key present.
2. `#text` count == 49 total; per-root-expanded == 36; positive: 23 in the 8 shared
   components (LegalMonetaryTotal 8, AccountingSupplierParty 3, AccountingCustomerParty 3,
   TaxTotal 3, PayeeParty 2, AllowanceCharge 2, AdditionalDocumentReference_Attachment 1,
   Delivery 1) + 13 in Invoice + 13 in CreditNote. (All 49 live in `components/schemas`;
   array-typed components carry `#text` under `items`, so the gate walks whole schemas.)
3. `#text` types match csv parent `json_type` for every attribute-bearing parent
   (re-derive from csv, compare — do not trust a stored list).
4. Type split == 41 number / 31 string.
5. TaxTotal schema: `type: array`, `maxItems: 2`, no `discriminator`.
6. No `description: ""` anywhere.
7. Enum count == 8; every enum's value count ≤ 30.
8. Both root schemas exist and `$ref` shared components.

### Task 1.2: Negative fixture

**Create:** `gate_fixtures/bad_spec.json` — take `openapi.json`, delete one `#text`, run gate,
expect exit 1 naming assertion 2. (A gate that can only pass proves nothing.)

### Task 1.3: Run gate on current spec

Run: `python gate.py openapi.json` — expected: exit 0, all 8 assertions pass.

**Entry gate to Phase 2:** gate passes on current spec AND fails on bad fixture.

## Phase 2 — Sample validation

**NOT in this phase:** CI, national rules, spec publishing.

### Task 2.1: Copy examples into project

Copy `rules/examples/*.xml` (10 files) from the extracted zip to
`C:\Users\deepa\dev\peppol-openapi\samples\`.

### Task 2.2: `check_samples.py`

**Create:** `check_samples.py` — for each sample XML: parse, walk elements, and assert every
element path exists as a property chain in the spec (using the csv `jsonpath` column as the
map). Report unknown elements per file. Expected: 10/10 samples fully covered by the spec;
any miss is a spec gap, filed against the csv first (csv is source of truth).

### Task 2.3: Run

Run: `python check_samples.py samples` — expected: `10/10 covered`.

**Entry gate to Phase 3:** gate green + samples 10/10.

## Phase 3 — One-command pipeline

### Task 3.1: `run_all.bat` (or `run_all.py`)

Sequence: unzip fresh peppol-bis-invoice zip → `generate_csv.py` → `generate_openapi.py`
(with `--codelists codelists`) → `gate.py` → `check_samples.py`. Any non-zero exit stops the
chain. Document the exact command lines in a README section.

### Task 3.2: End-to-end run from scratch

Delete `openapi.json`, run `run_all`, confirm regenerated spec passes gate and samples.

**Phase 3 done =** clean-room regeneration reproduces a gated-green spec.

## Phase 4 — Opt-in menu (defer until asked)

- National extension diffs (GR/NO/SE/… unit rules in the repo) as spec overlays.
- CI hook running `run_all` on zip version bumps.
- Spec publishing / bundling.

## Risks / open questions

- The 49/36/41/31 numbers are pinned to BIS 3.0 zip v3.1.0; a new zip version changes them.
  Gate should print the zip version it was validated against and fail loudly on mismatch
  rather than silently accept new counts.
- `check_samples.py` path-matching must handle `0..n` repeats (InvoiceLine) — match set, not sequence.
- Scratch zip path is temp; Phase 3 should take the zip path as an argument, not hardcode it.

## Files likely to change

- Create: `gate.py`, `gate_fixtures/bad_spec.json`, `check_samples.py`, `samples/*.xml`, `run_all.bat`, `README.md` section.
- Modify: nothing in `generate_csv.py` / `generate_openapi.py` unless gate finds a real defect.