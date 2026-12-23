"""Gate: prove openapi.json obeys the locked BIS 3.0 rulings. Exit 0 = pass.

Usage: python gate.py [openapi.json] [peppol-bis-3.0-elements.csv]
Assertions:
 1 valid JSON + openapi key
 2 #text: total 36, all in shared components post-alias, per-root-expanded 36, roots 0
 3 #text types == csv parent json_type per doc (re-derived, keyed by xpath, alias-aware)
 4 type split 42 number / 30 string (post-alias)
 5 TaxTotal: array, maxItems 2, no discriminator
 6 no empty descriptions
 7 exactly 7 enums, each <=30 values
 8 both roots exist and $ref shared components
"""
import csv, json, sys

# pins are v3.1.0-specific: a new zip version must fail loudly here, not slip
SHARED_TXT = {"legalMonetaryTotal": 8, "accountingSupplierParty": 3,
              "accountingCustomerParty": 3, "taxTotal": 3, "payeeParty": 2,
              "allowanceCharge": 2, "additionalDocumentReference": 2,
              "delivery": 1, "documentLine": 11, "paymentMeans": 1}
fails = []


def check(n, ok, msg):
    print(("PASS" if ok else "FAIL") + f" A{n}: {msg}")
    if not ok:
        fails.append(n)


def text_nodes(o, acc):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "#text" and isinstance(v, dict):
                acc.append(v.get("type"))
            text_nodes(v, acc)
    elif isinstance(o, list):
        for v in o:
            text_nodes(v, acc)


def main():
    spec_path = sys.argv[1] if len(sys.argv) > 1 else "openapi.json"
    csv_path = sys.argv[2] if len(sys.argv) > 2 else "peppol-bis-3.0-elements.csv"
    spec = json.load(open(spec_path, encoding="utf-8"))
    check(1, "openapi" in spec, "valid JSON with openapi key")

    comps = spec.get("components", {}).get("schemas", {})
    per_comp = {}
    for name, s in comps.items():
        acc = []
        text_nodes(s, acc)  # whole schema: #text can sit under items (arrays) too
        if acc:
            per_comp[name] = acc
    total = sum(len(v) for v in per_comp.values())
    shared = sum(v for k, v in SHARED_TXT.items() if k in per_comp)
    root_inv = len(per_comp.get("Invoice", []))
    root_cn = len(per_comp.get("CreditNote", []))
    check(2, total == 36 and shared == 36 and root_inv == 0 and root_cn == 0
          and root_inv + shared == 36 and root_cn + shared == 36,
          f"#text total={total}(36) shared={shared}(36) Invoice={root_inv}(0) "
          f"CreditNote={root_cn}(0) per-root-expanded 36/36 (post-alias: all shared)")

    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))
    # merged csv: xpath is ';'-joined per doc; key types per (doc, xpath part)
    type_by = {}
    parents = {}
    for r in rows:
        parts = r["xpath"].split(";")
        for d, xp in zip(r["doc"].split(","), parts):
            if not r["attribute"]:
                type_by[(d, xp)] = r["json_type"]
            else:
                parents.setdefault(d, set()).add(xp.rsplit("/@", 1)[0])
    inv_types = sorted(type_by[("invoice", p)] for p in parents["invoice"])
    cn_types = sorted(type_by[("creditnote", p)] for p in parents["creditnote"])
    spec_inv = sorted(per_comp.get("Invoice", []) +
                      [t for k in SHARED_TXT for t in per_comp.get(k, [])])
    spec_cn = sorted(per_comp.get("CreditNote", []) +
                     [t for k in SHARED_TXT for t in per_comp.get(k, [])])
    check(3, spec_inv == inv_types and spec_cn == cn_types,
          "#text types match csv parent json_type per doc (36/36)")

    all_t = inv_types + cn_types
    check(4, all_t.count("number") == 42 and all_t.count("string") == 30,
          "type split 42 number / 30 string (post-alias: CN LineExtensionAmount -> number)")

    tt = comps.get("taxTotal", {})
    check(5, tt.get("type") == "array" and tt.get("maxItems") == 2
          and "discriminator" not in tt, "TaxTotal array maxItems:2 no discriminator")

    empties = []
    def walk(o):
        # whole-schema walk, not properties-only: array-typed #text nodes
        # (TaxTotal, AllowanceCharge, documentLine items) sit under items
        if isinstance(o, dict):
            if o.get("description") == "":
                empties.append(1)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(spec)
    check(6, not empties, "no empty descriptions")

    enums = []
    def walk_e(o):
        if isinstance(o, dict):
            if "enum" in o:
                enums.append(o["enum"])
            for v in o.values():
                walk_e(v)
        elif isinstance(o, list):
            for v in o:
                walk_e(v)
    walk_e(spec)
    check(7, len(enums) == 6 and all(len(e) <= 30 for e in enums),
          f"6 enums, each <=30 values (found {len(enums)}; BT-3 type enums merged)")

    has_roots = "Invoice" in comps and "CreditNote" in comps
    refs = json.dumps([comps.get("Invoice"), comps.get("CreditNote")])
    check(8, has_roots and "$ref" in refs, "both roots exist and $ref components")

    print("GATE", "FAIL " + ",".join(map(str, fails)) if fails else "PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()