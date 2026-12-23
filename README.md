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