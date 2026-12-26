# HHS OpenData & T-MSIS Public-Dataset Hygiene Memo (Provider-Redacted Technical Summary)

**Date:** December 22, 2026  
**Author:** Karan Singh, Independent Researcher (`GitHub: https://github.com/krn17` | `ORCID: https://orcid.org/0009-0001-9422-5934` | `Email: karan@domainfa.com`)  
**Dataset Scope:** 325.6 million public federal healthcare records (`opendata.hhs.gov`, `data.medicaid.gov`, HHS-OIG LEIE, CMS PECOS Medicare Revocations, CMS NADAC 2024, and live CMS NPPES API v2.1)

> **Non-Accusatory Disclosure & Strict Redaction Notice:** This memo documents reproducible schema artifacts, cross-registry synchronization gaps, and methodological traps verified directly against official public federal files. Zero private data, PII, or PHI were accessed, and no accusations of fraud or misconduct are made against any provider, agency, or state. All conditional, appeal-pending, ownership-change, rendering-attribution, and rescinded-waiver provider identities are intentionally excluded here, and the two unconditionally verified post-exclusion control examples below are strictly anonymized. Full unredacted identifiers and SHA-256 verification scripts can be shared privately with authorized HHS, CMS, or OIG staff upon request.

---

## 1. Audit Scope & Zero-False-Positive Calibration

Responding to the December 2026 release of federal Medicaid spending datasets on `opendata.hhs.gov` and `data.medicaid.gov`, we built a deterministic verification pipeline scanning **325.6 million public federal records** within a **643.4 MB** local disk footprint (using HTTP `206 Partial Content` Parquet row-group pushdown and exact SHA-256 custody):

- **Medicaid Provider Spending by HCPCS (`2026-02-09`):** All `238,015,729` rows scanned for every HHS-OIG LEIE and CMS Medicare-revoked NPI (`497,874` matched rows), plus a complete national slice of all `13,547,529` cells with `TOTAL_PAID >= $10,000/month`.
- **Medicaid Provider Spending by NDC (`2026-07-24`):** All `21,515,000` rows (`$40.27B` clean valid 11-digit NDC spend after filtering documented placeholder fills), paired with `32,881` CMS **NADAC 2024** acquisition-cost benchmarks.
- **Medicaid Provider Enrollment Segments (`2026-07-24`):** All `65,970,112` state enrollment segments covering `4,416,626` distinct NPIs across 54 states and territories.
- **Exclusion & Revocation Registries:** Live HHS-OIG LEIE (`UPDATED.csv`, Dec 20, 2026; `84,316` rows, `8,936` valid NPIs), CMS Revoked Medicare Providers & Suppliers (`2026-03-02`, `7,547` rows, `6,451` NPIs), and live CMS NPPES API v2.1 status checks.

Before flagging any real entity, the deterministic engine passed pre-audit calibration gates with **4/4 (`100.0%`) recall** on planted impossibilities, **0/9 (`0.0%`) false positives** on synthetic traps, and **0/12 (`0.0%`) false positives** on live institutional and artifact controls, alongside independent regulatory verification under `42 CFR 424.535`, `455.416`, `1001.1801`, and HHS DAB rulings.

---

## 2. Six Quantified Public-Data Hygiene Traps in 2026 HHS & OIG Releases

External analysts auditing `opendata.hhs.gov` routinely hit six repeatable data-hygiene traps. Five are currently undocumented on the portal; one (`Trap #2`) is already documented verbatim by HHS and credited here:

| # | Dataset / Registry | Trap & Quantified Impact | Status & Engineering Fix |
|---:|---|---|---|
| **1** | Medicaid HCPCS Spending (`2026-02-09`) | **Undocumented `$888,888,888.88/line` T-MSIS Sentinels:** `122` rows `> $500M` sum to **`$20.38 trillion`**. Top row (`HCPCS = '20'`, placeholder servicing ID `5200000300` failing the CMS `[12]` leading-digit NPI rule while `808405200000300` satisfies ISO 7812 Luhn-10, `2018-06`, `8,403` lines) equals **`$7,469,333,333,258.64`** (`8,403 x $888,888,888.88` exact to the cent), contradicting HHS's published HCPCS pseudocode stating invalid/placeholder HCPCS codes were excluded. | **Undocumented.** Add sentinel-amount filter and CMS `[12]` prefix + ISO 7812 Luhn NPI check (or document prominently on HCPCS portal). |
| **2** | Medicaid NDC Spending (`2026-07-24`) | **Placeholder NDC Inflation (Credited Verbatim to HHS):** Repeated-digit placeholder NDCs (`88888888888`, `99999999999`, `00000000000`) comprise `5.25%` of rows and `99.80%` of unfiltered spending (`$20.42T` raw vs `$40.27B` clean valid 11-digit NDCs; all-8 alone `99.64%`). | **Explicitly documented by HHS** in `medicaid-provider-spending-ndc_official_caveats.txt`. |
| **3** | Provider Enrollment Segments (`2026-07-24`) | **`ENRL_START_DT` vs `ENRL_END_DT` Deceased-Provider Trap:** Across `158,395` rows with `ENRL_STATUS_CD = '80'` (`TERM - PROVIDER DECEASED`), anchoring on `ENRL_START_DT` falsely flags `7` active clinicians (`$2.74M`); anchoring on true death date `ENRL_END_DT` reduces confirmed post-death billing (`>= $50k`) from **`7` to `0`**. | **Undocumented.** Document `ENRL_END_DT` as effective termination/death anchor in data dictionary. |
| **4** | Medicaid HCPCS Spending (`2026-02-09`) | **State Supervising-Clinician `NPI-1` Billing Rules:** All top 10 group-billed `>80 hours/day` individual `NPI-1` behavioral-health clinicians nationally (`82 to 266 hours/day`) belong to Indiana community mental health centers billing under Indiana supervising-clinician rules. | **Undocumented.** Add `SUBMITTING_STATE_CD` and `CLAIM_TYPE` to prevent false volume flags. |
| **5** | NDC Spending & CMS Revocations | **Missing Units/Claim Type & Retroactive/Appeal Mechanics:** Omitting `TOTAL_UNITS` and `CLAIM_TYPE` makes IHS/Tribal All-Inclusive Encounter Rates (`$335 to $598` on 2-cent generics), Maryland HSCRC hospital bundling, and 90-day multi-box NADAC dispensing mimic extreme drug overcharging. Likewise, `42 CFR 424.535(g)` retroactive felony/on-site Medicare revocations backdate `REVOCATION_EFCTV_DT` months or years before CMS notice, and `42 CFR 455.416(c)` defers mandatory state Medicaid termination until Medicare appeals are exhausted. | **Undocumented.** Add `TOTAL_UNITS`, `CLAIM_TYPE`, `REVOCATION_NOTICE_DT`, and appeal-exhaustion flags. |
| **6** | HHS-OIG LEIE (`UPDATED.csv`, Dec 2026) | **Rescinded Hardship-Waiver Trap (`WVRSTATE = 'NM'` with `WAIVERDATE = '00000000'`):** Exactly **`1 / 84,316`** records in `UPDATED.csv` zeroes `WAIVERDATE` upon rescission of an HHS-OIG `42 CFR 1001.1801` sole-community hardship waiver (`2022-08-12`, after which Medicaid billing dropped immediately to `$0.00`) while retaining `WVRSTATE = 'NM'`. Scripts checking only `WAIVERDATE != '00000000'` falsely flag historically waived rural care. | **Undocumented.** Publish historical `WVR_START_DT` and `WVR_END_DT` fields in `UPDATED.csv`. |

---

## 3. 50-State T-MSIS OIG LEIE Enrollment Closure Scorecard

Joining `65.97M` T-MSIS enrollment segments against pre-2024 un-reinstated OIG LEIE exclusions identifies **`677` excluded NPI-state pairs** still carrying open `03 ACTIVE - ACTIVE` segments at end-2024 with zero post-exclusion termination segment in that state. Normalizing by each state's baseline termination reporting rate cleanly separates two distinct T-MSIS hygiene issues:

1. **Statewide `0.0%`-Termination Non-Reporting States (`415` pairs):** `CA` (`410/428 = 95.8%` open; `0.0%` baseline termination rate across `1,045,461` NPIs), `WV` (`3`), `NY` (`1`), and `VA` (`1`).
2. **15 Active-Reporting States with T-MSIS Exclusion-Closure Gaps (`262` pairs):**

| State | Open Active Pre-2024 LEIE Pairs | Observed T-MSIS Reporting Pattern |
| :--- | ---: | :--- |
| **TN** | `132 / 135` (`97.8%`) | Batch end-date `2026-04-30`; only `1` exclusion-termination code (`66/72/74/81`) reported statewide |
| **MI** | `39 / 168` (`23.2%`) | `39/39` `NULL` end-dates; `0` exclusion-termination codes reported statewide |
| **ID** | `31 / 35` (`88.6%`) | `26/31` `NULL` + `5/31` `2026-04-30`; `0` exclusion-termination codes reported statewide |
| **RI** | `20 / 120` (`16.7%`) | `20/20` far-future sentinel end-dates (`2382-12-31` / `2039-12-31`); `0` exclusion codes statewide |
| **SC** | `10 / 41` (`24.4%`) | `10/10` `NULL` end-dates; `0` exclusion-termination codes reported statewide |
| **GA** | `9 / 102` (`8.8%`) | Stray open facility/non-state-plan segments alongside terminated individual rows |
| **Other 9 Active States** | `21` total | `MD` (`8`), `KS` (`3`), `TX` (`3/259 = 1.2%` high-sync benchmark), `AL` (`2`), `WA`/`NC`/`HI`/`IA`/`OH` (`1` each) |

**Zero-Payment Control (`0 / 262`):** Cross-joining all `262` active-reporting open LEIE pairs against 2024 Medicaid HCPCS and NDC spending yields **`0 / 262` (`$0.00`)** paid above the `>= 12` privacy suppression floor (and only `1 / 677` overall: a California legacy post-2013 hospital ownership-change servicing-NPI crosswalk artifact totaling `$56,993.04` in 2024). This confirms a **T-MSIS enrollment-file closure and federal-oversight visibility gap** rather than active MMIS payment leakage.

---

## 4. Strictly Redacted Post-Exclusion Control Summaries

After applying all six traps above, regulatory checks, and independent review, all conditional administrative, ownership-change, appeal-lag, or rendering-attribution cases and the vetoed rescinded hardship-waiver control remain strictly excluded from this memo. Only the two unconditionally verified post-exclusion control cases (`$4,912,735.07` combined, `$0.00` negative adjustments, un-reinstated, un-waived) are summarized below in fully redacted form:

- **Redacted Case A (Minnesota Personal Care Organization, `NPI-2` [REDACTED]):** Excluded federally under `1128a1` (`2017-06-20`, `REINDATE = 00000000`, `WAIVERDATE = 00000000`, `WVRSTATE = blank`) and terminated across all `8` Minnesota Medicaid/CHIP enrollment segments under code `72 TERM - MEDICARE/MEDICAID EXCLUSION` (`2017-06-20` through `2036-03-31`), with zero enrollment segments in any other state. After nearly seven years of zero public HCPCS billing, the NPI resurfaced across **7 consecutive months (`2024-05` through `2024-11`, `83 to 89` months post-exclusion)**, billing `3,348` lines of `T1019` (`16 to 18` beneficiaries/month, `$132.11 to $153.25/line`) totaling **`$471,222.15`** (`$0.00` negative adjustments). Its `SERVICING_PROVIDER_NPI_NUM = NULL` pattern matches Minnesota's 2024 `T1019` signature (`91.7%` NULL-servicing vs `22.2%` non-MN), and live NPPES still lists `status = A` under the original authorized official (no ownership change). *Scope note:* CY 2024 T-MSIS data are preliminary and public HCPCS omits `STATE_CD` and FFS-vs-MCO payer flags; state DHS MMIS/MCO verification is required to determine whether a managed-care encounter feed or third-party NPI reuse generated the 2024 claims.
- **Redacted Case B (Kansas NEMT Organization, `NPI-2` [REDACTED]):** Federally excluded under `1128b5` (`2010-01-20`, un-reinstated, un-waived) with an exact legal-entity and address match between OIG LEIE and live CMS NPPES and `0` enrollment segments in T-MSIS. Appeared as both billing and servicing NPI across **31 consecutive months (`2018-01` through `2020-07`, `96 to 126` months post-exclusion)** on `74,955` lines of NEMT codes (`A0100`, `A0130`, `T2001`) totaling **`$4,441,512.92`** (`$0.00` negative adjustments). Nationally, `28.1%` (`473 / 1,681`) of high-volume NEMT billers carry `0` T-MSIS enrollment segments, consistent with pre-2020 managed-care NEMT broker subcontracting outside state MMIS until mid-2020 21st Century Cures Act enforcement (matching the abrupt `2020-07` stop). *Registry-hygiene correction:* Whereas prior press coverage of this `$4.4M` case stated the NPI had been deactivated, live CMS NPPES API v2.1 confirms the NPI remains **`status = A`** (`last_updated = 2007-11-01`).

---

## 5. Five Concrete Schema & Portal Fixes for HHS OpenData & CMS

1. **Scrub `$888,888,888.88` Sentinel Line Amounts & Invalid CMS NPIs in `medicaid-provider-spending`:** Add a numeric sentinel filter and CMS `[12]` leading-digit + ISO 7812 Luhn NPI check (or document the `122` `> $500M` / `$20.38T` sentinel rows prominently on the HCPCS portal alongside the existing NDC caveats).
2. **Add Three High-Signal Columns to Future T-MSIS Public Releases:** Including `SUBMITTING_STATE_CD`, `CLAIM_TYPE` (FFS vs MCO encounter vs institutional/IHS), and `TOTAL_UNITS` (for NDC and time-unit HCPCS) would eliminate `>90%` of external analyst false positives while fully preserving `>= 12` beneficiary privacy suppression.
3. **Publish Historical Waiver Start/End Dates in OIG LEIE (`UPDATED.csv`):** Retaining `WVR_START_DT` and `WVR_END_DT` instead of overwriting `WAIVERDATE` to `00000000` upon rescission while keeping `WVRSTATE` prevents false flags against historically waived rural providers.
4. **Publish `REVOCATION_NOTICE_DT` & Appeal-Exhaustion Status in CMS Revoked Providers:** Exposing notice dates and final appeal-exhaustion status distinguishes prospective post-notice noncompliance from retroactive `42 CFR 424.535(g)` effective dates and pending DAB appeals (`42 CFR 455.416(c)`).
5. **Enforce T-MSIS Termination-Code Completeness (`CA`, `NY`, `VA`, `WV`, `TN`, `MI`, `ID`, `RI`, `SC`):** Close the `677` open `03 ACTIVE` OIG-excluded enrollment segments so federal oversight files accurately mirror state MMIS exclusion blocks.

---

## 6. Explicit Methodological Limits

- **Small-Cell Privacy Suppression (`< 12` lines or `< 12` beneficiaries):** Zero observed spending rows (such as `0 / 262` active-reporting LEIE pairs in Section 3) cannot rule out low-volume claims below HHS's suppression threshold.
- **Preliminary CY 2024 T-MSIS & Omitted Payer/State Fields:** CY 2024 T-MSIS figures are preliminary and public spending tables omit `STATE_CD` and FFS-vs-MCO identifiers; state MMIS/MCO verification is required prior to any administrative follow-up.
- **Point-in-Time Registry Snapshots:** OIG LEIE (`2026-12-20`) and CMS Medicare Revocations (`2026-02-14` extract) are snapshots and do not enumerate historical temporary reinstatements or pending DAB Appellate Division filings.
