#!/usr/bin/env python3
"""Recursive zero-PII and release-hygiene verifier for tmsis-hygiene-linter.

Scans every text file in the repository (including .md, .py, .txt, .json, .csv,
.toml, .cff, .yml, .yaml, and LICENSE) for:
  - Unlisted CMS-valid Luhn-10 10-digit NPIs (allows only documented non-CMS-prefix
    sentinel 5200000300, repeated-digit placeholders, and declared synthetic
    unit-test NPIs)
  - SSNs, formatted US phone numbers, unexpected email addresses, US street addresses
  - Local workstation home-directory paths and em/en dashes

Usage:
  python3 verify_zero_pii.py
  python3 verify_zero_pii.py --self-test
  python3 verify_zero_pii.py /path/to/unpacked/release
"""
import argparse
import os
import re
import sys

ALLOW_EMAILS = {"karan@domainfa.com"}
ALLOW_DOCUMENTED_SENTINELS = {"5200000300"}
ALLOW_SYNTHETIC_TEST_NPIS = {"1999999919", "1999999927", "1999999935", "2999999917", "1999999943"}
ALLOW_PLACEHOLDERS = {"0000000000", "1111111111", "8888888888", "9999999999"}

TEXT_EXTENSIONS = (".md", ".py", ".txt", ".json", ".csv", ".toml", ".cff", ".yml", ".yaml")
TEXT_FILENAMES = {"LICENSE"}

LOCAL_PATH_PATTERNS = (
    r"(?:^|[\s\"'`(\[])/home/[A-Za-z0-9._-]+(?:/|\b)",
    r"(?:^|[\s\"'`(\[])/Users/[A-Za-z0-9._-]+(?:/|\b)",
    r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\",
)


def is_valid_cms_npi(tok):
    """Validate 10-digit CMS NPI: leading digit in {1, 2} AND ISO 7812 Luhn-10 with 80840 prefix."""
    if len(tok) != 10 or not tok.isdigit() or tok[0] not in ("1", "2"):
        return False
    digits = [int(c) for c in ("80840" + tok[:9])]
    tot = 0
    for i, d in enumerate(reversed(digits)):
        v = d * 2 if i % 2 == 0 else d
        tot += v - 9 if v > 9 else v
    return ((10 - (tot % 10)) % 10) == int(tok[9])


def scan_text(txt, rel):
    issues = []
    for m in re.finditer(r"\b(\d{10})\b", txt):
        tok = m.group(1)
        if tok in ALLOW_DOCUMENTED_SENTINELS or tok in ALLOW_SYNTHETIC_TEST_NPIS or tok in ALLOW_PLACEHOLDERS:
            continue
        if is_valid_cms_npi(tok):
            issues.append(("CMS_NPI", rel, tok))
    for m in re.finditer(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b", txt):
        issues.append(("SSN", rel, m.group(0)))
    for m in re.finditer(r"(?<!\d)(?:\+1[-.\s]?)?\(?\d{3}\)[-.\s]\d{3}[-.\s]\d{4}\b|\b\d{3}-\d{3}-\d{4}\b", txt):
        issues.append(("PHONE", rel, m.group(0)))
    for m in re.finditer(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", txt):
        if m.group(0).lower() not in ALLOW_EMAILS:
            issues.append(("EMAIL", rel, m.group(0)))
    for m in re.finditer(
        r"\b\d{3,5}\s+(?:[NSEW]\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\s+"
        r"(?:St|Ave|Rd|Blvd|Dr|Ln|Way|Pkwy|Hwy|Street|Avenue|Road|Boulevard|Drive|Lane)\.?\b",
        txt,
    ):
        issues.append(("STREET_ADDR", rel, m.group(0)))
    if "\u2014" in txt:
        issues.append(("EM_DASH", rel, "count=%d" % txt.count("\u2014")))
    if "\u2013" in txt:
        issues.append(("EN_DASH", rel, "count=%d" % txt.count("\u2013")))
    for pat in LOCAL_PATH_PATTERNS:
        for m in re.finditer(pat, txt):
            issues.append(("LOCAL_PATH", rel, m.group(0).strip()))
    return issues


def scan_dir(target_dir):
    issues = []
    files = 0
    for root, dirs, names in os.walk(target_dir):
        if "__pycache__" in root:
            issues.append(("PYCACHE_DIR", os.path.relpath(root, target_dir), root))
            continue
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for fn in sorted(names):
            if fn.endswith((".pyc", ".pyo")):
                issues.append(("BYTECODE_FILE", os.path.relpath(os.path.join(root, fn), target_dir), fn))
                continue
            if not (fn.endswith(TEXT_EXTENSIONS) or fn in TEXT_FILENAMES):
                continue
            fp = os.path.join(root, fn)
            files += 1
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read()
            rel = os.path.relpath(fp, target_dir)
            issues.extend(scan_text(txt, rel))
    return files, issues


def run_self_test():
    canary = (
        "SSN " + "123" + "-45-" + "6789 "
        + "test" + "@" + "invalid.org "
        + "/home/" + "alice/work "
        + "dash" + "\u2014" + "here"
    )
    hits = {kind for kind, _, _ in scan_text(canary, "<canary>")}
    expected = {"SSN", "EMAIL", "LOCAL_PATH", "EM_DASH"}
    clean = "Synthetic check using NPI 1999999919 and sentinel 5200000300 with zero real data."
    clean_hits = scan_text(clean, "<clean>")
    ok = expected.issubset(hits) and len(clean_hits) == 0
    print("SELFTEST hits=%s ok=%s clean_hits=%d" % (sorted(hits), ok, len(clean_hits)))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Verify zero PII, local paths, or em/en dashes.")
    ap.add_argument("target", nargs="?", default="", help="Directory to scan (defaults to script directory)")
    ap.add_argument("--self-test", action="store_true", help="Run canary leak-detection self-test")
    args = ap.parse_args(argv)

    if args.self_test:
        sys.exit(run_self_test())

    target = os.path.abspath(args.target) if args.target else os.path.dirname(os.path.abspath(__file__))
    files, issues = scan_dir(target)
    print("Scanned %d release files | issues=%d" % (files, len(issues)))
    for kind, rel, val in issues:
        print("  [FLAG] %s in %s: %s" % (kind, rel, val))
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
