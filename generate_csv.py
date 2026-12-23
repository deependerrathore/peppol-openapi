"""Generate peppol-bis-3.0 element CSV from the difi structure files.

Input : structure/syntax/ubl-invoice.xml + ubl-creditnote.xml (+ part/*.xml)
Output: doc,schema,bt_bg,xml_name,json_name,json_type,cardinality,description,
        example,attribute,xpath,jsonpath,codelist

Stdlib only. Run:  python generate_csv.py <path-to-structure-syntax-dir> <out.csv>
"""
import csv, os, sys, xml.etree.ElementTree as ET

NS = "{urn:fdc:difi.no:2017:vefa:structure-1}"

# UBL DataType -> JSON type (for the OpenAPI spec)
JSON_TYPE = {
    "Text": "string", "Identifier": "string", "Code": "string",
    "Date": "string", "Document Reference": "string", "URL": "string",
    "Amount": "number", "Percentage": "number", "Quantity": "number",
    "Binary object": "string",
}

HEADER = ["doc", "schema", "bt_bg", "xml_name", "json_name", "json_type",
          "cardinality", "description", "example", "attribute", "xpath",
          "jsonpath", "codelist"]

DOCS = [("invoice", "ubl-invoice.xml"), ("creditnote", "ubl-creditnote.xml")]

# neutral names for groups whose two docs disagree on the element name
NEUTRAL = {"InvoicedQuantity": "quantity", "CreditedQuantity": "quantity",
           "InvoiceLine": "documentLine", "CreditNoteLine": "documentLine"}


def camel(s):
    """element segments go camelCase in json_name/jsonpath; UBL attributes
    are already camelCase in the source and stay verbatim"""
    return s[:1].lower() + s[1:]


def merge_rows(rows):
    """group-then-emit: one row per (bt_bg, else xml_name); both xpaths kept
    ';'-joined; one neutral jsonpath; doc = 'invoice,creditnote' when shared."""
    order, groups = [], {}
    # a BT assigned twice within one doc (BT-128: cbc:ID + DocumentTypeCode)
    # must not collapse — split those groups by xml_name
    per_bt_doc = {}
    for r in rows:
        if r["bt_bg"]:
            per_bt_doc[(r["bt_bg"], r["doc"])] = \
                per_bt_doc.get((r["bt_bg"], r["doc"]), 0) + 1
    split_bt = {bt for (bt, d) in per_bt_doc if per_bt_doc[(bt, d)] > 1}
    for r in rows:
        # BT is the merge key when present; without BT, same element name at
        # the same (root-stripped) path — bare names like cbc:ID recur at
        # distinct paths and must not collapse into one row
        if r["bt_bg"]:
            key = (r["bt_bg"], r["xml_name"]) if r["bt_bg"] in split_bt \
                else r["bt_bg"]
        else:
            key = (r["xml_name"],
                   ".".join(r["jsonpath"][2:].split(".")[1:]))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)
    out = []
    for key in order:
        g = groups[key]
        inv = next((r for r in g if r["doc"] == "invoice"), None)
        cn = next((r for r in g if r["doc"] == "creditnote"), None)
        base = inv or cn
        docs = ",".join(d for d in ("invoice", "creditnote")
                        if any(r["doc"] == d for r in g))
        jn = base["json_name"]
        if inv and cn and inv["json_name"] != cn["json_name"]:
            jn = NEUTRAL.get(inv["json_name"], NEUTRAL.get(cn["json_name"],
                                                           inv["json_name"]))
        jp = base["jsonpath"]
        if inv and cn:
            segs = jp[2:].split(".")
            segs[0] = "Document"
            segs = [NEUTRAL.get(s, s) for s in segs]
            jp = "$." + ".".join(segs)
        elif inv:
            segs = jp[2:].split(".")[1:]
            jp = "$.Document" + ("." + ".".join(NEUTRAL.get(s, s) for s in segs)
                                 if segs else "")
        else:
            segs = jp[2:].split(".")[1:]
            jp = "$.Document" + ("." + ".".join(NEUTRAL.get(s, s) for s in segs)
                                 if segs else "")
        m = dict(base)
        m["doc"] = docs
        m["json_name"] = jn
        m["jsonpath"] = jp
        m["xpath"] = ";".join(r["xpath"] for r in g)
        out.append(m)
    return out


def text(node, tag):
    el = node.find(NS + tag)
    return " ".join(el.text.split()) if el is not None and el.text else ""


def refs(node, rtype):
    return ";".join(r.text.strip() for r in node.findall(NS + "Reference")
                    if r.get("type") == rtype and r.text)


def local(term):
    return term.split(":", 1)[-1]


def row(doc, schema, el, path, path_local):
    term = text(el, "Term")
    xpath = "/".join(path + [term])
    if not path_local and local(term) in ("Invoice", "CreditNote"):
        jsonpath = "$.Document"  # doc root: no segment, build_tree skips it
    else:
        jsonpath = "$.Document" + ("." + ".".join(
            NEUTRAL.get(local(t), camel(local(t)))
            for t in path_local + [term]) if (path_local or local(term)
            not in ("Invoice", "CreditNote")) else "")
    ex = next((v for v in el.findall(NS + "Value") if v.get("type") == "EXAMPLE"), None)
    example = " ".join(ex.text.split()) if ex is not None and ex.text else ""
    return {
        "doc": doc, "schema": schema, "bt_bg": refs(el, "BUSINESS_TERM"),
        "xml_name": term, "json_name": camel(local(term)),
        "json_type": JSON_TYPE.get(text(el, "DataType"), "string"),
        # difi writes cardinality only when it deviates from the XSD default
        # (minOccurs=1,maxOccurs=1), so absent == required once == "1"
        "cardinality": el.get("cardinality") or "1",
        "description": text(el, "Description"), "example": example,
        "attribute": "", "xpath": xpath, "jsonpath": jsonpath,
        "codelist": refs(el, "CODE_LIST"),
    }


def walk(doc, schema, el, path, path_local, out):
    term = text(el, "Term")
    out.append(row(doc, schema, el, path, path_local))
    base = path + [term]
    base_local = [] if (not path_local and local(term) in ("Invoice", "CreditNote")) \
        else path_local + [local(term)]
    # XML attributes become their own rows with a "/@name" xpath suffix, so
    # the csv stays one-row-per-thing and the spec folds them as child keys
    for attr in el.findall(NS + "Attribute"):
        at = text(attr, "Term")
        r = row(doc, schema, attr, base, base_local)
        r["attribute"] = at
        r["cardinality"] = "0..1" if attr.get("usage") == "Optional" else "1"
        r["xpath"] = "/".join(base) + "/@" + local(at)
        r["jsonpath"] = "$.Document." + ".".join(
            NEUTRAL.get(local(t), camel(local(t))) for t in base_local) + \
            "." + local(at)
        out.append(r)
    for child in el:                                                # child elements
        if child.tag == NS + "Element":
            walk(doc, schema, child, base, base_local, out)
        elif child.tag == NS + "Include":                           # inline part file
            part = os.path.join(SCHEMA_DIR,
                                child.text.strip().replace("/", os.sep))
            walk(doc, os.path.basename(part), ET.parse(part).getroot(),
                 base, base_local, out)


def main():
    global SCHEMA_DIR
    SCHEMA_DIR = sys.argv[1]
    # stdlib ET is fine here: input is the trusted local structure files, no DTDs
    out_csv = sys.argv[2]
    rows = []
    for doc, fname in DOCS:
        root = ET.parse(os.path.join(SCHEMA_DIR, fname)).getroot()
        doc_el = root.find(NS + "Document")
        walk(doc, fname, doc_el, [], [], rows)                      # doc root = Document
    rows = merge_rows(rows)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {out_csv}")


if __name__ == "__main__":
    main()