#!/usr/bin/env python3
"""Unit tests, positive and negative test fixtures, fixture checks, and CLI E2E tests.

Uses EXCLUSIVELY synthetic, non-assigned Luhn-valid NPIs verified absent from HHS-OIG LEIE
and NPPES cache (zero real provider names, zero real NPIs, zero PII/PHI).

Run:
  python3 -m unittest -v test_tmsis_hygiene_linter.py
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest

import tmsis_hygiene_linter as linter

HERE = os.path.dirname(os.path.abspath(__file__))
LINTER_PATH = os.path.join(HERE, "tmsis_hygiene_linter.py")
FIXTURES_DIR = os.path.join(HERE, "fixtures")

# Verified Luhn-valid synthetic NPIs (absent from LEIE and NPPES)
SYN_NPI1_A = "1999999919"
SYN_NPI1_B = "1999999927"
SYN_NPI1_C = "1999999935"
SYN_NPI1_D = "1999999943"
SYN_NPI2_ORG = "2999999917"
BAD_SENTINEL_NPI = "5200000300"


class TestTMSISHygieneLinter(unittest.TestCase):
    def test_py38_ast_compatible_all_modules(self):
        for fn in sorted(os.listdir(HERE)):
            if fn.endswith(".py"):
                path = os.path.join(HERE, fn)
                with open(path, "r", encoding="utf-8") as f:
                    ast.parse(f.read(), filename=path, feature_version=(3, 8))

    def test_luhn_validator_accepts_synthetic_and_rejects_invalid(self):
        for good in (SYN_NPI1_A, SYN_NPI1_B, SYN_NPI1_C, SYN_NPI1_D, SYN_NPI2_ORG):
            self.assertTrue(linter.is_valid_npi(good), good)
        for bad in (BAD_SENTINEL_NPI, "1999999918", "3999999917", "12345", ""):
            self.assertFalse(linter.is_valid_npi(bad), bad)

    def test_trap1_catches_888m_sentinel_and_non_luhn_npi(self):
        row = {
            "BILLING_PROVIDER_NPI_NUM": SYN_NPI2_ORG,
            "SERVICING_PROVIDER_NPI_NUM": BAD_SENTINEL_NPI,
            "HCPCS_CODE": "20",
            "TOTAL_CLAIM_LINES": 8403,
            "TOTAL_PAID": 7469333333258.64,
        }
        res = linter.lint_hcpcs_row(row)
        self.assertFalse(res["clean"])
        self.assertIn("TRAP1_INVALID_LUHN_SERVICING_NPI", res["issues"])
        self.assertIn("TRAP1_NONSTANDARD_HCPCS_CODE", res["issues"])
        self.assertTrue(any(x.startswith("TRAP1_TMSIS_SENTINEL_PAYMENT") for x in res["issues"]))

    def test_trap1_catches_sub_500m_sentinel_and_non_finite_values(self):
        res_sent = linter.lint_hcpcs_row({
            "BILLING_PROVIDER_NPI_NUM": SYN_NPI2_ORG,
            "SERVICING_PROVIDER_NPI_NUM": SYN_NPI1_A,
            "HCPCS_CODE": "99214",
            "TOTAL_CLAIM_LINES": 1,
            "TOTAL_PAID": 8888888.88,
        })
        self.assertFalse(res_sent["clean"])
        self.assertIn("TRAP1_TMSIS_SENTINEL_PAYMENT:SENTINEL_LINE_AMOUNT_8888888.88", res_sent["issues"])

        for bad_paid in ("NaN", "inf", "not-a-number"):
            sent, reason = linter.is_sentinel_payment(bad_paid, 10)
            self.assertTrue(sent)
            self.assertEqual(reason, "INVALID_NUMERIC_AMOUNT_OR_LINES")

    def test_trap1_clean_valid_hcpcs_and_formatted_currency_pass(self):
        row = {
            "BILLING_PROVIDER_NPI_NUM": SYN_NPI2_ORG,
            "SERVICING_PROVIDER_NPI_NUM": SYN_NPI1_A,
            "HCPCS_CODE": "99214",
            "TOTAL_CLAIM_LINES": "250",
            "TOTAL_PAID": "$27,500.00",
        }
        res = linter.lint_hcpcs_row(row)
        self.assertTrue(res["clean"])
        self.assertEqual(res["issues"], [])

    def test_trap2_catches_repeated_digit_placeholder_ndcs(self):
        for ph in ("00000000000", "88888888888", "99999999999", "12345", "00093-0058-01"):
            res = linter.lint_ndc_row({
                "NATIONAL_DRUG_CODE": ph,
                "TOTAL_CLAIM_LINES": 10,
                "TOTAL_PAID": 100.0,
                "TOTAL_UNITS": 100,
                "CLAIM_TYPE": "FFS",
            })
            self.assertFalse(res["clean"])
            self.assertIn("TRAP2_PLACEHOLDER_OR_INVALID_NDC", res["issues"])

    def test_trap2_clean_valid_11digit_ndc_with_metadata_passes(self):
        res = linter.lint_ndc_row({
            "NATIONAL_DRUG_CODE": "00093005801",
            "TOTAL_CLAIM_LINES": 120,
            "TOTAL_PAID": 2400.00,
            "TOTAL_UNITS": 3600,
            "CLAIM_TYPE": "FFS",
        })
        self.assertTrue(res["clean"])

    def test_trap3_deceased_provider_anchor_and_far_future_sentinel(self):
        res = linter.lint_enrollment_row(
            {"ENRL_STATUS_CD": "80", "ENRL_START_DT": "2012-03-01", "ENRL_END_DT": "2023-08-14"},
            claim_month="2021-10",
        )
        self.assertEqual(res["recommended_anchor_dt"], "2023-08-14")
        self.assertIn("TRAP3_PRE_DEATH_CLAIM_DO_NOT_ANCHOR_ON_ENRL_START_DT", res["issues"])

        res_missing = linter.lint_enrollment_row(
            {"ENRL_STATUS_CD": "80", "ENRL_START_DT": "2015-05-01", "ENRL_END_DT": ""}
        )
        self.assertFalse(res_missing["clean"])
        self.assertIn("TRAP3_DECEASED_STATUS_80_MISSING_ENRL_END_DT", res_missing["issues"])

        res_ff = linter.lint_enrollment_row(
            {"ENRL_STATUS_CD": "03", "ENRL_START_DT": "2018-01-01", "ENRL_END_DT": "2382-12-31"}
        )
        self.assertFalse(res_ff["clean"])
        self.assertIn("TRAP3_FAR_FUTURE_SENTINEL_ENRL_END_DT", res_ff["issues"])

    def test_trap3_clean_normal_active_enrollment_passes(self):
        res = linter.lint_enrollment_row(
            {"ENRL_STATUS_CD": "03", "ENRL_START_DT": "2020-01-01", "ENRL_END_DT": "2025-12-31"}
        )
        self.assertTrue(res["clean"])

    def test_trap4_group_billed_behavioral_health_npi1_requires_state_and_claim_type(self):
        res_missing = linter.lint_hcpcs_row({
            "BILLING_PROVIDER_NPI_NUM": SYN_NPI2_ORG,
            "SERVICING_PROVIDER_NPI_NUM": SYN_NPI1_A,
            "HCPCS_CODE": "90837",
            "TOTAL_CLAIM_LINES": 1200,
            "TOTAL_PAID": 120000.0,
        })
        self.assertFalse(res_missing["clean"])
        self.assertIn("TRAP4_GROUP_BILLED_NPI1_MISSING_STATE_OR_CLAIM_TYPE", res_missing["issues"])

        # Clean control 1: state + claim_type present passes
        res_with_meta = linter.lint_hcpcs_row({
            "BILLING_PROVIDER_NPI_NUM": SYN_NPI2_ORG,
            "SERVICING_PROVIDER_NPI_NUM": SYN_NPI1_A,
            "HCPCS_CODE": "90837",
            "TOTAL_CLAIM_LINES": 1200,
            "TOTAL_PAID": 120000.0,
            "SUBMITTING_STATE_CD": "IN",
            "CLAIM_TYPE": "FFS",
        })
        self.assertTrue(res_with_meta["clean"])

        # Clean control 2: solo billing (billing == servicing) passes
        res_solo = linter.lint_hcpcs_row({
            "BILLING_PROVIDER_NPI_NUM": SYN_NPI1_A,
            "SERVICING_PROVIDER_NPI_NUM": SYN_NPI1_A,
            "HCPCS_CODE": "90837",
            "TOTAL_CLAIM_LINES": 120,
            "TOTAL_PAID": 12000.0,
        })
        self.assertTrue(res_solo["clean"])

    def test_trap5_ndc_missing_units_and_revocation_missing_notice_appeal(self):
        ndc_res = linter.lint_ndc_row({
            "NATIONAL_DRUG_CODE": "00093005801",
            "TOTAL_CLAIM_LINES": 10,
            "TOTAL_PAID": 5000.0,
        })
        self.assertIn("TRAP5_MISSING_TOTAL_UNITS_FIELD", ndc_res["issues"])
        self.assertIn("TRAP5_MISSING_CLAIM_TYPE_FIELD", ndc_res["issues"])

        rev_bad = linter.lint_revocation_row({
            "REVOCATION_EFCTV_DT": "2024-06-04",
            "REVOCATION_RSN": "42 CFR 424.535(a)(5)",
        })
        self.assertFalse(rev_bad["clean"])
        self.assertIn("TRAP5_MISSING_REVOCATION_NOTICE_DT", rev_bad["issues"])
        self.assertIn("TRAP5_APPEAL_EXHAUSTION_UNCONFIRMED", rev_bad["issues"])
        self.assertIn("TRAP5_RETROACTIVE_AUTHORITY_REQUIRES_NOTICE_DT", rev_bad["issues"])

        # Clean control: revocation with notice date and exhausted appeal passes
        rev_ok = linter.lint_revocation_row({
            "REVOCATION_EFCTV_DT": "2024-06-04",
            "REVOCATION_NOTICE_DT": "2024-11-15",
            "APPEAL_EXHAUSTED": "Y",
            "REVOCATION_RSN": "42 CFR 424.535(a)(5)",
        })
        self.assertTrue(rev_ok["clean"])

    def test_trap6_catches_rescinded_waiver_wvrstate_with_zero_waiverdate(self):
        res = linter.lint_leie_row({
            "NPI": SYN_NPI1_B,
            "EXCLDATE": "20160120",
            "REINDATE": "00000000",
            "WAIVERDATE": "00000000",
            "WVRSTATE": "NM",
        })
        self.assertFalse(res["safe_for_automated_post_excl_flag"])
        self.assertIn("TRAP6_RESCINDED_WAIVER_WVRSTATE_WITH_ZERO_WAIVERDATE", res["issues"])

        # Reinstated and active-waiver suppressions
        res_rein = linter.lint_leie_row({
            "NPI": SYN_NPI1_D,
            "EXCLDATE": "20150110",
            "REINDATE": "20210220",
            "WAIVERDATE": "00000000",
            "WVRSTATE": "",
        })
        self.assertIn("LEIE_REINSTATED_SUPPRESS_FLAG", res_rein["issues"])

        res_act = linter.lint_leie_row({
            "NPI": SYN_NPI1_C,
            "EXCLDATE": "20180315",
            "REINDATE": "00000000",
            "WAIVERDATE": "20190401",
            "WVRSTATE": "TX",
        })
        self.assertIn("LEIE_ACTIVE_WAIVER_SUPPRESS_FLAG", res_act["issues"])

        # Clean control: genuinely un-waived, un-reinstated LEIE row is clean for review
        res_ok = linter.lint_leie_row({
            "NPI": SYN_NPI1_B,
            "EXCLDATE": "20170620",
            "REINDATE": "00000000",
            "WAIVERDATE": "00000000",
            "WVRSTATE": "",
        })
        self.assertTrue(res_ok["safe_for_automated_post_excl_flag"])

    def test_csv_utf8_bom_and_schema_warning(self):
        content = (
            "BILLING_PROVIDER_NPI_NUM,SERVICING_PROVIDER_NPI_NUM,HCPCS_CODE,TOTAL_CLAIM_LINES,TOTAL_PAID\n"
            "%s,%s,99214,50,5500.00\n"
            "%s,%s,20,8403,7469333333258.64\n"
        ) % (SYN_NPI2_ORG, SYN_NPI1_A, SYN_NPI2_ORG, BAD_SENTINEL_NPI)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", suffix=".csv", delete=False) as tf:
            tf.write(content)
            tmp_path = tf.name
        try:
            report = linter.lint_csv("hcpcs", tmp_path)
            self.assertEqual(report["rows_scanned"], 2)
            self.assertEqual(report["rows_clean"], 1)
            self.assertEqual(report["rows_with_issues"], 1)
            self.assertEqual(report["schema_warnings"], [])
        finally:
            os.unlink(tmp_path)

    def test_all_five_bundled_fixtures_match_expected_counts(self):
        expected = {
            "hcpcs": ("hcpcs_sample.csv", 4, 2, 2),
            "ndc": ("ndc_sample.csv", 4, 1, 3),
            "enrl": ("enrl_sample.csv", 4, 1, 3),
            "rev": ("rev_sample.csv", 3, 1, 2),
            "leie": ("leie_sample.csv", 5, 1, 4),
        }
        for kind, (fn, total, clean, flagged) in expected.items():
            path = os.path.join(FIXTURES_DIR, fn)
            self.assertTrue(os.path.isfile(path), path)
            report = linter.lint_csv(kind, path)
            self.assertEqual(report["rows_scanned"], total, kind)
            self.assertEqual(report["rows_clean"], clean, kind)
            self.assertEqual(report["rows_with_issues"], flagged, kind)
            self.assertEqual(report["schema_warnings"], [], kind)

    def test_cli_self_test_and_json_output_and_exit_codes(self):
        p_self = subprocess.run(
            [sys.executable, LINTER_PATH, "--self-test"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p_self.returncode, 0, p_self.stdout + p_self.stderr)
        self.assertIn("10/10 passed", p_self.stdout)

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
            json_out = tf.name
        try:
            fx = os.path.join(FIXTURES_DIR, "hcpcs_sample.csv")
            p_ok = subprocess.run(
                [sys.executable, LINTER_PATH, "lint-csv", "--kind", "hcpcs", "--input", fx, "--json", "--json-out", json_out],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
            parsed = json.loads(p_ok.stdout)
            self.assertEqual(parsed["rows_with_issues"], 2)
            with open(json_out, "r", encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(parsed, saved)

            p_fail = subprocess.run(
                [sys.executable, LINTER_PATH, "lint-csv", "--kind", "hcpcs", "--input", fx, "--json", "--fail-on-issues"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_fail.returncode, 1)

            p_missing = subprocess.run(
                [sys.executable, LINTER_PATH, "lint-csv", "--kind", "hcpcs", "--input", os.path.join(HERE, "does_not_exist.csv")],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_missing.returncode, 2)
        finally:
            if os.path.exists(json_out):
                os.unlink(json_out)


if __name__ == "__main__":
    unittest.main()
