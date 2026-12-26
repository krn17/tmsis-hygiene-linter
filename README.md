# TMSIS Hygiene Linter (`v1.0.0`, MIT License, Zero-PII)

A standalone, zero-dependency Python 3.8+ pre-flight linter for six quantified public-data hygiene traps discovered across **325.6 million public federal healthcare records** (`opendata.hhs.gov`, `data.medicaid.gov`, HHS-OIG LEIE, CMS Medicare Revocations, CMS NADAC 2024, and CMS NPPES API v2.1).

## 1-Click Quickstart (No Installation Required)

```bash
python3 tmsis_hygiene_linter.py --self-test
python3 -m unittest -v test_tmsis_hygiene_linter.py
python3 verify_zero_pii.py
python3 tmsis_hygiene_linter.py lint-csv --kind hcpcs --input fixtures/hcpcs_sample.csv --json
```

Optional editable or wheel install (exposes the `tmsis-lint` CLI):

```bash
pip install .
tmsis-lint --version
tmsis-lint lint-csv --kind leie --input fixtures/leie_sample.csv --json
```

To fail a CI step when any row triggers a hygiene flag, add `--fail-on-issues` (exits `1` if `rows_with_issues > 0`, `0` if clean, `2` on invalid input). Add `--json-out report.json` to persist the JSON report to disk.

## Demo All 5 Bundled Synthetic Fixtures

Every file in `fixtures/` uses exclusively synthetic, non-assigned Luhn-valid NPIs and demonstrates both flagged traps and clean synthetic validation fixtures:

| Schema (`--kind`) | Fixture | Expected Counts |
| :--- | :--- | :--- |
| `hcpcs` | `fixtures/hcpcs_sample.csv` | `4` scanned, `2` clean, `2` flagged (Trap 1 sentinel + Trap 4 missing state/claim type) |
| `ndc` | `fixtures/ndc_sample.csv` | `4` scanned, `1` clean, `3` flagged (Trap 2 placeholder/short NDC + Trap 5 missing units/claim type) |
| `enrl` | `fixtures/enrl_sample.csv` | `4` scanned, `1` clean, `3` flagged (Trap 3 deceased anchor + missing end date + `2382-12-31` sentinel) |
| `rev` | `fixtures/rev_sample.csv` | `3` scanned, `1` clean, `2` flagged (Trap 5 missing notice date + unconfirmed appeal exhaustion) |
| `leie` | `fixtures/leie_sample.csv` | `5` scanned, `1` clean, `4` flagged (Trap 6 rescinded waiver + active waiver + reinstated + non-Luhn NPI) |

```bash
for pair in hcpcs:hcpcs_sample.csv ndc:ndc_sample.csv enrl:enrl_sample.csv rev:rev_sample.csv leie:leie_sample.csv; do
  kind="${pair%%:*}"
  file="${pair##*:}"
  python3 tmsis_hygiene_linter.py lint-csv --kind "$kind" --input "fixtures/$file" --json
done
```

## Exact Verified Scope (December 2026 Audit)

- **Medicaid Provider Spending by HCPCS (`2026-02-09`):** `238,015,729` rows scanned for OIG LEIE and CMS Medicare-revoked NPIs (`497,874` matched rows), plus `13,547,529` national cells with `TOTAL_PAID >= $10,000/month`.
- **Medicaid Provider Spending by NDC (`2026-07-24`):** `21,515,000` rows (`$20.42T` unfiltered raw vs `$40.27B` clean valid 11-digit NDC spend), paired with `32,881` CMS **NADAC 2024** benchmarks.
- **Medicaid Provider Enrollment Segments (`2026-07-24`):** `65,970,112` state enrollment segments covering `4,416,626` distinct NPIs across 54 states and territories.
- **Federal Exclusion & Revocation Registries:** HHS-OIG LEIE (`UPDATED.csv`, Dec 20, 2026; `84,316` rows, `8,936` valid NPIs) and CMS Revoked Medicare Providers (`2026-03-02`; `7,547` rows, `6,451` NPIs).
- **Pre-Audit Calibration:** `4/4` (`100.0%`) planted recall, `0/9` (`0.0%`) synthetic false positives, `0/12` (`0.0%`) live institutional/artifact false positives.
- **50-State T-MSIS OIG LEIE Closure Scorecard:** `677` open `03 ACTIVE` pre-2024 un-reinstated LEIE NPI-state pairs (`415` in four `0.0%`-termination states; `262` in 15 active-reporting states, with `0 / 262` showing 2024 spending above the `>= 12` suppression floor).

## Six Hygiene Traps Implemented

1. **Undocumented `$888,888,888.88/line` T-MSIS Sentinels (`2026-02-09` HCPCS):** `122` rows `> $500M` summing to `$20.38T`; top row (`HCPCS='20'`, non-CMS placeholder ID `5200000300` failing the CMS `[12]` leading-digit rule, `8,403` lines) equals `$7,469,333,333,258.64` exact.
2. **Repeated-Digit Placeholder NDCs (`2026-07-24` NDC, HHS-documented):** `5.25%` of rows drive `99.80%` of unfiltered spending (`$20.42T` raw vs `$40.27B` clean). Credited verbatim to `medicaid-provider-spending-ndc_official_caveats.txt`.
3. **`ENRL_START_DT` vs `ENRL_END_DT` Deceased-Provider Trap (`2026-07-24` Enrollment):** Across `158,395` status `'80'` rows, anchoring on `ENRL_END_DT` cuts false post-death flags (`>= $50k`) from `7` (`$2.74M`) to `0`; also catches far-future sentinel end dates (`>= 2035`).
4. **State Supervising-Clinician `NPI-1` Rules (HCPCS):** Flags group-billed individual `NPI-1` behavioral-health time codes missing `SUBMITTING_STATE_CD` or `CLAIM_TYPE` before computing hours/day.
5. **Missing `TOTAL_UNITS`/`CLAIM_TYPE` & Retroactive/Appeal Fields (NDC & Revocations):** Prevents IHS/Tribal encounter rates, Maryland HSCRC bundling, 90-day fills, retroactive `42 CFR 424.535(g)` dates, and pending DAB appeals (`42 CFR 455.416(c)`) from being misread.
6. **OIG LEIE Rescinded Hardship Waiver (`UPDATED.csv`, Dec 2026):** `1 / 84,316` row zeroes `WAIVERDATE` to `00000000` while retaining `WVRSTATE = 'NM'`, causing naive scripts to falsely flag historically waived rural care.

## Repository Contents

- `tmsis_hygiene_linter.py`: Python 3.8+ stdlib linter CLI (`--self-test`, `lint-csv`, `--json`, `--json-out`, `--fail-on-issues`, `--version`).
- `test_tmsis_hygiene_linter.py`: `unittest` suite covering Python 3.8 AST compatibility, all 6 traps, positive and negative test fixtures, fixture checks, and CLI exit codes.
- `fixtures/`: Small 100% synthetic CSV demos for `hcpcs`, `ndc`, `enrl`, `rev`, and `leie`.
- `verify_zero_pii.py`: Recursive verifier checking every text file for unexpected NPIs, SSNs, phone numbers, emails, street addresses, local paths, em/en dashes, and internal tracking tags.
- `docs/HHS_OPENDATA_HYGIENE_MEMO_REDACTED.md`: Provider-redacted technical memo with the 6-trap matrix, 50-state closure scorecard, two anonymized control summaries, and five portal fixes.
- `LICENSE`, `pyproject.toml`, `CITATION.cff`, `ZENODO_METADATA.json`, `SECURITY.md`, `CHANGELOG.md`, `.github/workflows/ci.yml`, `SHA256SUMS.txt`.

## Zero-PII Guarantee

- Zero real provider names and zero real assigned NPIs appear anywhere in this repository or its release archives.
- Only the documented non-CMS-prefix T-MSIS placeholder ID `5200000300` (Trap 1, failing the CMS `[12]` leading-digit rule while `808405200000300` satisfies ISO 7812 Luhn-10) and five explicitly synthetic, non-assigned Luhn-valid unit-test NPIs (`1999999919`, `1999999927`, `1999999935`, `2999999917`, `1999999943`, verified absent from LEIE and NPPES) appear in code, tests, and fixtures.
- Verify file integrity anytime with `sha256sum -c SHA256SUMS.txt`.

## Author & Citation

Karan Singh, Independent Researcher
- GitHub: `https://github.com/krn17`
- ORCID: `https://orcid.org/0009-0001-9422-5934`
- Email: `karan@domainfa.com`
- License: MIT (`LICENSE`)
- Machine-readable citation: `CITATION.cff` (CFF 1.2.0) and `ZENODO_METADATA.json`
