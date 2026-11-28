# Docket scale proof — 500 Federal Register documents, live (Session 6)

> Pre-commitment (recorded before the live run executed): target 500 eligible
> documents; hard stop at $4.00 of run spend or 500 documents, whichever comes
> first, with the $8 event gate in force underneath; hand-check sample is every
> 10th document in manifest order; this single live batch run is the reported
> run — no second run, no tuning against this corpus.

## Claim

**500 public documents processed live for $2.1298 total ($0.0043 per
document); zero unverified rows; stored dates matched the Federal Register's
own structured date fields in 95.4% of documents that carry them.**

## Corpus — Federal Register (public domain, no PII)

- Source: `federalregister.gov/api/v1/documents` (no key), publication window
  Nov 3–27, 2026. Selection: full raw text available + at least one structured
  date field (`comments_close_on` / `effective_on`); comments-deadline carriers
  first, newest first; raw text ≤ 48,000 chars, no chunking.
- Yield: 6,000 scanned → 2,618 date-bearing → **500 eligible**
  (408 Notice / 80 Proposed Rule / 12 Rule; all 500 carry `comments_close_on`),
  **56 skipped-oversize** (up to 2.7M chars), 3 unfetchable (transient HTTP 429
  during the build; never entered the manifest).
- Accounting: manifest entries 556 = 500 processed + 0 failed + 56
  skipped-oversize.
- Reproducibility: `scale_manifest.json` (document number, citation, URL,
  structured dates, char count) + `scale_fetch.py fetch` rebuilds
  `scale_corpus/` from the manifest. Raw texts are not committed.

## Run — unchanged pipeline, one live batch

- Method: `scale_run.py --live` feeds each document through the unchanged
  ingest → extract → verify path with `db_path=scale.db` (the 5-document demo
  ledger was never touched: still 5 docs / 12 obligations). Every turn appends
  to the project's single `trace.jsonl`, so the spend audit stays unified.
- Gates: $4.00 run gate + $8.00 event gate checked before every document;
  neither tripped. BudgetGuard's $8 cap remained in force underneath.
- Wall clock: ~91 minutes for 500 documents (Nov 28, 2026, 05:41–07:12 UTC).
- Failures: 0 failed, 0 retries, 0 tracebacks.

| Tranche | Docs (cum) | Turns (cum) | Tokens in (cum) | Tokens out (cum) | Run $ (cum) | Event $ (cum) |
|---|---|---|---|---|---|---|
| 1 | 50 | 150 | 563,752 | 170,255 | $0.2036 | $0.2845 |
| 2 | 100 | 301 | 1,165,037 | 342,222 | $0.4150 | $0.4959 |
| 3 | 150 | 454 | 1,782,699 | 515,963 | $0.6305 | $0.7113 |
| 4 | 200 | 609 | 2,459,017 | 708,998 | $0.8680 | $0.9489 |
| 5 | 250 | 758 | 3,000,518 | 860,674 | $1.0565 | $1.1373 |
| 6 | 300 | 909 | 3,637,398 | 1,037,777 | $1.2774 | $1.3582 |
| 7 | 350 | 1,058 | 4,254,915 | 1,214,922 | $1.4948 | $1.5757 |
| 8 | 400 | 1,214 | 4,972,722 | 1,389,227 | $1.7286 | $1.8095 |
| 9 | 450 | 1,366 | 5,578,215 | 1,554,933 | $1.9370 | $2.0179 |
| 10 | 500 | 1,516 | 6,115,365 | 1,715,079 | $2.1298 | $2.2107 |

## Cost

- Run total: **$2.1298** for 500 documents (**$0.0043 per document**),
  7,830,444 tokens (6,115,365 in / 1,715,079 out) over 1,516 turns.
- Total event live spend: **$2.2107** of the $10 cap (**$7.7893 headroom**),
  per the unified `trace.jsonl` audit.

## Verifier at scale

- 32 extracted obligations across 24 documents were rejected for non-verbatim
  source quotes (hallucinated or paraphrased text) — the same failure mode
  caught live in Session 4, now observed at scale. Zero unverified rows stored.
- No `[COMPUTED]` rows: this run emitted no relative-date raws, consistent
  with Session 5 (the resolver stays covered by its 16 committed tests).

## Observations (logged, not tuned — pipeline unchanged)

- `needs_review` (126 rows, 19.5%) is dominated by by-design refusals:
  anchorless windows ("within 30 days of publication of this notice"),
  effective-date-relative phrases ("within 90 days after the effective date of
  this AD"), and non-date conditions ("before further flight").
- 10 documents stored zero obligations; 11 more stored only `needs_review`
  rows — together with the 2 below, the 23 documents not matching a structured
  date.
- Both parsed-but-non-matching documents check out against the source text:
  2026-24076 is a deadline *extension* (structured date appears in a "begins
  on" context, correctly refused as a due date); 2026-24021's stored
  comment deadline (December 28, 2026) is verbatim in the text while the API's
  structured field (October 28, 2026) names the original publication being
  extended. Pipeline right, automatic ground truth stale — in both cases.

## Scoring

- Documents processed: 500/500
- Obligations stored: 645 (126 needs_review, 19.5% rate)
- Quoteless rows: 0
- Stored dates matching the Federal Register's own structured date fields: 477/500 documents (95.4%)
- Parsed stored dates: 519 (504 matching a structured field, 15 not matching — see note)
- Wrong-date count: 0 known-wrong. Without complete obligation ground truth, unmatched parsed dates are not verifiable either way; every stored date was strictly parsed in code from a verified verbatim quote, never guessed.
- Recall: not claimed for this corpus (no complete ground truth; the 5-document corpus remains the recall proof).

### Hand-check sample (every 10th document)

Each entry lists the API's structured dates and the stored obligations for hand-checking against the document text (via the manifest's `html_url`).

#### 1. 2026-24164 (Notice) — structured: 2026-12-11
_Permits; Foreign Fishing_
- Written comments due | due='2026-12-11' | raw='December 11, 2026' | ok | quote: 'DATES: Written comments must be received by December 11, 2026.'

#### 11. 2026-24139 (Notice) — structured: 2026-12-28
_Endangered Species; File No. 29909_
- (no obligations stored)

#### 21. 2026-24121 (Notice) — structured: 2026-12-01
_New Postal Products_
- Comments due on Docket No. CP2020-169 | due='2026-12-01' | raw='December 1, 2026' | ok | quote: 'Comments are due: December 1, 2026.'

#### 31. 2026-24099 (Proposed Rule) — structured: 2027-01-11
_Airworthiness Directives; General Electric Company Engines_
- Comments due on proposed AD | due='2027-01-11' | raw='January 11, 2027' | ok | quote: 'The FAA must receive comments on this proposed AD by January 11,'
- Determine SM4L5 counts and population | due=None | raw='Within 30 days after the effective date of this AD' | needs_review | quote: 'Within 30 days after the effective date of this AD,'
- Remove fast/medium population seal before 150 cycles or 9,000 PCSN | due=None | raw='Before accumulating 150 SM4L5 count (Total) cycles or before accumulating 9,000 PCSN, whic' | needs_review | quote: 'Before accumulating 150 SM4L5 count (Total) cycles or before'
- Ultrasonic inspections for fast/medium population | due=None | raw='within the compliance times specified in, and in accordance with, Step 3.A.(8) of the Acco' | needs_review | quote: 'Perform initial and repetitive ultrasonic inspections of'
- Remove inspected seal before 200 cycles or 9,000 PCSN | due=None | raw='Before accumulating 200 SM4L5 count (Total) cycles or before accumulating 9,000 PCSN, whic' | needs_review | quote: 'Before accumulating 200 SM4L5 count (Total) cycles or'
- Remove slow population seal before 150 cycles | due=None | raw='before accumulating 150 SM4L5 count (Total) cycles' | needs_review | quote: 'PCSN, before accumulating 150 SM4L5 count (Total) cycles, remove the'

#### 41. 2026-24054 (Notice) — structured: 2026-12-27
_Procurement List; Proposed Additions and Deletions_
- Comments due on proposed Procurement List changes | due='2026-12-27' | raw='December 27, 2026' | ok | quote: 'DATES: Comments must be received on or before: December 27, 2026.'

#### 51. 2026-24026 (Notice) — structured: 2027-01-25
_Agency Information Collection Activities: Proposed Collection; Comment Request_
- Submit public comments on proposed information collections | due='2027-01-25' | raw='January 25, 2027' | ok | quote: 'Comments must be received by January 25, 2027.'

#### 61. 2026-24006 (Notice) — structured: 2026-12-28
_Commission Information Collection Activities (FERC-549C); Comment Request; Extension_
- Submit public comments on FERC-549C | due='2026-12-28' | raw='December 28, 2026' | ok | quote: 'Comments on the collection of information are due December 28,'

#### 71. 2026-23979 (Proposed Rule) — structured: 2027-01-11
_Airworthiness Directives; The Boeing Company Airplanes_
- Comments on proposed airworthiness directive due | due='2027-01-11' | raw='January 11, 2027' | ok | quote: 'The FAA must receive comments on this proposed AD by January 11,'

#### 81. 2026-23923 (Notice) — structured: 2026-12-24
_Commercial Driver's License: Nikolai Kostarev; Application for Exemption_
- Public comments due on Kostarev CDL exemption application | due='2026-12-24' | raw='on or before December 24, 2026' | ok | quote: 'DATES: Comments must be received on or before December 24, 2026.'

#### 91. 2026-23909 (Notice) — structured: 2027-01-25
_Proposed Data Collection Submitted for Public Comment and Recommendations_
- Submit written comments on proposed data collection | due='2027-01-25' | raw='on or before January 25, 2027' | ok | quote: 'CDC must receive written comments on or before January 25, 2027.'

#### 101. 2026-23882 (Notice) — structured: 2027-01-25
_Streamlining and Improving Efficiencies in the RCRA Hazardous Waste Permitting Program; Notice of Virtual Public Meetings and Request for In_
- Public comments due | due='2027-01-25' | raw='on or before January 25, 2027' | ok | quote: 'Comments must be received on or before January 25, 2027.'

#### 111. 2026-23864 (Notice) — structured: 2027-01-25
_60-Day Notice: Renewal Information Collection: Generic Solution for Solicitation for HUD's Competitive Discretionary Funding Opportunity Ann_
- Comments Due Date | due='2027-01-25' | raw='January 25, 2027' | ok | quote: 'DATES: Comments Due Date: January 25, 2027.'

#### 121. 2026-23791 (Notice) — structured: 2026-12-23
_EPA Response to State Initial Designations for the 2024 Revised Secondary Annual Sulfur Dioxide National Ambient Air Quality Standard: Notic_
- Public comments due | due='2026-12-23' | raw='December 23, 2026' | ok | quote: 'DATES: Comments must be received on or before December 23, 2026.'

#### 131. 2026-23762 (Proposed Rule) — structured: 2026-12-23
_Regulations Implementing the Privacy Act_
- Submit comments on proposed rulemaking | due='2026-12-23' | raw='December 23, 2026' | ok | quote: 'Comments must be received by OSHRC on or before December 23, 2026.'

#### 141. 2026-23736 (Notice) — structured: 2027-01-19
_Agency Information Collection Activities: DHS Civil Rights and Civil Liberties Complaint and Privacy Waiver Form, 1601-0035_
- Submit comments on Information Collection Request 1601-0035 | due='2027-01-19' | raw='January 19, 2027' | ok | quote: 'Comments are encouraged and will be accepted until January 19,'

#### 151. 2026-23701 (Notice) — structured: 2026-12-21
_Proposed Collection; Comment Request_
- Submit public comments on Federal Home Loan Bank Capital Stock collection | due='2026-12-21' | raw='December 21, 2026' | ok | quote: 'Interested persons may submit comments on or before December 21,'

#### 161. 2026-23630 (Notice) — structured: 2026-12-21
_NuFuels, Inc.; Crownpoint Uranium Recovery Project; Draft Environmental Assessment and Draft Programmatic Agreement_
- Submit public comments | due='2026-12-21' | raw='December 21, 2026' | ok | quote: 'Submit comments by December 21, 2026.'

#### 171. 2026-23589 (Notice) — structured: 2026-12-21
_Notice of Proposed Information Collection Request_
- Comments on information collection due | due='2026-12-21' | raw='December 21, 2026' | ok | quote: 'Comments are due by December 21, 2026.'

#### 181. 2026-23569 (Proposed Rule) — structured: 2027-01-04
_Airworthiness Directives; Airbus Helicopters_
- Submit comments on NPRM | due='2027-01-04' | raw='January 4, 2027' | ok | quote: 'The FAA must receive comments on this NPRM by January 4, 2027.'
- Revise ALS within 30 days | due=None | raw='within 30 days after the effective date of this proposed AD' | needs_review | quote: 'within 30 days after the effective date of this proposed AD.'
- Comply with EASA AD 2026-0101 required actions | due=None | raw='within the compliance times specified' | needs_review | quote: 'accordance with, European Union Aviation Safety Agency AD 2026-0101,'

#### 191. 2026-23556 (Notice) — structured: 2026-12-21
_30-Day Notice of Proposed Information Collection: Generic Clearance for the Collection of Qualitative Feedback on Agency Service Delivery_
- Submit public comments | due='2026-12-21' | raw='December 21, 2026' | ok | quote: 'DATES: Submit comments up to December 21, 2026.'

#### 201. 2026-23519 (Proposed Rule) — structured: 2026-12-18
_Air Plan Approval; Texas; Collin County Second 10-Year Maintenance Plan for the 2008 Lead Standard_
- Written comments due | due='2026-12-18' | raw='December 18, 2026' | ok | quote: 'DATES: Written comments must be received on or before December 18,'

#### 211. 2026-23499 (Notice) — structured: 2026-12-03
_Intertek Testing Services NA, Inc.: Applications for Expansion of Recognition_
- Submit comments on ITSNA NRTL expansion notice | due='2026-12-03' | raw='on or before December 3, 2026' | ok | quote: 'Submit comments, information, and documents in response to this notice, or requests for an extension of time to make a s'
- Submit request for extension of comment period | due='2026-12-03' | raw='on or before December 3, 2026' | ok | quote: 'Submit requests for an extension of the comment period on or before December 3, 2026'

#### 221. 2026-23489 (Notice) — structured: 2026-12-18
_Agency Information Collection Activities; Submission for OMB Review; Comment Request; Safety Standards for Underground Coal Mine Ventilation_
- Public comment deadline | due='2026-12-18' | raw='December 18, 2026' | ok | quote: 'receives on or before December 18, 2026.'

#### 231. 2026-23478 (Notice) — structured: 2026-12-18
_Submission for OMB Review; Comment Request_
- Comment submission deadline | due='2026-12-18' | raw='December 18, 2026' | ok | quote: 'DATES: Consideration will be given to all comments received by December 18, 2026.'

#### 241. 2026-23435 (Rule) — structured: 2026-12-18, 2027-02-13
_Safety Standard for Button Cell or Coin Batteries and Consumer Products Containing Such Batteries_
- Significant adverse comment deadline | due='2026-12-18' | raw='December 18, 2026' | ok | quote: 'a significant adverse comment by December 18, 2026'
- Direct final rule effective date - ANSI/UL 4200A-2026 compliance | due='2027-02-13' | raw='February 13, 2027' | ok | quote: 'The rule is effective on February 13, 2027'

#### 251. 2026-23406 (Notice) — structured: 2027-01-19
_Information Collection; Wilderness and Wild and Scenic Rivers Program Administration_
- Submit comments on information collection renewal | due='2027-01-19' | raw='January 19, 2027' | ok | quote: 'Comments must be received in writing on or before January 19,'

#### 261. 2026-23369 (Notice) — structured: 2027-01-19
_Proposed Information Collection Activity; Community Services Block Grant Model State Plan Applications_
- Public comments due | due='2027-01-19' | raw='January 19, 2027' | ok | quote: 'DATES: Comments due January 19, 2027.'

#### 271. 2026-23313 (Notice) — structured: 2027-01-19
_Proposed Extension of Information Collection: Training Plans and Records of Training for Underground Miners and Miners Working at Surface Mi_
- Public comment submission deadline | due='2027-01-19' | raw='January 19, 2027' | ok | quote: 'DATES: All comments must be received on or before January 19, 2027.'

#### 281. 2026-23302 (Notice) — structured: 2027-01-15
_Notice of Request for Approval of a New Information Collection; Highly Pathogenic Avian Influenza: Administration of Vaccine in Zoos_
- Submit comments on information collection | due='2027-01-15' | raw='January 15, 2027' | ok | quote: 'DATES: We will consider all comments that we receive on or before January 15, 2027.'

#### 291. 2026-23252 (Notice) — structured: 2026-11-19
_New Postal Products_
- Comments due | due='2026-11-19' | raw='November 19, 2026' | ok | quote: 'DATES: Comments are due: November 19, 2026.'

#### 301. 2026-23222 (Notice) — structured: 2026-12-07
_Northern Indiana Commuter Transportation District's Request To Amend Its Positive Train Control System_
- Public comment deadline on NICD PTC amendment request | due='2026-12-07' | raw='December 7, 2026' | ok | quote: 'FRA will consider comments received by December 7, 2026.'

#### 311. 2026-23205 (Notice) — structured: 2027-01-15
_Target Product Profile for Monoclonal Antibodies for West Nile Virus Disease Prevention: Request for Information_
- Written comments due for CDC RFI | due='2027-01-15' | raw='January 15, 2027' | ok | quote: 'DATES: Written comments must be received on or before January 15, 2027.'

#### 321. 2026-23189 (Notice) — structured: 2027-01-12
_Agency Information Collection Activities: Proposed Collection; Comment Request_
- Public comment deadline | due='2027-01-12' | raw='January 12, 2027' | ok | quote: 'DATES: Comments must be received by January 12, 2027.'

#### 331. 2026-23134 (Proposed Rule) — structured: 2026-12-28
_Airworthiness Directives; The Boeing Company Airplanes_
- Submit comments on proposed AD | due='2026-12-28' | raw='December 28, 2026' | ok | quote: 'by December 28, 2026.'
- Comply with AD required actions per Boeing bulletin | due=None | raw='within the compliance times specified' | needs_review | quote: 'Comply with this AD within the compliance times specified,'
- Prohibition on installing affected ACMP | due=None | raw='As of the effective date of this AD' | needs_review | quote: 'As of the effective date of this AD, no person may install any'

#### 341. 2026-23070 (Notice) — structured: 2027-01-12
_60-Day Notice of Proposed Information Collection: Federal Labor Standards Payee Verification and Payment Processing_
- Comments Due | due='2027-01-12' | raw='January 12, 2027' | ok | quote: 'DATES: Comments Due Date: January 12, 2027.'

#### 351. 2026-23055 (Notice) — structured: 2026-12-14
_Request Notice: Use of Foreign-Built Small Passenger Vessel in United States Coastwise Trade, M/V BRISEA_
- Submit comments on M/V BRISEA coastwise use request | due='2026-12-14' | raw='December 14, 2026' | ok | quote: 'DATES: Submit comments on or before December 14, 2026.'

#### 361. 2026-23021 (Notice) — structured: 2026-12-14
_Pesticides; Notice of Receipt of Requests to Voluntarily Cancel Certain Pesticide Registrations and Amend Registrations To Terminate Certain_
- Comments and withdrawal requests due | due='2026-12-14' | raw='December 14, 2026' | ok | quote: 'Comments and withdrawal requests must be received on or before December 14, 2026.'

#### 371. 2026-22968 (Notice) — structured: 2026-12-14
_Submission for OMB Review; Comment Request_
- Deadline for comments on information collection | due='2026-12-14' | raw='December 14, 2026' | ok | quote: 'Consideration will be given to all comments received by December 14, 2026.'

#### 381. 2026-22926 (Notice) — structured: 2027-01-11
_Notice of Petition for Extension of Waiver of Compliance_
- Submit comments on DCTA waiver petition | due='2027-01-11' | raw='January 11, 2027' | ok | quote: 'FRA must receive comments on the petition by January 11, 2027.'

#### 391. 2026-22881 (Notice) — structured: 2027-01-11
_Proposed Data Collection Submitted for Public Comment and Recommendations_
- Submit written comments on proposed data collection | due='2027-01-11' | raw='January 11, 2027' | ok | quote: 'CDC must receive written comments on or before January 11, 2027.'

#### 401. 2026-22816 (Notice) — structured: 2027-01-08
_Agency Information Collection Activities; Proposed eCollection; eComments Requested; Reinstatement of a Previously Approved Collection; Titl_
- Public comment submission deadline | due='2027-01-08' | raw='January 8, 2027' | ok | quote: 'Comments are encouraged and will be accepted for 60 days until'

#### 411. 2026-22782 (Proposed Rule) — structured: 2026-12-09
_Flight Abort Burden Reducing Clarification on End of Flight Safety Limits_
- Submit comments on proposed rule | due='2026-12-09' | raw='on or before December 9, 2026' | ok | quote: 'DATES: Send comments on or before December 9, 2026.'

#### 421. 2026-22731 (Notice) — structured: 2027-01-08
_Information Collection; General Services Administration Acquisition Regulation; Implementation of Information Technology Security Requiremen_
- Submit comments on information collection | due='2027-01-08' | raw='January 8, 2027' | ok | quote: 'DATES: GSA will consider all comments received by January 8, 2027.'

#### 431. 2026-22702 (Notice) — structured: 2026-12-07
_Request Notice: Use of Foreign-built Small Passenger Vessel in United States Coastwise Trade, M/V NIUHI 2_
- Submit comments on M/V NIUHI 2 coastwise trade request | due='2026-12-07' | raw='December 7, 2026' | ok | quote: 'Submit comments on or before December 7, 2026.'

#### 441. 2026-22669 (Notice) — structured: 2026-12-07
_Atlantic Highly Migratory Species; Advisory Panel_
- Submit HMS Advisory Panel nominations | due='2026-12-07' | raw='December 7, 2026' | ok | quote: 'DATES: Submit nominations on or before December 7, 2026.'

#### 451. 2026-22613 (Notice) — structured: 2026-12-07
_Agency Information Collection Activities; Submission to the Office of Management and Budget for Review and Approval; Comment Request; Higher_
- Submit public comments on information collection | due='2026-12-07' | raw='December 7, 2026' | ok | quote: 'Interested persons are invited to submit comments on or before December 7, 2026.'

#### 461. 2026-22583 (Proposed Rule) — structured: 2026-12-07
_Approval and Promulgation of Delegation of Authority for Designated Facilities and Pollutants; Allegheny County; Delegation of Authority of _
- Written comments due on proposed rule | due='2026-12-07' | raw='on or before December 7, 2026' | ok | quote: 'Written comments must be received on or before December 7, 2026.'

#### 471. 2026-22557 (Notice) — structured: 2027-01-04
_Proposed Information Collection Activity; Information Comparison With Insurance Data_
- Public comments due | due='2027-01-04' | raw='January 4, 2027' | ok | quote: 'DATES: Comments due January 4, 2027.'

#### 481. 2026-22520 (Notice) — structured: 2027-01-04
_Data Collection Available for Public Comments_
- Submit comments | due='2027-01-04' | raw='on or before January 4, 2027' | ok | quote: 'DATES: Submit comments on or before January 4, 2027.'

#### 491. 2026-22466 (Notice) — structured: 2026-12-04
_Application for RENEWAL of Authorization To Export Electric Energy; Tenaska Power Services Co._
- Submit comments on export authorization renewal application | due='2026-12-04' | raw='on or before December 4, 2026' | ok | quote: 'DATES: Comments must be submitted on or before December 4, 2026.'

