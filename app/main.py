"""Local FastAPI backend. Nothing in the application sends email."""
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from openpyxl import Workbook
from . import rules, ai, store

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title="ChaserIQ", version="1.0")
app.mount("/static", StaticFiles(directory=ROOT/"static"), name="static")

def get_state():
    state = store.load()
    if state is None:
        raise HTTPException(409, "Import a workbook to begin.")
    return state

def event(state, message):
    state["events"].append({"time": datetime.now(timezone.utc).isoformat(), "message":message})

def lookup(state, key):
    group = next((g for g in rules.analyze(state)[1] if g["key"]==key),None)
    if not group:
        raise HTTPException(404, "No eligible items for this recipient.")
    return group

def imported(content):
    try:
        state = rules.import_workbook(content)
        event(state,"Imported workbook")
        snapshot = rules.snapshot(state)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    store.save(state)
    return snapshot

def save_source_change(st):
    snapshot = rules.snapshot(st)
    # Only current fingerprints survive, even if a later edit restores old inputs.
    st["drafts"] = {g["key"]: g["draft"] for g in snapshot["queue"] if g["draft"]}
    store.save(st)
    return snapshot

@app.get("/")
def home():
    return FileResponse(ROOT/"static"/"index.html")

@app.get("/api/state")
def state_api():
    with store.LOCK:
        state = store.load()
        return rules.snapshot(state) if state else None

@app.post("/api/sample")
def sample():
    with store.LOCK:
        return imported((ROOT/"data"/"sample.xlsx").read_bytes())

@app.post("/api/import")
async def upload(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(400, "Upload an .xlsx workbook.")
    content = await file.read(5_000_001)
    if len(content)>5_000_000:
        raise HTTPException(413,"Workbook must be at most 5 MB.")
    with store.LOCK:
        return imported(content)

class Settings(BaseModel):
    today: str
    interval: int
    escalate_after: int
    heads_up: int

@app.put("/api/settings")
def settings(body: Settings):
    with store.LOCK:
        st=get_state()
        try:
            rules.validate_settings(body.model_dump())
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc
        st["settings"]=body.model_dump()
        st["evaluation"]=None
        event(st,"Updated reminder policy; queue recalculated")
        return save_source_change(st)

class DraftRequest(BaseModel):
    key: str
    sender: str

@app.post("/api/draft")
def draft(body: DraftRequest):
    with store.LOCK:
        st=get_state()
        g=lookup(st,body.key)
    try:
        result=ai.generate(g,body.sender)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503,str(exc)) from exc
    with store.LOCK:
        st=get_state()
        current=lookup(st,body.key)
        if g["fingerprint"]!=current["fingerprint"]:
            raise HTTPException(409,"The source items changed. Generate again.")
        if not result["valid"] and (current["draft"] or {}).get("status") == "Approved":
            raise HTTPException(422, "Regeneration failed validation. Your approved draft was preserved.")
        result.update(fingerprint=g["fingerprint"],sender=body.sender,status="Draft" if result["valid"] else "Rejected",reviewed=[])
        st["drafts"][body.key]=result
        event(st,f"{'Generated' if result['valid'] else 'Rejected by checks'} AI draft for {g['recipient']}")
        store.save(st)
        return rules.snapshot(st)

class Decision(BaseModel):
    key: str
    decision: str
    subject: str = ""
    body: str = ""
    reviewed: list[str] = []
    fingerprint: str

@app.post("/api/decision")
def decide(body: Decision):
    with store.LOCK:
        st=get_state(); g=lookup(st,body.key); d=g["draft"]
        if not d or d["fingerprint"]!=body.fingerprint or not d["valid"]:
            raise HTTPException(409,"Generate a valid current draft first.")
        if body.decision not in ("Approved","Skipped"):
            raise HTTPException(400,"Invalid decision.")
        if body.decision=="Approved":
            if g["blocked"]:
                raise HTTPException(400,"Resolve missing escalation or recipient identity before approving.")
            if set(body.reviewed)!=set(g["requesters"]):
                raise HTTPException(400,"All source requesters must be marked as reviewed.")
            if not body.subject.strip() or not body.body.strip() or len(body.subject)>200 or len(body.body)>20000 or "\n" in body.subject or "\r" in body.subject:
                raise HTTPException(400,"Enter a valid subject and body.")
            try:
                ai.check_edited_email(g,d,body.subject,body.body)
            except ValueError as exc:
                raise HTTPException(400,str(exc)) from exc
            d.update(subject=body.subject.strip(),body=body.body.strip(),reviewed=body.reviewed)
        d["status"]=body.decision
        st["drafts"][body.key]=d
        event(st,f"{body.decision} draft for {g['recipient']} (no email sent)")
        store.save(st)
        return rules.snapshot(st)

class Receive(BaseModel):
    row: int

@app.post("/api/receive")
def receive(body: Receive):
    with store.LOCK:
        st=get_state()
        item=next((r for r in st["items"] if r["_row"]==body.row),None)
        if not item or item["Status"]!="Open":
            raise HTTPException(400,"Choose an open item.")
        if not rules.parse_date(item["Date requested"]) or rules.parse_date(item["Date requested"])>rules.parse_date(st["settings"]["today"]):
            raise HTTPException(400,"Correct the request date first.")
        item.update({"Status":"Received","Date received":st["settings"]["today"]})
        st["evaluation"]=None
        event(st,f"Marked {item['Item ID']} received")
        return save_source_change(st)

class Correction(BaseModel):
    row: int
    due: str | None = None
    email: str | None = None
    escalation_name: str | None = None
    escalation_email: str | None = None

@app.post("/api/correct")
def correct(body: Correction):
    with store.LOCK:
        st=get_state()
        item=next((r for r in st["items"] if r["_row"]==body.row),None)
        if not item or item["Status"]!="Open":
            raise HTTPException(400,"Choose an open item.")
        if body.due is not None:
            if not rules.parse_date(body.due) or not rules.parse_date(item["Date requested"]) or rules.parse_date(body.due)<rules.parse_date(item["Date requested"]):
                raise HTTPException(400,"Due date must be valid and on or after the request date.")
            item["Date due"]=body.due
        identity = rules.contact_key(item["Owed by"], item["Organisation"])
        matches = [c for c in st["contacts"] if rules.contact_key(c["Name"], c["Organisation"]) == identity]
        if body.email is not None or body.escalation_email is not None or body.escalation_name is not None:
            if len(matches)!=1:
                raise HTTPException(400,"Correct the contact record in Excel and reimport.")
            contact=matches[0]
            if body.email is not None:
                if not rules.email_ok(body.email) or not body.email.lower().endswith(".example"):
                    raise HTTPException(400,"Use a made-up email ending in .example.")
                contact["Email"]=body.email
                for r in st["items"]:
                    if rules.contact_key(r["Owed by"], r["Organisation"]) == identity:
                        r["Email"]=body.email
            if body.escalation_email is not None or body.escalation_name is not None:
                if not body.escalation_name or not rules.email_ok(body.escalation_email) or not body.escalation_email.lower().endswith(".example"):
                    raise HTTPException(400,"Enter both a made-up escalation name and .example email.")
                contact.update({"Escalation contact":body.escalation_name,"Escalation email":body.escalation_email})
        st["evaluation"]=None
        event(st,f"User corrected source data for {item['Item ID']}")
        return save_source_change(st)

@app.post("/api/evaluate")
def evaluate():
    with store.LOCK:
        st=get_state(); _,queue=rules.analyze(st)
        # Select real groups by rule, not hard-coded recipients or expected AI answers.
        candidates=[]
        for stage in ("Friendly","Firm","Escalation"):
            g=next((g for g in queue if g["stage"]==stage and not g["blocked"]),None)
            if g: candidates.append(g)
        tricky=next((g for g in queue if g["blocked"]),None)
        if tricky: candidates.append(tricky)
        baseline={g["key"]:g["fingerprint"] for g in queue}
    cases=[]
    negative_control=None
    for g in candidates:
        try:
            result=ai.generate(g,g["requesters"][0])
        except RuntimeError as exc:
            raise HTTPException(503,str(exc)) from exc
        if result["valid"] and negative_control is None:
            altered=dict(result["copy"]); altered["closing"]="Please deliver by January 3."
            rejected=not ai.check_output(g,altered)["No obvious unsupported dates, numbers or addresses"]
            negative_control={"description":"Deliberately inserted a made-up deadline into a copy of a valid model response.", "rejected":rejected}
        cases.append({"recipient":g["recipient"],"stage":g["stage"],"passed":result["valid"],"checks":result["checks"],"item_count":len(g["items"])})
    with store.LOCK:
        st=get_state()
        if baseline!={g["key"]:g["fingerprint"] for g in rules.analyze(st)[1]}:
            raise HTTPException(409,"Workbook changed; rerun evaluation.")
        st["evaluation"]={"cases":cases,"negative_control":negative_control,"passed":sum(c["passed"] for c in cases),"total":len(cases),
                          "checked_at":datetime.now(timezone.utc).isoformat(),"method":"Live model calls; structural and source coverage checks, not a semantic accuracy guarantee."}
        event(st,"Ran live AI evaluation")
        store.save(st)
        return rules.snapshot(st)

@app.get("/api/export")
def export():
    with store.LOCK:
        st=get_state()
        wb=Workbook(); ws=wb.active; ws.title="Register"; ws.append(rules.REGISTER)
        for r in st["items"]: ws.append([r.get(k) for k in rules.REGISTER])
        contacts=wb.create_sheet("Contacts"); contacts.append(rules.CONTACTS)
        for r in st["contacts"]: contacts.append([r.get(k) for k in rules.CONTACTS])
        settings=wb.create_sheet("Settings"); settings.append(["Setting","Value"])
        for label,key in [("Today","today"),("Days between reminders","interval"),("Reminders before escalation","escalate_after"),("Heads-up window (days)","heads_up")]:
            settings.append([label,st["settings"][key]])
        audit=wb.create_sheet("Activity"); audit.append(["Timestamp (UTC)","Event"])
        for e in st["events"]: audit.append([e["time"],e["message"]])
        for sheet in wb:
            sheet.freeze_panes="A2"; sheet.auto_filter.ref=sheet.dimensions
            for cell in sheet[1]: cell.font=__import__("openpyxl").styles.Font(bold=True)
        out=BytesIO(); wb.save(out); out.seek(0)
        return StreamingResponse(out,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=chaseriq-register.xlsx"})
