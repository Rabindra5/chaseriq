# Rule and edge-case specification

Reference date **2026-12-29**, reminder interval **7 days**, escalation threshold **2 reminders**, heads-up window **3 days**, from the supplied Settings sheet. All data in the workbook is fictional.

## Rules and verified baseline

- An item is overdue only if it is Open and its valid due date is strictly before the reference date. A due date equal to today is not overdue.
- A missing due date or a due date before request date cannot establish genuine overdue status. Flag and retain the row, do not guess.
- A valid overdue row with zero reminders → Friendly.
- A valid overdue row with fewer than the escalation threshold, and elapsed interval met → Firm.
- At or above the escalation threshold, and elapsed interval met → Escalation. Use the known escalation CC and blocking description.
- If the last reminder is fewer than the interval days ago → Wait. Exactly seven days qualifies with original policy.
- Missing or inconsistent contact information prevents a reminder even if overdue.
- Select all eligible items for each email address, one consolidated draft, highest eligible stage. Wait, closed, cancelled, and future items stay out. A conflicting contact match or duplicate row ID is flagged.
- Use a deterministic source ledger for exact item ID, project, description, due date and escalation blocking dependencies. AI selects natural-language prose and item ordering.
- Every approved draft has a selected source requester. When records have multiple requesters, all must be marked reviewed. This is a simulation, not authentication. 
- Missing escalation contact: a flagged draft can be inspected but cannot be approved. A person can supply a verified fictional correction; never infer the CC.
- Approval is not sending. Reminder count stays unchanged; otherwise the app would misleadingly say an email was sent.
- Mark received sets Date received to the reference date, changes status, recomputes all calculations and invalidates drafts whose source fingerprint changes.

## Baseline totals (calculated by the implementation and asserted by tests)

| Item category | Count |
|---|---:|
| Total | 42 |
| Open | 34 |
| Received | 7 |
| Cancelled | 1 |
| Verifiably overdue | 23 |
| Friendly eligible | 7 |
| Firm eligible | 7 |
| Escalation eligible | 4 |
| Waiting | 4 |
| Overdue with missing recipient email | 1 |
| Open data-exception rows | 3 |
| Due soon (today through the next three days) | 4 |
| Eligible items total | 18 |
| Consolidated recipient groups | 13 |
| Escalation groups blocked by missing CC | 2 |

The 23 overdue rows comprise 18 eligible + 4 waiting + 1 missing email. OI-032 has an apparently past due date but it precedes its request date, so it is not counted as verifiably overdue. OI-020 has no due date. These two are not silently discarded; both are flagged. OI-019 is valid overdue but missing email. The error count counts rows, not individual field errors. The "Due soon" label includes today and days within the window; it is a heads-up count, not a reminder queue.

## Exact baseline recipients (one group per email)

| Recipient | Items | Stage | Caveat |
|---|---|---|---|
| Avery Stone | OI-001, OI-002, OI-003, OI-004 | Escalation | Multiple requesters Dana and Reid; escalation CC from Contacts |
| Tomas Lindqvist | OI-005 | Escalation | OI-006 excluded: last reminder too recent |
| Omar Haddad | OI-011, OI-012 | Escalation | Missing escalation CC blocks approval |
| Wesley Tan | OI-029 | Escalation | Missing escalation CC blocks approval |
| Sofia Marchetti | OI-007 | Firm | OI-008 due today, excluded |
| Liam Gauthier | OI-015 | Firm | OI-016 not overdue |
| Yusuf Demir | OI-021 | Firm | Exactly seven days since last reminder |
| Colette Baird | OI-024, OI-025 | Firm | Mixed Firm + Friendly |
| Sam Whitlock | OI-033 | Firm | Internal contact; tone may be shorter |
| Margot Leclerc | OI-039 | Firm | Closed and future items excluded |
| Daniel Cho | OI-009 | Friendly | OI-010 received, excluded |
| Bianca Rossi | OI-031 | Friendly | OI-032 invalid due date, excluded |
| Tara Nguyen | OI-035 | Friendly | OI-036 received, excluded |

## Explicit edge-case checklist

| Case | Example | Expected handling |
|---|---|---|
| Due today | OI-008 | Not overdue; heads-up only |
| Received late | OI-010 | Never chase |
| Cancelled | OI-023 | Never chase |
| Upcoming | OI-030, OI-038 | Heads-up, not reminder |
| Last reminder < 7 days | OI-006, OI-017, OI-027, OI-037 | Wait |
| Last reminder exactly 7 days | OI-021 | Firm, eligible |
| Multiple stages | Avery, Omar, Colette | Single email, highest stage |
| Multiple requesters | Avery | Select sender, simulate both reviews |
| Missing recipient email | OI-019 and OI-020 | Flag, exclude from queue |
| Missing date | OI-020 | Flag, not overdue |
| Due before request | OI-032 | Flag, not verifiably overdue |
| Missing escalation | OI-011, OI-029 | Flag, preview allowed, approval blocked |
| Invalid workbook/columns | Other test workbook | Reject with clear error |
| Duplicate IDs | Modified test file | Flag rows, no draft |
| Negative/fractional reminder count | Modified test file | Flag, no draft |
| Count and last date conflict | Modified test file | Flag, no draft |
| Future last reminder | Modified test file | Flag, no draft |
| Status not recognized | Modified test file | Flag, no draft |
| Wrong/ambiguous contact | Modified test file | Flag, no draft |
| Conflicting emails | Modified test file | Flag, no draft |
| AI missing/duplicate item ID | Test double / actual output | Reject draft |
| AI wrong stage label | Test double / actual output | Reject draft |
| Invented numerical deadline | Negative-control test | Reject draft |
| API timeout/bad key | No key or API error | Explicit error; no false draft |
| User removes source line | Manual edit | Reject approval |
| Missing requester review | Avery | Reject approval |
| Item marked received after draft | Avery etc. | Recalculate, invalidate stale draft |
| Settings change | Interval 7 → 10 | Recalculate and discard affected drafts and approvals permanently, preserving unchanged groups |
| Invalid field type | Numeric requester | Reject import with sheet, row and field, retaining the previous workspace |
| Regeneration of an approved draft | Model or validation failure | Keep approval on failure. Successful replacement starts with no reviews or approval |
| Export and reimport | Test | Source register remains readable |

## Design choices vs brief

The brief does not define what to do when a consolidated reminder has multiple senders, when an escalation recipient has no CC, or when a due date predates the request. The implementation chooses a conservative policy: select one source requester as sender and require all source requesters' simulated sign-off; hold approval on missing escalation; flag logically invalid dates. It does not silently fabricate or split emails. The workbook contains no real recipient addresses. For corrections, use only made-up addresses ending in .example. 

The source review and structural AI checks do not guarantee that the free-text parts are semantically correct; the human reviewer checks meaning, tone and factual grounding. A deliberately injected deadline in the evaluation is a negative control, explicitly not represented as an actual model failure.
