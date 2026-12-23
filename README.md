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

### Pipeline chart

The done bar as a state machine. Each artifact and check is a state, and each script
that produces or proves it is an arrow. Blue is the build phase, teal is verification.

```mermaid
---
title: "Peppol BIS pipeline: difi zip to csv, json, and yaml"
---
stateDiagram-v2
  state "Legend" as legend {
    lg0: build
    lg1: verify
  }
  class lg0 blue
  class lg1 teal
  s0: Source zip
  s1: elements.csv
  s2: openapi.json
  s3: openapi.yaml
  s4: gate 8/8
  s5: samples 10/10
  s6: Done
  [*] --> s0
  s0 --> s1: generate_csv.py reads the difi XML
  s1 --> s2: generate_openapi.py builds the spec
  s2 --> s3: the same run writes the YAML
  s3 --> s4: gate.py checks the 8 rulings
  s4 --> s5: check_samples.py matches the XML
  s5 --> s6: mark done
  class s0 blue
  class s1 blue
  class s2 blue
  class s3 blue
  class s4 teal
  class s5 teal
  class s6 teal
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