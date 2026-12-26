#!/usr/bin/env python3
"""Zero-PII pre-flight hygiene linter for HHS OpenData, CMS T-MSIS, and HHS-OIG LEIE releases.

Implements deterministic checks for the six quantified public-data hygiene traps documented
in docs/HHS_OPENDATA_HYGIENE_MEMO_REDACTED.md (Python 3.8+ stdlib only, zero dependencies):

  Trap 1: Undocumented $888,888,888.88/line T-MSIS sentinels & non-Luhn NPIs (HCPCS spending)
  Trap 2: Repeated-digit placeholder NDC inflation (HHS-documented, NDC spending)
  Trap 3: ENRL_START_DT vs ENRL_END_DT deceased-provider anchor trap (enrollment segments)
  Trap 4: State supervising-clinician NPI-1 billing rules (missing SUBMITTING_STATE_CD/CLAIM_TYPE)
  Trap 5: Missing TOTAL_UNITS/CLAIM_TYPE in price ratios & retroactive/appeal fields in revocations
  Trap 6: HHS-OIG LEIE rescinded hardship-waiver trap (WVRSTATE set with WAIVERDATE == '00000000')

Usage:
  python3 tmsis_hygiene_linter.py --self-test
  python3 tmsis_hygiene_linter.py lint-csv --kind hcpcs --input fixtures/hcpcs_sample.csv --json
  python3 tmsis_hygiene_linter.py lint-csv --kind ndc|enrl|rev|leie --input sample.csv --fail-on-issues
"""
import argparse
import csv
import json
import math
import os
import re
import sys

__version__ = "1.0.0"

PLACEHOLDER_NDCS = frozenset([
    "00000000000", "11111111111", "22222222222", "33333333333", "44444444444",
    "55555555555", "66666666666", "77777777777", "88888888888", "99999999999",
])

SENTINEL_LINE_AMOUNTS = (
    888888888.88,
    999999999.99,
    88888888.88,
    99999999.99,
    8888888.88,
    9999999.99,
    888888.88,
    999999.99,
)

INDIVIDUAL_TIME_CPT_MIN_MINUTES = {
    "90837": 53.0,
    "90834": 38.0,
    "90832": 16.0,
    "90838": 53.0,
    "90836": 38.0,
    "90791": 45.0,
    "90792": 45.0,
}

FAR_FUTURE_SENTINEL_YEAR = 2035

REQUIRED_CORE_COLUMNS = {
    "hcpcs": ("HCPCS_CODE", "TOTAL_CLAIM_LINES", "TOTAL_PAID"),
    "ndc": ("NATIONAL_DRUG_CODE", "TOTAL_CLAIM_LINES", "TOTAL_PAID"),
    "enrl": ("ENRL_STATUS_CD", "ENRL_START_DT", "ENRL_END_DT"),
    "rev": ("REVOCATION_EFCTV_DT", "REVOCATION_RSN"),
    "leie": ("EXCLDATE", "REINDATE", "WAIVERDATE", "WVRSTATE"),
}


def is_valid_npi(npi):
    """CMS NPI validation: leading digit in {1, 2} AND ISO 7812 Luhn-10 with 80840 prefix."""
    s = str(npi or "").strip()
    if len(s) != 10 or not s.isdigit() or s[0] not in ("1", "2"):
        return False
    digits = [int(ch) for ch in ("80840" + s[:9])]
    total = 0
    for idx, d in enumerate(reversed(digits)):
        if idx % 2 == 0:
            v = d * 2
            total += v - 9 if v > 9 else v
        else:
            total += d
    return ((10 - (total % 10)) % 10) == int(s[9])


def is_valid_hcpcs(code):
    """Standard 5-character alphanumeric CPT/HCPCS format check."""
    s = str(code or "").strip().upper()
    return bool(re.match(r"^[0-9A-Z]{5}$", s))


def is_placeholder_ndc(ndc):
    """Trap 2: Reject non-11-digit or repeated-digit placeholder NDCs."""
    s = str(ndc or "").strip()
    if len(s) != 11 or not s.isdigit():
        return True
    if s in PLACEHOLDER_NDCS or len(set(s)) == 1:
        return True
    return False


def _parse_money(value):
    s = str(value if value is not None else "").strip().replace(",", "").lstrip("$")
    if not s:
        raise ValueError("empty amount")
    num = float(s)
    if not math.isfinite(num):
        raise ValueError("non-finite amount")
    return num


def _parse_int(value):
    s = str(value if value is not None else "").strip().replace(",", "")
    if not s:
        raise ValueError("empty count")
    return int(s)


def is_sentinel_payment(total_paid, total_claim_lines, single_row_cap=500000000.0):
    """Trap 1: Detect T-MSIS sentinel fill amounts (e.g., $888,888,888.88/line) or >$500M rows."""
    try:
        paid = _parse_money(total_paid)
        lines = _parse_int(total_claim_lines)
    except (TypeError, ValueError):
        return True, "INVALID_NUMERIC_AMOUNT_OR_LINES"
    if paid <= 0.0 or lines <= 0:
        return False, "NONPOSITIVE"
    if paid > single_row_cap:
        return True, "SINGLE_ROW_GT_500M_GLITCH"
    per_line = paid / float(lines)
    for sent in SENTINEL_LINE_AMOUNTS:
        if abs(per_line - sent) <= 2.0:
            return True, "SENTINEL_LINE_AMOUNT_%.2f" % sent
    return False, "OK"


def _ym_int(val):
    s = re.sub(r"[^0-9]", "", str(val or ""))
    if len(s) < 6:
        return None
    y, m = int(s[:4]), int(s[4:6])
    if m < 1 or m > 12:
        return None
    return y * 12 + (m - 1)


def lint_hcpcs_row(row):
    """Check Traps 1 and 4 on a Medicaid HCPCS spending row."""
    issues = []
    bill_npi = str(row.get("BILLING_PROVIDER_NPI_NUM") or "").strip()
    serv_npi = str(row.get("SERVICING_PROVIDER_NPI_NUM") or "").strip()
    code = str(row.get("HCPCS_CODE") or "").strip()
    lines = row.get("TOTAL_CLAIM_LINES")
    paid = row.get("TOTAL_PAID")

    if bill_npi and not is_valid_npi(bill_npi):
        issues.append("TRAP1_INVALID_LUHN_BILLING_NPI")
    if serv_npi and not is_valid_npi(serv_npi):
        issues.append("TRAP1_INVALID_LUHN_SERVICING_NPI")
    if not is_valid_hcpcs(code):
        issues.append("TRAP1_NONSTANDARD_HCPCS_CODE")

    sent, sent_reason = is_sentinel_payment(paid, lines)
    if sent:
        issues.append("TRAP1_TMSIS_SENTINEL_PAYMENT:%s" % sent_reason)

    # Trap 4: group-billed individual time-based behavioral-health code without state/claim-type fields
    if (
        code.upper() in INDIVIDUAL_TIME_CPT_MIN_MINUTES
        and bill_npi
        and serv_npi
        and bill_npi != serv_npi
    ):
        has_state = bool(str(row.get("SUBMITTING_STATE_CD") or "").strip())
        has_ctype = bool(str(row.get("CLAIM_TYPE") or "").strip())
        if not (has_state and has_ctype):
            issues.append("TRAP4_GROUP_BILLED_NPI1_MISSING_STATE_OR_CLAIM_TYPE")

    return {"clean": len(issues) == 0, "issues": issues}


def lint_ndc_row(row):
    """Check Traps 1, 2, and 5 on a Medicaid NDC spending row."""
    issues = []
    ndc = row.get("NATIONAL_DRUG_CODE")
    if is_placeholder_ndc(ndc):
        issues.append("TRAP2_PLACEHOLDER_OR_INVALID_NDC")

    sent, sent_reason = is_sentinel_payment(row.get("TOTAL_PAID"), row.get("TOTAL_CLAIM_LINES"))
    if sent:
        issues.append("TRAP1_TMSIS_SENTINEL_PAYMENT:%s" % sent_reason)

    # Trap 5: unit-price ratio checks require TOTAL_UNITS and CLAIM_TYPE to separate IHS/bundling/90-day fills
    has_units = str(row.get("TOTAL_UNITS") or "").strip() != ""
    has_ctype = str(row.get("CLAIM_TYPE") or "").strip() != ""
    if not has_units:
        issues.append("TRAP5_MISSING_TOTAL_UNITS_FIELD")
    if not has_ctype:
        issues.append("TRAP5_MISSING_CLAIM_TYPE_FIELD")

    return {"clean": len(issues) == 0, "issues": issues}


def lint_enrollment_row(row, claim_month=None):
    """Check Trap 3 (ENRL_START_DT vs ENRL_END_DT for status '80' deceased) & far-future sentinels."""
    issues = []
    status = str(row.get("ENRL_STATUS_CD") or "").strip()
    start_dt = str(row.get("ENRL_START_DT") or "").strip()
    end_dt = str(row.get("ENRL_END_DT") or "").strip()

    end_year = None
    m_yr = re.match(r"^(\d{4})", re.sub(r"[^0-9]", "", end_dt))
    if m_yr:
        end_year = int(m_yr.group(1))
    if end_year is not None and end_year >= FAR_FUTURE_SENTINEL_YEAR:
        issues.append("TRAP3_FAR_FUTURE_SENTINEL_ENRL_END_DT")

    anchor_dt = None
    if status == "80":
        # Must anchor on ENRL_END_DT (death/termination date), NOT ENRL_START_DT
        if not end_dt or end_dt.upper() == "NULL":
            issues.append("TRAP3_DECEASED_STATUS_80_MISSING_ENRL_END_DT")
        else:
            anchor_dt = end_dt
            if claim_month:
                cm = _ym_int(claim_month)
                em = _ym_int(end_dt)
                sm = _ym_int(start_dt)
                if cm is not None and sm is not None and em is not None and sm <= cm <= em:
                    issues.append("TRAP3_PRE_DEATH_CLAIM_DO_NOT_ANCHOR_ON_ENRL_START_DT")
    return {"clean": len(issues) == 0, "recommended_anchor_dt": anchor_dt, "issues": issues}


def lint_revocation_row(row):
    """Check Trap 5 on CMS Medicare Revoked Providers rows (notice date & appeal exhaustion)."""
    issues = []
    eff_dt = str(row.get("REVOCATION_EFCTV_DT") or "").strip()
    notice_dt = str(row.get("REVOCATION_NOTICE_DT") or "").strip()
    appeal_exhausted = str(row.get("APPEAL_EXHAUSTED") or "").strip().upper()
    reason = str(row.get("REVOCATION_RSN") or "").strip().upper()

    if not notice_dt:
        issues.append("TRAP5_MISSING_REVOCATION_NOTICE_DT")
    if appeal_exhausted not in ("Y", "YES", "TRUE", "1"):
        issues.append("TRAP5_APPEAL_EXHAUSTION_UNCONFIRMED")
    if ("424.535(A)(5)" in reason or "424.535(A)(3)" in reason) and not notice_dt:
        issues.append("TRAP5_RETROACTIVE_AUTHORITY_REQUIRES_NOTICE_DT")
    if not eff_dt:
        issues.append("TRAP5_MISSING_REVOCATION_EFCTV_DT")

    return {"clean": len(issues) == 0, "issues": issues}


def lint_leie_row(row):
    """Check Trap 6 on HHS-OIG LEIE (UPDATED.csv): WVRSTATE set while WAIVERDATE=='00000000'."""
    issues = []
    reindate = str(row.get("REINDATE") or "").strip()
    waiverdate = str(row.get("WAIVERDATE") or "").strip()
    wvrstate = str(row.get("WVRSTATE") or "").strip()
    excldate = str(row.get("EXCLDATE") or "").strip()
    npi = str(row.get("NPI") or "").strip()

    if npi and npi != "0000000000" and not is_valid_npi(npi):
        issues.append("TRAP1_INVALID_LUHN_LEIE_NPI")
    if reindate not in ("", "00000000"):
        issues.append("LEIE_REINSTATED_SUPPRESS_FLAG")
    if waiverdate not in ("", "00000000"):
        issues.append("LEIE_ACTIVE_WAIVER_SUPPRESS_FLAG")
    elif wvrstate != "":
        issues.append("TRAP6_RESCINDED_WAIVER_WVRSTATE_WITH_ZERO_WAIVERDATE")
    if not excldate or len(re.sub(r"[^0-9]", "", excldate)) != 8:
        issues.append("LEIE_INVALID_EXCLDATE")

    return {
        "clean": len(issues) == 0,
        "safe_for_automated_post_excl_flag": (len(issues) == 0),
        "issues": issues,
    }


LINTERS = {
    "hcpcs": lint_hcpcs_row,
    "ndc": lint_ndc_row,
    "enrl": lint_enrollment_row,
    "rev": lint_revocation_row,
    "leie": lint_leie_row,
}


def lint_csv(kind, path, max_sample_issues=50):
    """Lint a CSV file against the trap rules for `kind` and return a JSON-serializable report."""
    if kind not in LINTERS:
        raise ValueError("Unsupported kind: %s" % kind)
    fn = LINTERS[kind]
    total = 0
    flagged = 0
    issue_counts = {}
    flagged_rows = []
    truncated = False
    schema_warnings = []

    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        rdr = csv.DictReader(f)
        if not rdr.fieldnames:
            raise ValueError("CSV file is empty or missing a header row")
        present = set(col.strip() for col in rdr.fieldnames if col)
        for req in REQUIRED_CORE_COLUMNS.get(kind, ()):
            if req not in present:
                schema_warnings.append("MISSING_EXPECTED_COLUMN:%s" % req)

        for row_num, row in enumerate(rdr, start=2):
            total += 1
            if kind == "enrl":
                cm = str(row.get("CLAIM_MONTH") or "").strip() or None
                res = fn(row, claim_month=cm)
            else:
                res = fn(row)
            if not res["clean"]:
                flagged += 1
                for iss in res["issues"]:
                    issue_counts[iss] = issue_counts.get(iss, 0) + 1
                if len(flagged_rows) < max_sample_issues:
                    entry = {"row_number": row_num, "issues": res["issues"]}
                    if kind == "enrl" and res.get("recommended_anchor_dt"):
                        entry["recommended_anchor_dt"] = res["recommended_anchor_dt"]
                    flagged_rows.append(entry)
                else:
                    truncated = True

    return {
        "version": __version__,
        "kind": kind,
        "input": path,
        "rows_scanned": total,
        "rows_with_issues": flagged,
        "rows_clean": total - flagged,
        "schema_warnings": schema_warnings,
        "issue_counts": issue_counts,
        "flagged_rows": flagged_rows,
        "flagged_rows_truncated": truncated,
    }


def run_self_test():
    """Run deterministic smoke checks using ONLY non-assigned synthetic Luhn-valid NPIs."""
    syn_biller = "2999999917"
    syn_servicer = "1999999919"
    checks = [
        ("TRAP1_sentinel_caught", not lint_hcpcs_row({"BILLING_PROVIDER_NPI_NUM": syn_biller, "SERVICING_PROVIDER_NPI_NUM": "5200000300", "HCPCS_CODE": "20", "TOTAL_CLAIM_LINES": 8403, "TOTAL_PAID": 7469333333258.64})["clean"]),
        ("TRAP1_clean_hcpcs_ok", lint_hcpcs_row({"BILLING_PROVIDER_NPI_NUM": syn_biller, "SERVICING_PROVIDER_NPI_NUM": syn_servicer, "HCPCS_CODE": "99214", "TOTAL_CLAIM_LINES": 100, "TOTAL_PAID": 10000.0})["clean"]),
        ("TRAP2_placeholder_ndc_caught", not lint_ndc_row({"NATIONAL_DRUG_CODE": "88888888888", "TOTAL_CLAIM_LINES": 100, "TOTAL_PAID": 5e9, "TOTAL_UNITS": 100, "CLAIM_TYPE": "FFS"})["clean"]),
        ("TRAP2_clean_ndc_ok", lint_ndc_row({"NATIONAL_DRUG_CODE": "00093005801", "TOTAL_CLAIM_LINES": 100, "TOTAL_PAID": 1000.0, "TOTAL_UNITS": 3000, "CLAIM_TYPE": "FFS"})["clean"]),
        ("TRAP3_deceased_anchor_enrl_end", lint_enrollment_row({"ENRL_STATUS_CD": "80", "ENRL_START_DT": "2015-01-01", "ENRL_END_DT": "2023-06-15"}, claim_month="2022-05")["recommended_anchor_dt"] == "2023-06-15"),
        ("TRAP3_far_future_sentinel_caught", not lint_enrollment_row({"ENRL_STATUS_CD": "03", "ENRL_START_DT": "2018-01-01", "ENRL_END_DT": "2382-12-31"})["clean"]),
        ("TRAP4_group_npi1_missing_state_caught", not lint_hcpcs_row({"BILLING_PROVIDER_NPI_NUM": syn_biller, "SERVICING_PROVIDER_NPI_NUM": syn_servicer, "HCPCS_CODE": "90837", "TOTAL_CLAIM_LINES": 500, "TOTAL_PAID": 50000.0})["clean"]),
        ("TRAP5_missing_notice_appeal_caught", not lint_revocation_row({"REVOCATION_EFCTV_DT": "2024-06-04", "REVOCATION_RSN": "42 CFR 424.535(a)(5)"})["clean"]),
        ("TRAP6_rescinded_wvrstate_caught", not lint_leie_row({"NPI": syn_servicer, "EXCLDATE": "20160120", "REINDATE": "00000000", "WAIVERDATE": "00000000", "WVRSTATE": "NM"})["safe_for_automated_post_excl_flag"]),
        ("TRAP6_clean_leie_ok", lint_leie_row({"NPI": syn_servicer, "EXCLDATE": "20170620", "REINDATE": "00000000", "WAIVERDATE": "00000000", "WVRSTATE": ""})["safe_for_automated_post_excl_flag"]),
    ]
    passed = sum(1 for _, ok in checks if ok)
    for nm, ok in checks:
        print("  [%s] %s" % ("PASS" if ok else "FAIL", nm))
    print("SELF-TEST: %d/%d passed" % (passed, len(checks)))
    return 0 if passed == len(checks) else 1


def build_parser():
    ap = argparse.ArgumentParser(
        prog="tmsis-lint",
        description="Pre-flight linter for 6 HHS/T-MSIS/LEIE public-data hygiene traps (zero-PII, stdlib only).",
    )
    ap.add_argument("--version", action="version", version="tmsis-hygiene-linter %s" % __version__)
    ap.add_argument("--self-test", action="store_true", help="Run built-in smoke checks on synthetic fixtures")
    sub = ap.add_subparsers(dest="cmd")

    p_lint = sub.add_parser("lint-csv", help="Lint a CSV file against trap rules")
    p_lint.add_argument("--kind", choices=sorted(LINTERS.keys()), required=True, help="Input CSV schema kind")
    p_lint.add_argument("--input", required=True, help="Path to CSV file")
    p_lint.add_argument("--json", action="store_true", help="Emit JSON report to stdout (enabled by default)")
    p_lint.add_argument("--json-out", default="", help="Optional path to also write the JSON report")
    p_lint.add_argument("--max-sample-issues", type=int, default=50, help="Max flagged rows included in report")
    p_lint.add_argument(
        "--fail-on-issues",
        action="store_true",
        help="Exit with code 1 when one or more rows are flagged (useful in CI)",
    )
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)

    if args.self_test:
        sys.exit(run_self_test())
    if args.cmd == "lint-csv":
        if not os.path.isfile(args.input):
            sys.stderr.write(json.dumps({"error": "Input file not found", "input": args.input}) + "\n")
            sys.exit(2)
        if args.max_sample_issues < 0:
            sys.stderr.write(json.dumps({"error": "--max-sample-issues must be >= 0"}) + "\n")
            sys.exit(2)
        try:
            report = lint_csv(args.kind, args.input, max_sample_issues=args.max_sample_issues)
        except (OSError, ValueError) as exc:
            sys.stderr.write(json.dumps({"error": str(exc), "input": args.input}) + "\n")
            sys.exit(2)

        payload = json.dumps(report, indent=2)
        if args.json_out:
            out_dir = os.path.dirname(os.path.abspath(args.json_out))
            if out_dir and not os.path.exists(out_dir):
                os.makedirs(out_dir, exist_ok=True)
            with open(args.json_out, "w", encoding="utf-8") as f:
                f.write(payload + "\n")
        print(payload)
        if args.fail_on_issues and report["rows_with_issues"] > 0:
            sys.exit(1)
        sys.exit(0)

    ap.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()
