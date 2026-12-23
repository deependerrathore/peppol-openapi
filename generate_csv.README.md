# generate_csv.py

`generate_csv.py` converts the official DIFi Peppol BIS structure XML into the
normalized element CSV used by `generate_openapi.py`.

It is the first stage of the repository's generation pipeline:

```text
DIFi structure/syntax XML → element CSV → OpenAPI JSON/YAML
```

The script uses only the Python standard library.

## Input

Pass the directory containing the DIFi `structure/syntax` files. It must include:

```text
<syntax-dir>/
  ubl-invoice.xml
  ubl-creditnote.xml
  ...included part files referenced by <Include>...
```

Included part files are resolved relative to the supplied syntax directory.
The parser expects the DIFi structure namespace used by these source files; it
is not a general-purpose UBL parser.

## Usage

From the repository root:

```bash
python generate_csv.py <syntax-dir> <output.csv>
```

For example:

```bash
python generate_csv.py /path/to/peppol-bis-invoice-3-3.1.0/structure/syntax peppol-bis-3.0-elements.csv
```

The output is written as UTF-8 CSV, and the script prints the number of rows
written. To continue the pipeline, pass that CSV to `generate_openapi.py`.

## Output columns

| Column | Meaning |
| --- | --- |
| `doc` | `invoice`, `creditnote`, or `invoice,creditnote` when the row is shared. |
| `schema` | Source XML filename; included part files use their basename. |
| `bt_bg` | Semicolon-separated `BUSINESS_TERM` references. |
| `xml_name` | Original source `Term`, including any XML prefix. |
| `json_name` | Local element/attribute name converted to camelCase. |
| `json_type` | JSON type derived from the source `DataType`: `string` or `number`. |
| `cardinality` | Source cardinality, defaulting to `1`; optional attributes use `0..1`. |
| `description` | Source description with whitespace normalized. |
| `example` | First source value marked `EXAMPLE`, or an empty string. |
| `attribute` | UBL attribute name for attribute rows; empty for element rows. |
| `xpath` | Source XML path. Merged rows contain multiple paths separated by `;`. Attribute paths end in `/@name`. |
| `jsonpath` | Neutral JSON path rooted at `$.Document`. |
| `codelist` | Semicolon-separated `CODE_LIST` references. |

## Transformation rules

- Walks both `ubl-invoice.xml` and `ubl-creditnote.xml`, including nested
  elements and files referenced by `<Include>`.
- Emits rows for elements and their XML attributes. The document roots
  `Invoice` and `CreditNote` are represented by the common `$.Document` root.
- Converts element names to camelCase for JSON paths while retaining the
  original XML names and XPaths as provenance.
- Uses neutral names for shared structures whose source names differ, including
  `quantity` for invoiced/credited quantities and `documentLine` for invoice/
  credit-note lines.
- Merges rows by business term across documents. If a business term occurs
  more than once in one document, rows are split by XML name so they do not
  collapse incorrectly.
- Rows without a business term are merged only when both the XML name and
  root-stripped JSON path match, preventing unrelated repeated names such as
  `cbc:ID` from being combined.
- For shared rows, sets `doc` to `invoice,creditnote`, joins the source XPaths,
  and prefers invoice metadata when the two documents differ.
- Treats an absent element cardinality as `1`, matching the DIFi convention that
  omitted cardinality means the XSD default of required exactly once.

### DataType mapping

| DIFi DataType | `json_type` |
| --- | --- |
| `Amount`, `Percentage`, `Quantity` | `number` |
| `Text`, `Identifier`, `Code`, `Date`, `Document Reference`, `URL`, `Binary object` | `string` |
| Any other value | `string` (default) |

## Pipeline relationship

The resulting CSV is the structural input to `generate_openapi.py`:

```bash
python generate_openapi.py peppol-bis-3.0-elements.csv --codelists codelists -o openapi.json
```

`run_all.py` runs this script in a clean temporary directory and byte-compares
the fresh CSV and OpenAPI artifacts with the committed versions.

The XML inputs are treated as trusted local DIFi sources; the script uses
`xml.etree.ElementTree` and does not resolve external entities.
