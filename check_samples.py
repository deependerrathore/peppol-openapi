"""Check every sample XML element path is covered by the csv jsonpath set.

Usage: python check_samples.py [samples-dir] [csv]
A miss = sample element not in the csv for its doc. Misses are spec/csv gaps
(csv is source of truth), not checker bugs. Exit 1 if any miss.
"""
import csv, os, sys, xml.etree.ElementTree as ET

# same neutral names the csv merge applies, so sample paths line up
NEUTRAL = {"InvoicedQuantity": "quantity", "CreditedQuantity": "quantity",
           "InvoiceLine": "documentLine", "CreditNoteLine": "documentLine",
           "CreditNoteTypeCode": "invoiceTypeCode"}


def local(tag):
    return tag.split("}", 1)[-1].split(":", 1)[-1]


def main():
    sdir = sys.argv[1] if len(sys.argv) > 1 else "samples"
    csv_path = sys.argv[2] if len(sys.argv) > 2 else "peppol-bis-3.0-elements.csv"
    paths = {"invoice": set(), "creditnote": set()}
    for r in csv.DictReader(open(csv_path, encoding="utf-8")):
        # merged csv: doc is a comma list, jsonpath root is neutral "Document"
        for d in r["doc"].split(","):
            paths[d].add(".".join(r["jsonpath"][2:].split(".")[1:]))
    total_miss = 0
    for fname in sorted(os.listdir(sdir)):
        if not fname.endswith(".xml"):
            continue
        root = ET.parse(os.path.join(sdir, fname)).getroot()  # trusted local samples, no DTDs
        doc = "creditnote" if local(root.tag) == "CreditNote" else "invoice"
        # set-matching against csv jsonpaths, not counts/order: 0..n repeats
        # (documentLine) must not read as misses; a miss is a csv gap first
        known = paths[doc]
        miss, seen = [], 0

        def walk(el, prefix):
            nonlocal seen
            name = local(el.tag)
            p = f"{prefix}.{name}" if prefix else name
            seen += 1
            pn = ".".join(NEUTRAL.get(s, s[:1].lower() + s[1:])
                          for s in p.split("."))
            if pn not in known:
                miss.append(p)
            for a, v in el.attrib.items():
                seen += 1
                ap = f"{pn}.{local(a)}"
                if ap not in known:
                    miss.append(ap)
            for c in el:
                walk(c, p)

        for c in root:  # start below the doc root; csv paths are root-stripped
            walk(c, "")
        total_miss += len(miss)
        status = "OK" if not miss else f"MISS {len(miss)}"
        print(f"{fname}: {doc} {seen} paths {status}")
        for m in miss[:8]:
            print(f"    - {m}")
    print("SAMPLES", "FAIL" if total_miss else "PASS", f"({total_miss} misses)")
    sys.exit(1 if total_miss else 0)


if __name__ == "__main__":
    main()