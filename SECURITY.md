# Security & Responsible Disclosure Policy

## Scope

This repository provides a **read-only, offline, zero-PII** pre-flight data-hygiene linter (`tmsis_hygiene_linter.py`) for public federal healthcare datasets (`opendata.hhs.gov`, `data.medicaid.gov`, CMS Medicare Revocations, and HHS-OIG LEIE). It performs no network requests, executes no external binaries, and has zero third-party dependencies.

## Reporting Bugs or Vulnerabilities

If you discover a security issue, parser bug, false positive, or false negative in any hygiene trap check:

- Email: `karan@domainfa.com`
- Please include a minimal **synthetic** CSV reproduction (using only synthetic Luhn-valid NPIs or documented placeholder values) and the Python version used.
- Expected initial response time: within 7 calendar days.

## Strict Zero-PII / Zero-PHI Contribution Rule

Never attach or paste any of the following in issues, pull requests, discussions, or test fixtures:

- Real patient data, PHI, beneficiary records, or claim-level microdata.
- Real provider names, real assigned NPIs linked to non-public findings, SSNs, phone numbers, email addresses, or street addresses.
- Accusations of fraud, abuse, or misconduct against any individual, organization, agency, or state.

Before submitting any pull request, run:

```bash
python3 verify_zero_pii.py
python3 -m unittest -v test_tmsis_hygiene_linter.py
```

Private SHA-256 verification scripts referencing real public-registry NPIs are kept strictly outside this repository and may be requested only by authorized HHS, CMS, or OIG staff via verified institutional channels.
