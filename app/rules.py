"""Workbook import and deterministic reminder rules. No AI calls here."""
from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import json
import re
from openpyxl import load_workbook

STAGES = {"Friendly": 1, "Firm": 2, "Escalation": 3}
REGISTER = ["Item ID", "Project", "Item", "Type", "Owed by", "Organisation", "Party type", "Email", "Requested by", "Date requested", "Date due", "Status", "Date received", "Reminders sent", "Last reminder", "Priority", "Blocking", "Notes"]
CONTACTS = ["Name", "Organisation", "Party type", "Email", "Escalation contact", "Escalation email"]
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

def clean(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    return value.strip() if isinstance(value, str) else value

def parse_date(value):
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None

def email_ok(value):
    return bool(value and EMAIL.fullmatch(str(value)))

def contact_key(name, organisation):
    return ((name or "").strip().casefold(), (organisation or "").strip().casefold())

def read_rows(sheet, required):
    rows = iter(sheet.values)
    headers = [clean(x) for x in next(rows, ())]
    if any(x is not None and not isinstance(x, str) for x in headers):
        raise ValueError(f"{sheet.title}: column headers must be text")
    missing = set(required) - set(headers)
    if missing:
        raise ValueError(f"{sheet.title}: missing columns: {', '.join(sorted(missing))}")
    if len(set(x for x in headers if x)) != len([x for x in headers if x]):
        raise ValueError(f"{sheet.title}: duplicate column headers")
    records = []
    for number, row in enumerate(rows, 2):
        if all(v is None for v in row):
            continue
        record = {}
        for key, value in zip(headers, row):
            if not key:
                continue
            if value is not None:
                if key in ("Date requested", "Date due", "Date received", "Last reminder"):
                    if not isinstance(value, (date, str)):
                        raise ValueError(f"{sheet.title} row {number}: {key} must be a date or ISO date text.")
                elif key not in required or key in ("Reminders sent", "Value"):
                    if not isinstance(value, (str, int, float, date)):
                        raise ValueError(f"{sheet.title} row {number}: invalid {key} type.")
                elif not isinstance(value, str):
                    raise ValueError(f"{sheet.title} row {number}: {key} must be text.")
            record[key] = clean(value)
        records.append(record)
    return records

def import_workbook(content):
    """Read the three required sheets, preserving source fields and invalid rows."""
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("Cannot read this Excel workbook. Upload a valid .xlsx file.") from exc
    try:
        missing = {"Register", "Contacts", "Settings"} - set(wb.sheetnames)
        if missing:
            raise ValueError(f"Missing sheets: {', '.join(sorted(missing))}")
        items = read_rows(wb["Register"], REGISTER)
        contacts = read_rows(wb["Contacts"], CONTACTS)
        setting_rows = read_rows(wb["Settings"], ["Setting", "Value"])
        raw = {x["Setting"]: x["Value"] for x in setting_rows}
        settings = {
            "today": raw.get("Today"),
            "interval": raw.get("Days between reminders"),
            "escalate_after": raw.get("Reminders before escalation"),
            "heads_up": raw.get("Heads-up window (days)", 3),
        }
        validate_settings(settings)
        for i, item in enumerate(items, 2):
            item["_row"] = i
        return {"items": items, "contacts": contacts, "settings": settings, "drafts": {}, "evaluation": None, "events": []}
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Cannot read workbook rows. Check the worksheets and cell formats.") from exc
    finally:
        wb.close()

def validate_settings(s):
    if not isinstance(s.get("today"), str) or not parse_date(s["today"]):
        raise ValueError("Settings: Today must be a valid date.")
    for k in ("interval", "escalate_after", "heads_up"):
        x = s.get(k)
        if isinstance(x, bool) or not isinstance(x, int) or x < (0 if k == "heads_up" else 1):
            raise ValueError(f"Settings: {k} must be a valid whole number.")

def analyze(state):
    """Classify each row; distinguish known overdue items from email eligibility."""
    settings = state["settings"]
    today = parse_date(settings["today"])
    contacts = defaultdict(list)
    for contact in state["contacts"]:
        contacts[contact_key(contact.get("Name"), contact.get("Organisation"))].append(contact)
    ids = defaultdict(int)
    for r in state["items"]:
        ids[r.get("Item ID")] += 1
    results = []
    groups = defaultdict(list)
    for row in state["items"]:
        r = dict(row)
        errors, warnings = [], []
        status = r.get("Status")
        requested, due, received, last = (parse_date(r.get(k)) for k in ("Date requested","Date due","Date received","Last reminder"))
        count = r.get("Reminders sent")
        if not r.get("Item ID") or ids[r.get("Item ID")] > 1:
            errors.append("Missing or duplicate item ID")
        if status not in ("Open", "Received", "Cancelled"):
            errors.append("Unrecognized status")
        for field in ("Project", "Item", "Owed by", "Organisation", "Requested by"):
            if not r.get(field):
                errors.append(f"Missing {field.lower()}")
        if not requested:
            errors.append("Missing or invalid request date")
        if not due:
            errors.append("Missing or invalid due date")
        elif requested and due < requested:
            errors.append("Due date is before request date")
        if requested and requested > today:
            errors.append("Request date is after the reference date")
        if status == "Open" and r.get("Date received"):
            errors.append("Open item has a received date")
        if status == "Received" and not received:
            errors.append("Received item has no valid received date")
        if received and requested and received < requested:
            errors.append("Received date is before request date")
        if received and received > today:
            errors.append("Received date is after the reference date")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            errors.append("Invalid reminder count")
        elif count > 0 and not last:
            errors.append("Reminder history has no valid last reminder date")
        elif count == 0 and r.get("Last reminder"):
            errors.append("Last reminder exists but reminder count is zero")
        if last and (last > today or (requested and last < requested)):
            errors.append("Last reminder is outside the valid date range")
        overdue = status == "Open" and due is not None and due < today and bool(requested and due >= requested)
        days = (today - due).days if due else None
        stage = None
        classification = "Closed" if status in ("Received", "Cancelled") else "Not overdue"
        identity = contact_key(r.get("Owed by"), r.get("Organisation"))
        matches = contacts[identity]
        contact = matches[0] if len(matches) == 1 else None
        if status == "Open":
            if not email_ok(r.get("Email")):
                errors.append("Missing or invalid recipient email")
            if not contact:
                errors.append("Missing or ambiguous contact")
            elif contact.get("Email") and str(contact["Email"]).casefold() != str(r.get("Email") or "").casefold():
                errors.append("Register and Contacts emails disagree")
            if errors:
                classification = "Needs data"
            elif overdue:
                if last and (today-last).days < settings["interval"]:
                    classification = "Wait"
                else:
                    stage = "Escalation" if count >= settings["escalate_after"] else ("Firm" if count >= 1 else "Friendly")
                    classification = stage
                    if stage == "Escalation" and (not contact.get("Escalation contact") or not email_ok(contact.get("Escalation email"))):
                        warnings.append("Missing escalation contact or email; review required")
            elif due and 0 <= (due-today).days <= settings["heads_up"]:
                classification = "Due soon"
        r.update(overdue=overdue, days_overdue=days if overdue else None, stage=stage,
                 classification=classification, errors=errors, warnings=warnings, contact=contact)
        results.append(r)
        if stage:
            groups[str(r["Email"]).casefold()].append(r)
    queue = []
    for email, rows in sorted(groups.items()):
        stage = max((r["stage"] for r in rows), key=STAGES.get)
        # Source identity and all eligible rows stay together, regardless of project.
        requesters = sorted({r["Requested by"] for r in rows})
        escalations = [r["contact"] for r in rows if r["stage"] == "Escalation"]
        cc = sorted({c["Escalation email"] for c in escalations if c and c.get("Escalation contact") and email_ok(c.get("Escalation email"))})
        names = sorted({r["Owed by"] for r in rows})
        warnings = sorted({w for r in rows for w in r["warnings"]})
        if len(names) != 1:
            warnings.append("Multiple contact names share one email; resolve identity before approval")
        if len(requesters) > 1:
            warnings.append("Multiple requesters; choose a sender and obtain all requester approvals")
        group = {"key": email, "recipient": rows[0]["Owed by"], "email": email, "stage": stage,
                 "requesters": requesters, "cc": cc, "items": rows, "warnings": warnings,
                 "blocked": len(names) != 1 or any("Missing escalation" in w for w in warnings)}
        group["fingerprint"] = sha256(json.dumps(group, sort_keys=True).encode()).hexdigest()
        draft = state["drafts"].get(email)
        group["draft"] = draft if draft and draft["fingerprint"] == group["fingerprint"] else None
        queue.append(group)
    queue.sort(key=lambda g: (-STAGES[g["stage"]], g["recipient"]))
    return results, queue

def snapshot(state):
    rows, queue = analyze(state)
    return {"settings": state["settings"], "items": rows, "queue": queue, "evaluation": state["evaluation"],
            "events": state["events"][-30:], "stats": {
                "total": len(rows), "open": sum(r["Status"]=="Open" for r in rows),
                "overdue": sum(r["overdue"] for r in rows), "eligible": sum(bool(r["stage"]) for r in rows),
                "wait": sum(r["classification"]=="Wait" for r in rows),
                "exceptions": sum(bool(r["errors"]) for r in rows),
                "escalations": sum(r["stage"]=="Escalation" for r in rows),
                "due_soon": sum(r["classification"]=="Due soon" for r in rows),
                "contacts": len(queue), "blocked": sum(g["blocked"] for g in queue),
                "approved": sum(bool(g["draft"] and g["draft"]["status"]=="Approved") for g in queue),
            }}
