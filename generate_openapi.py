#!/usr/bin/env python3
"""Generate an OpenAPI 3.1 spec from peppol-bis-3.0-elements.csv.

Input:  the CSV (single structural input) + optional --codelists dir
        (structure/codelist/*.xml, used only to count values for the
        <=30 -> inline enum rule).
Output: openapi.json

Rulings implemented (eng-lead, 2026-12-23):
  1. attribute rows are plain child keys (jsonpath already folds them)
  2. 1..2 / 0..2 -> array with maxItems:2, no discriminator
  3. structures shared by Invoice and CreditNote -> components/schemas
  4. codelist <=30 values -> inline enum, else string + name in
     description; empty descriptions are omitted, not emitted as ""
"""
import argparse, csv, json, os, sys
import xml.etree.ElementTree as ET

ARRAY_CARD = {"0..n", "1..n", "1..2", "0..2"}

def is_array(card):  return card in ARRAY_CARD
def max_items(card): return 2 if card in ("1..2", "0..2") else None
def is_required(card): return card in ("1", "1..n", "1..2")

# ---------- codelist value counts ----------

def load_codelists(directory):
    """stem (lowercased) -> list of Code Id values."""
    out = {}
    if not directory:
        return out
    for fn in os.listdir(directory):
        if not fn.endswith(".xml"):
            continue
        try:
            # stdlib parser is fine here: inputs are local, trusted difi
            # codelist files with no DTD/external entities.
            root = ET.parse(os.path.join(directory, fn)).getroot()
        except ET.ParseError:
            continue
        ids = []
        for c in root.iter():
            if not c.tag.endswith("Code"):
                continue
            # children are namespace-qualified; match by suffix
            for ch in c:
                if ch.tag.endswith("Id"):
                    ids.append(ch.text)
                    break
        out[fn[:-4].lower()] = [i for i in ids if i]
    return out

def match_codelist(name, tables):
    """CSV codelist name -> values, or None. Names match file stems by
    case-insensitive prefix (ISO4217 -> ISO4217_2015, vatex -> VATEX)."""
    for stem, vals in tables.items():
        if stem.startswith(name.lower()):
            return vals
    return None

def enum_for(cell, tables):
    """<=30 values across all named lists -> enum values, else None."""
    if not cell:
        return None
    names = [n for n in cell.split(";") if n]
    vals = []
    for n in names:
        v = match_codelist(n, tables)
        if v is None or len(v) > 30:
            return None
        vals.extend(v)
    return vals or None

# ---------- tree from csv ----------

def build_tree(rows, doc):
    tree = {}
    for r in rows:
        if doc not in r["doc"].split(","):
            continue
        path = r["jsonpath"][2:].split(".")[1:]  # strip "$.<DocRoot>"
        if not path:
            continue  # the root row itself; doc_schema builds the root
        node = tree
        for seg in path[:-1]:
            node = node.setdefault(seg, {"children": {}})["children"]
        node[path[-1]] = {"row": r, "children": {}}
    return tree

# ---------- schema ----------

def leaf_schema(row, tables):
    s = {"type": "number" if row["json_type"] == "number" else "string"}
    enum = enum_for(row["codelist"], tables)
    if enum:
        s["enum"] = enum
    desc = row["description"].strip()
    if not desc and row["codelist"]:
        desc = "Codelist: %s." % row["codelist"]
    elif row["codelist"] and not enum:
        desc = (desc + " " if desc else "") + "Codelist: %s." % row["codelist"]
    if desc:
        s["description"] = desc
    if row["example"].strip():
        s["example"] = row["example"].strip()
    return s

def node_schema(node, tables):
    row, children = node["row"], node["children"]
    if children:
        props, req = {}, []
        for name, child in children.items():
            props[name] = node_schema(child, tables)
            if is_required(child["row"]["cardinality"]):
                req.append(name)
        # #text flip (ruled): elements carrying folded attributes keep their
        # own value under "#text", typed from the parent row's json_type.
        # Only attribute-bearing parents get it — pure containers don't.
        if any("/@" in c["row"]["xpath"] for c in children.values()):
            props["#text"] = leaf_schema(row, tables)
            if is_required(row["cardinality"]):
                req.append("#text")
        s = {"type": "object", "properties": props}
        if req:
            s["required"] = req
    else:
        s = leaf_schema(row, tables)
    card = row["cardinality"]
    if is_array(card):
        s = {"type": "array", "items": s}
        if max_items(card):
            # 1..2 / 0..2 -> array; TaxTotal keeps subtotal+total as two items
            # distinguished only by description — no discriminator (ruled)
            s["maxItems"] = max_items(card)
    return s

def doc_schema(tree, tables):
    props, req = {}, []
    for name, node in tree.items():
        props[name] = node_schema(node, tables)
        if is_required(node["row"]["cardinality"]):
            req.append(name)
    s = {"type": "object", "properties": props}
    if req:
        s["required"] = req
    return s

# ---------- minimal deterministic YAML emitter (stdlib-only rule) ----------

def y_scalar(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if (s == "" or s != s.strip() or "\n" in s or s[0] in "-?:,[]{}#&*!|>%@`\"'"
            or ": " in s or " #" in s or s.lower() in
            ("true", "false", "null", "yes", "no", "on", "off")):
        return json.dumps(s)
    return s


def y_dump(o, base=0):
    pad = "  " * base
    if isinstance(o, dict):
        out = []
        for k, v in o.items():
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{y_scalar(k)}:")
                out += y_dump(v, base + 1)
            else:
                out.append(f"{pad}{y_scalar(k)}: "
                           + (y_scalar(v) if not isinstance(v, (dict, list))
                              else ("{}" if isinstance(v, dict) else "[]")))
        return out
    if isinstance(o, list):
        out = []
        for it in o:
            if isinstance(it, (dict, list)) and it:
                sub = y_dump(it, base + 1)
                out.append(f"{pad}- " + sub[0][2 * (base + 1):])
                out += sub[1:]
            else:
                out.append(f"{pad}- " + y_scalar(it))
        return out
    return [pad + y_scalar(o)]

# ---------- dedupe shared structures ----------

def pascal(path):
    return "_".join(path)

def struct_eq(a, b):
    """structural equality: doc-specific examples never block dedupe"""
    if isinstance(a, dict) and isinstance(b, dict):
        ka = {k: v for k, v in a.items() if k != "example"}
        kb = {k: v for k, v in b.items() if k != "example"}
        return ka.keys() == kb.keys() and all(struct_eq(ka[k], kb[k]) for k in ka)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(struct_eq(x, y) for x, y in zip(a, b))
    return a == b

def dedupe(a, b, path, comps):
    # keys on the property path, not the doc: identical subtrees in both docs
    # collapse into one component; doc-specific examples never block the hoist
    if path and struct_eq(a, b):
        name = pascal(path)
        while name in comps and comps[name] != a:
            name += "_2"
        comps[name] = a
        ref = {"$ref": "#/components/schemas/" + name}
        return ref, ref
    if a.get("type") == "object" and b.get("type") == "object":
        for k in list(a.get("properties", {})):
            if k == "#text":
                continue  # value slot, never hoisted as shared structure
            if k in b.get("properties", {}):
                a["properties"][k], b["properties"][k] = dedupe(
                    a["properties"][k], b["properties"][k], path + [k], comps)
    if a.get("type") == "array" and b.get("type") == "array":
        a["items"], b["items"] = dedupe(a["items"], b["items"], path, comps)
    return a, b

# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--codelists", help="structure/codelist dir (optional)")
    ap.add_argument("-o", "--out", default="openapi.json")
    args = ap.parse_args()

    tables = load_codelists(args.codelists)
    rows = list(csv.DictReader(open(args.csv, newline="", encoding="utf-8")))
    inv = doc_schema(build_tree(rows, "invoice"), tables)
    cn = doc_schema(build_tree(rows, "creditnote"), tables)
    comps = {"Invoice": inv, "CreditNote": cn}
    dedupe(inv, cn, [], comps)

    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Peppol BIS 3.0 Invoice / CreditNote",
                 "version": "3.0", "description":
                 "Generated from peppol-bis-3.0-elements.csv."},
        "paths": {
            "/invoice": {"post": {
                "requestBody": {"required": True, "content": {
                    "application/json": {"schema": {"$ref":
                        "#/components/schemas/Invoice"}}}},
                "responses": {"200": {"description": "OK"}}}},
            "/credit-note": {"post": {
                "requestBody": {"required": True, "content": {
                    "application/json": {"schema": {"$ref":
                        "#/components/schemas/CreditNote"}}}},
                "responses": {"200": {"description": "OK"}}}},
        },
        "components": {"schemas": comps},
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2)
    ypath = os.path.splitext(args.out)[0] + ".yaml"
    with open(ypath, "w", encoding="utf-8") as f:
        f.write("\n".join(y_dump(spec)) + "\n")
    print("%d csv rows -> %s (%d component schemas, %d shared/held)"
          % (len(rows), args.out, len(comps), len(comps) - 2))

if __name__ == "__main__":
    main()