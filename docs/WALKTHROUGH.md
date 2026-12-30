# Understanding, practicing and presenting ChaserIQ

## Start here

Read README and EDGE_CASES. Import the provided workbook afresh, observe the expected totals, then run the automated tests. Configure your own key locally and verify an actual friendly + firm generation before recording. Do not use a fabricated output or a test double in the submission.

## Explain the system in your own words

1. **Workbook parsing.** `rules.import_workbook()` uses OpenPyXL's read-only mode to check sheets and column names. Dates are normalized to ISO strings. Each source row has a stable row number; invalid rows remain visible.
2. **Rule engine.** `rules.analyze()` is the core business decision function. It derives the reference date from Settings, validates every item, calculates overdue dates, assigns stages only to eligible items, and records errors/warnings. It then groups by normalized email and finds the highest stage. The model never selects which rows are overdue.
3. **AI boundary.** `ai.ai_context()` sends the role, stage and relevant synthetic context for that recipient. The model returns structured JSON including the subject, opening, closing, tone label and item ID order. The server checks every ID appears exactly once, stage matches, and the prose has no obvious extra numbers/dates/addresses. It uses a deterministic source ledger for the factual lines and exact metadata.
4. **Approval.** `main.decide()` verifies the current source fingerprint, prevents blocked escalations from being approved, checks all required requester reviews and that the factual lines remain unchanged after edits. It records a local decision. Nothing sends.
5. **Receive.** `main.receive()` changes an Open row to Received using the reference date. When state is fetched, the rule engine computes a new recipient grouping and fingerprint; outdated drafts are discarded. Restoring an earlier policy cannot restore a discarded approval.
6. **Persistence.** `store.save()` serializes the local workspace to SQLite. It is simple and convenient for a single-user prototype; not a multi-tenant database.
7. **Evaluation.** `main.evaluate()` chooses cases by stage from the real queue. It calls the live model and reports per-case check results. Separately, after a valid result, it deliberately alters the closing to include an invented deadline, then checks that the validator catches it. Do not call this an actual model mistake.
8. **Frontend.** `static/app.js` uses fetch to call the API. It redraws from the persisted server snapshot, not from hard-coded simulated counts. It escapes source text before inserting it into HTML.

## Practice the finalist change

The judges may ask to change "7 days between reminders" to "10 days".

- Before: Open Settings and note the value. OI-021 was last reminded December 22, exactly seven days before the reference date. It is Firm.
- Change **Days between reminders** from 7 to 10 and click Apply. The queue is recalculated with the changed policy.
- OI-021 now becomes Wait. OI-001 still qualifies because its last reminder was December 18 (11 days earlier).
- Explain that `rules.analyze()` compares `(today-last).days < settings["interval"]`. Another interval needs no code change.
- Restore the original workbook / interval after practicing, **before** recording and submission. Do not change the repo or video after the deadline.

Other quick change practice:
- Show a missing escalation CC and enter a known fictional correction (name and .example address).
- Change the heads-up window and observe Due soon counts.
- Open `app/ai.py` and explain where the model prompt controls wording versus where the workbook facts are rendered.
- Open `tests/test_chaseriq.py` and run the Python test suite: `python -m unittest discover -s tests -p 'test_chaseriq.py' -v`.

## Demo checklist (record actual working output, 1–3 min)

Use a neutral account name, camera off, no personal details. Ensure a fresh sample is loaded before practice; record the import as the first working step. Test API and generation beforehand. Do not submit a recording with unverified outputs. If model calls take too long, prepare the friendly + firm drafts during the recording workflow or record separate real operations, without making a stale pre-generated response look like a live response.

| Time | Screen / planned explanation |
|---|---|
| 0:00–0:12 | "Project managers track consultant deliverables manually. ChaserIQ reads the supplied register and prepares source-backed reminders for approval." |
| 0:12–0:32 | Import the original .xlsx. Show 42 total items, 23 overdue, 18 eligible, 13 recipients. |
| 0:32–0:50 | Switch grouping from projects to people, then show overdue register. |
| 0:50–1:20 | Use real AI drafts for friendly and firm. Compare the side-by-side output, source item IDs and dates. |
| 1:20–1:43 | Show Avery mixed-stage group and two requesters. Show Omar missing escalation contact: approval disabled. |
| 1:43–2:05 | Show actual live AI evaluation results from the configured model, including the separately labelled deadline negative control. State the number that truly passed, not a planned score. |
| 2:05–2:35 | Approve a valid draft with requester review, mark an eligible item received in the overview, show the recalculated queue. |
| 2:35–2:53 | "The data is fictional; approval is local and emails are never sent. Our rules decide eligibility, AI writes copy, and the reviewer verifies the wording. The tests check source coverage, stage and unsupported dates, not perfect semantic accuracy." |

## Submission note (adapt after live verification)

Start the app by creating a Python venv, installing requirements, setting your own OpenAI key in .env, then running python run.py. Open localhost:8000 and import the provided workbook. The application calculates overdue items and reminder stages from the workbook settings, generates source-backed consolidated AI email drafts, validates output, supports simulated requester approval, and updates received records. It uses only made-up data and never sends emails. AI assistance: ChatGPT assisted with requirements, code, tests and documentation; OpenAI API generates draft wording. Libraries: FastAPI, Uvicorn, OpenPyXL, HTTPX, Pydantic, SQLite and standard web technologies. Automated tests use marked test doubles; application generation requires a live key. Update this note with actual evaluation results and any other tools used. Do not claim AI-independent authorship.

## Final pre-submission

- Original workbook imported, all four required steps shown.
- Real AI generated friendly and firm drafts; live evaluation measured.
- At least one tricky case visible; missing contact remains flagged.
- Record camera off, total 1–3 minutes; no school, employer or personal identity in code or video.
- Keep .env, .venv, SQLite state, credentials and personal details out of the repository. Check git diff, tracked files, history and remote before public visibility. No open-source licence in submission.
- Use your own permitted repo, make public before deadline, verify repo and video from incognito. Do not change either after deadline according to the rules.
- Be ready to explain and modify the code honestly. AI help is permitted and must be disclosed.
