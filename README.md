# peppol-openapi

Machine-readable Peppol BIS 3.0 Invoice / CreditNote contract, generated from the
official difi sources and gated for determinism.

## Pipeline

```
unzip <peppol-bis-invoice zip>
python generate_csv.py   <unzipped>/structure/syntax  peppol-bis-3.0-elements.csv
python generate_openapi.py peppol-bis-3.0-elements.csv --codelists codelists -o openapi.json
python gate.py openapi.json peppol-bis-3.0-elements.csv
python check_samples.py samples peppol-bis-3.0-elements.csv
python run_all.py <zip>          # all of the above, clean-room, plus byte-diffs
```

`run_all.py` is the done bar: fresh csv + `openapi.json` + `openapi.yaml` byte-equal
to the committed ones, gate 8/8 green, the bad-spec fixture exits 1, samples 10/10.

### How the csv is built

See the [generate_csv.py README](generate_csv.README.md) for script-specific
usage, input requirements, output columns, and transformation rules.

`generate_csv.py` in detail. Blue is the walk over the XML, orange is the merge and
write. Each arrow is one rule the script applies.

```mermaid
---
title: "generate_csv.py in detail: XML to elements.csv"
---
stateDiagram-v2
  state "Legend" as legend {
    lg0: walk
    lg1: merge
  }
  class lg0 blue
  class lg1 orange
  s0: difi XML
  s1: Element rows
  s2: Attribute rows
  s3: Included part rows
  s4: Grouped by BT
  s5: Doubled BT split
  s6: Xpaths joined
  s7: elements.csv
  [*] --> s0
  s0 --> s1: walk each Element: term, xpath, jsonpath, codelist
  s1 --> s2: each Attribute adds a /@name row
  s2 --> s3: Include parses the part file and walks it
  s3 --> s4: merge_rows groups rows by BT
  s4 --> s5: a BT assigned twice splits by xml_name
  s5 --> s6: xpaths ';'-joined, jsonpath neutral, doc shared
  s6 --> s7: csv.DictWriter writes header and rows
  class s0 blue
  class s1 blue
  class s2 blue
  class s3 blue
  class s4 orange
  class s5 orange
  class s6 orange
  class s7 orange
```

## What is in the box

- `peppol-bis-3.0-elements.csv` — the single source of truth: one row per
  BUSINESS_TERM group (554 → 279 rows), both source xpaths `;`-joined as
  provenance, one neutral camelCase jsonpath per group, so invoice and credit
  note share every element they share.
- `generate_csv.py` / `generate_openapi.py` — stdlib-only generators; the spec is
  OpenAPI 3.1.0 in both JSON and YAML.
- `gate.py` + `gate_fixtures/` — eight assertions pinning the shape (#text
  distribution, type split, enums, roots); the fixture proves the gate bites.
- `check_samples.py` + `samples/` — the repo's own example XMLs, path-matched
  against the csv.
- `codelists/` — the 17 UBL codelist XMLs the enums are drawn from.

## Conventions

- Element names are camelCase in `json_name`/`jsonpath`; UBL attributes stay
  verbatim (already camelCase in the source).
- Shared structures live once in `components/schemas`; both roots `$ref` them.
- Codelists of 30 values or fewer become inline enums; larger ones stay
  `type: string` with the codelist name in the description.