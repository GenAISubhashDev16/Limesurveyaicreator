#!/usr/bin/env python3
"""One command: spec.json -> <name>.lss + <name>.docx, then verify both.

Usage:
    python build_all.py spec.json [--name NAME] [--outdir DIR] [--layout legacy|modern]
                        [--expect-questions N] [--force]

Runs build_lss.py, check_lss.py (with the layout/numbering checks that match the spec's settings)
and build_docx.py. Exit code 0 only when every step succeeded and the checker reports no errors.
Existing output files are never overwritten unless --force is given.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_lss import normalize_spec  # noqa: E402


def run(cmd):
    print("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    return p.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--name", help="output base name (default: spec file name without .spec.json)")
    ap.add_argument("--outdir", default=".", help="folder for the .lss and .docx (default: current folder)")
    ap.add_argument("--layout", choices=["legacy", "modern"], default="legacy")
    ap.add_argument("--expect-questions", type=int)
    ap.add_argument("--force", action="store_true", help="overwrite existing output files")
    args = ap.parse_args()

    try:
        with open(args.spec, encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        sys.exit("Cannot read spec: %s" % e)

    base = args.name
    if not base:
        base = os.path.basename(args.spec)
        for suffix in (".spec.json", ".json"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
    os.makedirs(args.outdir, exist_ok=True)
    lss = os.path.join(args.outdir, base + ".lss")
    docx = os.path.join(args.outdir, base + ".docx")
    existing = [p for p in (lss, docx) if os.path.exists(p)]
    if existing and not args.force:
        sys.exit("Refusing to overwrite: %s\nAsk the user, then re-run with --force (or choose --name)."
                 % ", ".join(existing))

    py = sys.executable
    if run([py, os.path.join(HERE, "build_lss.py"), args.spec, lss, "--layout", args.layout]) != 0:
        sys.exit("FAILED: build_lss.py (fix the spec errors above and re-run)")

    norm = normalize_spec(spec)
    st = norm.get("settings", {})
    check = [py, os.path.join(HERE, "check_lss.py"), lss]
    n_q = args.expect_questions
    if n_q is None:
        n_q = sum(len(g.get("questions") or []) for g in norm.get("groups", []) if isinstance(g, dict))
    check += ["--expect-questions", str(n_q)]
    if norm.get("_per_question"):
        check.append("--one-question-per-group")
    if st.get("numeric_codes", True) not in (False, "false", "no", 0):
        check.append("--numeric-codes")
    code = run(check)
    if code != 0:
        sys.exit("FAILED: check_lss.py reported errors (fix the spec, then re-run)")

    if run([py, os.path.join(HERE, "build_docx.py"), args.spec, docx]) != 0:
        sys.exit("FAILED: build_docx.py")

    print("\nDONE")
    print("  LimeSurvey file : %s" % os.path.abspath(lss))
    print("  Word file       : %s" % os.path.abspath(docx))
    print("  Spec (keep it)  : %s" % os.path.abspath(args.spec))


if __name__ == "__main__":
    main()
