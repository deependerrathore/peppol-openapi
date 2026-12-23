"""Clean-room pipeline: fresh zip -> csv -> spec -> diff -> gate -> fixture -> samples.

Usage: python run_all.py <peppol-bis-invoice zip>
Done bar: fresh csv+spec byte-equal to committed, gate green, fixture fails, samples 10/10.
"""
import filecmp, os, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(*cmd):
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    print(("  ok  " if r.returncode == 0 else "  FAIL") + " " + " ".join(cmd))
    if r.stdout.strip():
        print("        " + r.stdout.strip().replace("\n", "\n        "))
    return r.returncode


def main():
    zip_path = sys.argv[1]
    tmp = tempfile.mkdtemp(prefix="peppol-runall-")
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp)
    src = os.path.join(tmp, "peppol-bis-invoice-3-3.1.0", "structure", "syntax")
    fresh_csv = os.path.join(tmp, "fresh.csv")
    fresh_spec = os.path.join(tmp, "fresh.json")

    print(f"[1] generate csv from {zip_path}")
    rc = run(PY, "generate_csv.py", src, fresh_csv)
    print("[2] generate spec")
    rc |= run(PY, "generate_openapi.py", fresh_csv, "--codelists", "codelists",
              "-o", fresh_spec)
    # gate-green alone doesn't prove determinism: byte-diff proves a re-run
    # from the zip reproduces the committed csv/json/yaml exactly
    print("[3] byte-diff vs committed")
    for fresh, committed, label in ((fresh_csv, "peppol-bis-3.0-elements.csv", "csv"),
                                    (fresh_spec, "openapi.json", "spec"),
                                    (os.path.splitext(fresh_spec)[0] + ".yaml",
                                     "openapi.yaml", "yaml")):
        cp = os.path.join(HERE, committed)
        if not os.path.exists(cp):
            print(f"  FAIL {label} baseline missing: {cp} "
                  f"(regenerate it; the diff is part of the done bar, not skippable)")
            rc |= 1
            continue
        same = filecmp.cmp(fresh, cp, shallow=False)
        print(("  ok  " if same else "  FAIL") + f" {label} byte-equal")
        rc |= 0 if same else 1
    print("[4] gate on fresh spec")
    rc |= run(PY, "gate.py", fresh_spec, fresh_csv)
    print("[5] fixture must fail")
    rc5 = run(PY, "gate.py", "gate_fixtures/bad_spec.json")
    ok = rc5 == 1
    print(("  ok  " if ok else "  FAIL") + " fixture exits 1")
    rc |= 0 if ok else 1
    print("[6] samples")
    rc |= run(PY, "check_samples.py", "samples", fresh_csv)
    print("RUN_ALL", "FAIL" if rc else "PASS")
    sys.exit(1 if rc else 0)


if __name__ == "__main__":
    main()