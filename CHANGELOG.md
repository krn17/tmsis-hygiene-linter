# Changelog

All notable changes to `tmsis-hygiene-linter` are documented in this file.

## [1.0.0] - 2026-12-25

Initial public open-source MIT release packaging the December 2026 audit of 325.6 million public federal healthcare records into a zero-PII, zero-dependency Python 3.8+ toolkit.

### Added
- Standalone Python 3.8+ stdlib linter (`tmsis_hygiene_linter.py`) implementing deterministic checks for all 6 verified public-data hygiene traps:
  - Trap 1: Undocumented `$888,888,888.88/line` T-MSIS sentinels, `> $500M` rows, non-Luhn NPIs, and non-standard HCPCS codes.
  - Trap 2: Repeated-digit placeholder NDC detection (credited verbatim to HHS official NDC caveats).
  - Trap 3: `ENRL_START_DT` vs `ENRL_END_DT` deceased-provider (`ENRL_STATUS_CD = '80'`) anchor guidance and far-future sentinel end-date detection (`>= 2035`).
  - Trap 4: Group-billed individual time-based behavioral-health `NPI-1` rows missing `SUBMITTING_STATE_CD` or `CLAIM_TYPE`.
  - Trap 5: Missing `TOTAL_UNITS`/`CLAIM_TYPE` on NDC price checks and missing `REVOCATION_NOTICE_DT` / appeal-exhaustion confirmation on CMS Medicare revocation rows.
  - Trap 6: HHS-OIG LEIE rescinded hardship-waiver detection (`WVRSTATE` retained with `WAIVERDATE == '00000000'`).
- CLI flags `--version`, `--self-test`, `lint-csv --kind {hcpcs,ndc,enrl,rev,leie} --input <csv>`, `--json`, `--json-out <path>`, `--fail-on-issues`, and bounded `--max-sample-issues`.
- UTF-8 BOM-safe CSV reading (`utf-8-sig`), finite float validation (`math.isfinite`), optional `$`/`,` normalization on currency fields, `CLAIM_MONTH` support for `enrl` CSVs, and core header `schema_warnings`.
- Synthetic demo fixtures for all 5 supported schemas under `fixtures/`.
- Expanded `unittest` suite (`test_tmsis_hygiene_linter.py`) covering Python 3.8 AST compatibility, all 6 traps, positive and negative test fixtures, fixture smoke checks, and subprocess CLI end-to-end tests.
- Recursive zero-PII and formatting verifier (`verify_zero_pii.py`) scanning every text file in the repo including `.toml`, `.cff`, `.yml`, `.yaml`, and `LICENSE`.
- Packaging and scholarly citation files: `LICENSE` (MIT), `pyproject.toml`, `CITATION.cff` (1.2.0), `ZENODO_METADATA.json`, `SECURITY.md`, `.github/workflows/ci.yml`, and `SHA256SUMS.txt`.
- Provider-redacted technical memo (`docs/HHS_OPENDATA_HYGIENE_MEMO_REDACTED.md`).
