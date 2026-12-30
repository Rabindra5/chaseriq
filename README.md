# ChaserIQ

A local, synthetic-data-only construction project follow-up assistant for Patry AI Hackathon Project 1, Outstanding Items Chaser. It imports the provided register, identifies overdue work, consolidates reminders by recipient, uses OpenAI to write context-aware copy, verifies model output, and records human draft approvals. It never sends real email.

## Quick start (macOS/Linux)

Requires Python 3.11+ and an OpenAI API key with API billing/credits for the model selected. ChatGPT subscriptions do not supply API credits.

```bash
cd chaseriq
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Open `.env` locally in your editor; set `OPENAI_API_KEY` and optionally `OPENAI_MODEL` (default `gpt-4o-mini`). Do not reveal your key, paste it in the submission, or commit it. Never use real personal or business data: this project is a hackathon prototype for the supplied fictional workbook.

```bash
python run.py
```

Open `http://127.0.0.1:8000` in your browser. Click **Import workbook** and choose the original workbook, or click **Load supplied sample** (uses the same file). A local SQLite database in `data/workspace.sqlite3` persists the imported workspace, settings, draft decisions, evaluation results and activity. A successful reimport resets the workspace and register filters. A failed import leaves the previous workspace intact.

Without an API key, the deterministic register and rules engine still work; AI generation produces an explicit error. There is no fake AI fallback.

### Tests

```bash
python -m unittest discover -s tests -v
```

Optional frontend regression checks use the built-in Node.js test runner (`node --test tests/test_frontend.js`). Running ChaserIQ itself requires only the Python setup above.

Model doubles are intentionally restricted to the automated tests. They verify rules and the integration contract, not model quality. The **AI evaluation** screen makes live model requests using the configured key. Run it yourself before recording; do not claim passing live results until you see them.

### Using the application

1. Import the supplied workbook from the organiser. The application reads Register, Contacts and Settings.
2. Review Overdue by Projects / People. Search, filter, or switch to All items to see the full register.
3. Open Reminder queue. Choose a sender from the source requesters and generate a real AI draft. Use **Generate friendly + firm** to compare two actual drafts.
4. Review the source items, CC, tone and output checks. Edit prose as needed without altering the factual ledger. For multiple requesters, explicitly record each simulated review. Approve or skip. Editing approved wording requires fresh requester reviews and approval. Failed regeneration preserves the approved draft. Approvals never send emails or increment reminder-history counts.
5. Return to the register and mark an open item received. Its status changes to the workbook reference date and the queue recomputes. Drafts whose eligible items change are discarded along with their approvals.
6. In Data quality, review the flagged rows. Correct a due date or fictional contact using known data only, or fix the workbook and reimport. Missing escalation contacts block approval but not draft inspection.
7. Run the live AI evaluation: one eligible group per stage plus a blocked escalation case when present. Inspect real pass / fail checks and the labelled deliberately injected deadline negative control.
8. Settings can alter the reference date, reminder interval, escalation threshold and heads-up window. Export register saves an Excel file with updated rows and an activity trail.

## File map

| File | Responsibility |
|---|---|
| `app/rules.py` | Read workbook, validate rows, classify overdue items, group by recipient, compute stage & source fingerprint |
| `app/ai.py` | Invoke the model, check structured results, compose source-backed ledger, recheck manual edits |
| `app/main.py` | FastAPI routes, workflow state transitions, explicit corrections, Excel export |
| `app/store.py` | SQLite persistence and operation lock |
| `static/index.html`, `style.css`, `app.js` | Local responsive interface and API interactions |
| `tests/test_chaseriq.py` | Workbook, rule, AI contract and API integration tests |
| `docs/EDGE_CASES.md` | Rule decisions and expected supplied-data outputs |
| `docs/WALKTHROUGH.md` | Architecture, live change practice, recording plan, limitations and disclosure |
| `data/sample.xlsx` | Original supplied synthetic workbook |

## Architecture

```text
Excel → validate rows/settings → classify with deterministic rules
      → group eligible items → model writes prose and orders item IDs
      → output validation → exact factual ledger + draft
      → simulated requester review → approve/skip
      → mark received / edit source → recompute and invalidate stale drafts
```

Using a single Python application with a small HTML/CSS/JavaScript frontend removes Node build/dependency risk. SQLite stores one workspace as JSON, not a production normalized data model. The app is local-only by default and is not intended to be exposed on the Internet.

## Limitations and disclosures

- No email is sent; approval is a local simulated sign-off, not real authentication or delivery.
- Provided sample data and any permitted added data are fictional.
- AI is not the rule engine. Natural-language copy still requires human review. Automated checks validate the output shape, exact item coverage, selected stage and suspicious numeric/date/address wording; they do not prove semantic tone, detect every hallucination or guarantee factual accuracy.
- Live evaluation requires Internet access and a working API key. No cached fake output is substituted for unavailable AI.
- Data-quality corrections are user-entered facts, not fabricated by the tool; other schema problems require correcting the source workbook.
- Local prototype only, single workspace; no sign-in, inbox, real email integration, multi-user permissions or production hardening.
- AI assistance: ChatGPT assisted in requirements analysis, architecture, implementation, testing and documentation. OpenAI API generates reminder prose for the application. Python, FastAPI, Uvicorn, OpenPyXL, HTTPX, Pydantic, Python standard library/SQLite, HTML/CSS/JavaScript are the implementation dependencies. The organiser-provided workbook is the source data. No real emails are sent.

Before submission, personally run, inspect and understand the code, test your live model key, confirm the final demo, and update the disclosure to accurately reflect any additional tools or code used. Do not claim the code was independently created without assistance.
