"""Tests use the supplied workbook. Model doubles are only used in tests."""
from copy import deepcopy
from io import BytesIO
from openpyxl import load_workbook
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import rules, ai, store
from app.main import app

SAMPLE = Path(__file__).resolve().parents[1]/"data"/"sample.xlsx"

def fixture():
    return rules.import_workbook(SAMPLE.read_bytes())

def fake_model(group):
    return {"subject":"Outstanding deliverables follow-up",
            "opening":"Could you please provide an update on the outstanding deliverables?",
            "closing":"Thank you for your assistance.",
            "tone":group["stage"], "item_ids":[r["Item ID"] for r in group["items"]]}

class RuleTests(unittest.TestCase):
    def setUp(self):
        self.state=fixture()
        self.rows,self.groups=rules.analyze(self.state)
        self.byid={r["Item ID"]:r for r in self.rows}

    def test_workbook_counts(self):
        stats=rules.snapshot(self.state)["stats"]
        for k,v in {"total":42,"open":34,"overdue":23,"eligible":18,"wait":4,"exceptions":3,"escalations":4,"contacts":13,"blocked":2,"due_soon":4}.items():
            self.assertEqual(stats[k],v,k)

        for status, count in (("Received",7),("Cancelled",1)):
            self.assertEqual(sum(r["Status"] == status for r in self.rows), count)
        for stage in ("Friendly","Firm"):
            self.assertEqual(sum(r["stage"] == stage for r in self.rows), 7)
        self.assertEqual(sum(r["overdue"] and not r["Email"] for r in self.rows), 1)
        self.assertEqual(sum(r["Status"] == "Open" and bool(r["errors"]) for r in self.rows), 3)

    def test_today_is_not_overdue(self):
        self.assertFalse(self.byid["OI-008"]["overdue"])
        self.assertEqual(self.byid["OI-008"]["classification"],"Due soon")

    def test_closed_items_never_eligible(self):
        for r in self.rows:
            if r["Status"] in ("Received","Cancelled"):
                self.assertIsNone(r["stage"])
                self.assertFalse(r["overdue"])

    def test_exact_interval_and_wait(self):
        self.assertEqual(self.byid["OI-021"]["stage"],"Firm") # exactly seven days
        self.assertEqual(self.byid["OI-027"]["classification"],"Wait") # six days
        self.assertEqual(self.byid["OI-037"]["classification"],"Wait")

    def test_mixed_stages_one_group(self):
        g=next(g for g in self.groups if g["recipient"]=="Avery Stone")
        self.assertEqual(g["stage"],"Escalation")
        self.assertEqual({r["Item ID"] for r in g["items"]},{"OI-001","OI-002","OI-003","OI-004"})
        self.assertEqual(set(g["requesters"]),{"Dana Kessler","Reid Calloway"})
        self.assertEqual(g["cc"],["renee.okafor@corvane.example"])
        self.assertFalse(g["blocked"])

    def test_missing_escalation(self):
        for name in ["Omar Haddad","Wesley Tan"]:
            g=next(g for g in self.groups if g["recipient"]==name)
            self.assertTrue(g["blocked"])
            self.assertEqual(g["cc"],[])

    def test_data_errors_preserved(self):
        self.assertIn("Missing or invalid recipient email",self.byid["OI-019"]["errors"])
        self.assertTrue(self.byid["OI-019"]["overdue"])
        self.assertIn("Missing or invalid due date",self.byid["OI-020"]["errors"])
        self.assertIn("Due date is before request date",self.byid["OI-032"]["errors"])
        self.assertFalse(self.byid["OI-032"]["overdue"])

    def test_reminder_history_inconsistent(self):
        for value,last in [(-1,None),(2,None),(0,"2026-12-21"),(1,"2026-12-31")]:
            s=fixture()
            s["items"][0].update({"Reminders sent":value,"Last reminder":last})
            rows,_=rules.analyze(s)
            self.assertEqual(rows[0]["classification"],"Needs data")

    def test_policy_change_to_ten_days(self):
        self.state["settings"]["interval"]=10
        rows,_=rules.analyze(self.state)
        byid={r["Item ID"]:r for r in rows}
        self.assertEqual(byid["OI-021"]["classification"],"Wait")
        self.assertEqual(byid["OI-001"]["stage"],"Escalation")

    def test_duplicate_item_ids_are_flagged(self):
        self.state["items"][1]["Item ID"]=self.state["items"][0]["Item ID"]
        rows,_=rules.analyze(self.state)
        self.assertTrue(all("Missing or duplicate item ID" in r["errors"] for r in rows[:2]))

    def test_conflicting_contact_email(self):
        self.state["items"][0]["Email"]="wrong@bad.example"
        rows,_=rules.analyze(self.state)
        self.assertIn("Register and Contacts emails disagree",rows[0]["errors"])

    def test_invalid_file(self):
        with self.assertRaises(ValueError): rules.import_workbook(b"not an xlsx")

class AITests(unittest.TestCase):
    def setUp(self):
        self.g=rules.analyze(fixture())[1][0]

    def test_output_contains_exact_source_lines(self):
        result=ai.generate(self.g,self.g["requesters"][0],model=fake_model)
        self.assertTrue(result["valid"])
        for r in self.g["items"]:
            for value in (r["Item ID"],r["Item"],r["Date due"]):
                self.assertIn(value,result["body"])

    def test_missing_item_rejected(self):
        output=fake_model(self.g);output["item_ids"]=[]
        self.assertFalse(ai.check_output(self.g,output)["Every eligible item exactly once"])

    def test_duplicate_item_rejected(self):
        output=fake_model(self.g);output["item_ids"].append(output["item_ids"][0])
        self.assertFalse(ai.check_output(self.g,output)["Every eligible item exactly once"])

    def test_invented_deadline_rejected(self):
        output=fake_model(self.g);output["closing"]="Please deliver by January 3."
        self.assertFalse(ai.check_output(self.g,output)["No obvious unsupported dates, numbers or addresses"])

    def test_wrong_tone_rejected(self):
        output=fake_model(self.g);output["tone"]="Friendly"
        self.assertFalse(ai.check_output(self.g,output)["Correct stage"])

    def test_bad_subject_rejected(self):
        output=fake_model(self.g);output["subject"]="Reminder\nCC: extra"
        self.assertFalse(ai.check_output(self.g,output)["No line breaks in subject"])

    def test_model_unavailable_no_fallback(self):
        with patch.dict("os.environ",{"OPENAI_API_KEY":""}):
            with self.assertRaises(RuntimeError): ai.call_model(self.g)

class APITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=store.DB;store.DB=Path(self.tmp.name)/"test.sqlite"
        self.client=TestClient(app)
        self.state=self.client.post("/api/sample").json()

    def tearDown(self):
        store.DB=self.old;self.tmp.cleanup()

    def make_draft(self,name):
        g=next(g for g in self.state["queue"] if g["recipient"]==name)
        # Patch the generation boundary: no real API call in test suite.
        with patch("app.main.ai.generate",side_effect=lambda group,sender: ORIGINAL_GENERATE(group,sender,model=fake_model)):
            resp=self.client.post("/api/draft",json={"key":g["key"],"sender":g["requesters"][0]})
        self.assertEqual(resp.status_code,200,resp.text)
        self.state=resp.json()
        return next(g for g in self.state["queue"] if g["recipient"]==name)

    def decision(self,g,reviewed,body=None):
        d=g["draft"]
        return self.client.post("/api/decision",json={"key":g["key"],"decision":"Approved","subject":d["subject"],"body":body if body is not None else d["body"],"reviewed":reviewed,"fingerprint":d["fingerprint"]})

    def test_approval_and_receive_invalidates_draft(self):
        g=self.make_draft("Avery Stone")
        self.assertEqual(self.decision(g,[g["requesters"][0]]).status_code,400)
        approved=self.decision(g,g["requesters"]);self.assertEqual(approved.status_code,200)
        self.assertEqual(approved.json()["stats"]["approved"],1)
        r=self.client.post("/api/receive",json={"row":g["items"][0]["_row"]})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["stats"]["overdue"],22)
        self.assertEqual(r.json()["stats"]["approved"],0)
        self.assertEqual(self.decision(g,g["requesters"]).status_code,409)

    def test_blocked_escalation_cannot_approve(self):
        g=self.make_draft("Omar Haddad")
        self.assertEqual(self.decision(g,g["requesters"]).status_code,400)

    def test_edit_cannot_remove_source_line(self):
        g=self.make_draft("Daniel Cho")
        self.assertEqual(self.decision(g,g["requesters"],"Please send this soon.").status_code,400)

    def test_manual_edit_with_invented_deadline_rejected(self):
        g=self.make_draft("Daniel Cho")
        body=g["draft"]["body"]+"\nPlease deliver by January 3."
        self.assertEqual(self.decision(g,g["requesters"],body).status_code,400)

    def test_no_api_key_does_not_generate(self):
        g=self.state["queue"][0]
        with patch.dict("os.environ",{"OPENAI_API_KEY":""}):
            r=self.client.post("/api/draft",json={"key":g["key"],"sender":g["requesters"][0]})
        self.assertEqual(r.status_code,503)
        self.assertIsNone(self.client.get("/api/state").json()["queue"][0]["draft"])

    def test_correction_restores_eligible_item(self):
        r=next(r for r in self.state["items"] if r["Item ID"]=="OI-019")
        res=self.client.post("/api/correct",json={"row":r["_row"],"email":"felix@fiction.example"})
        self.assertEqual(res.status_code,200,res.text)
        self.assertEqual(res.json()["stats"]["eligible"],19)

    def test_reexport_reimports(self):
        res=self.client.get("/api/export")
        self.assertEqual(res.status_code,200)
        state=rules.import_workbook(res.content)
        self.assertEqual(rules.snapshot(state)["stats"]["total"],42)

    def approve_draft(self, name):
        g = self.make_draft(name)
        result = self.decision(g, g["requesters"])
        self.assertEqual(result.status_code, 200)
        return next(x for x in result.json()["queue"] if x["key"] == g["key"])

    def test_restored_policy_does_not_restore_approval(self):
        changed = self.approve_draft("Yusuf Demir")
        stable = self.approve_draft("Daniel Cho")
        for interval in (10, 7):
            response = self.client.put("/api/settings", json=dict(self.state["settings"], interval=interval))
            self.assertEqual(response.status_code, 200)
            drafts = store.load()["drafts"]
            self.assertNotIn(changed["key"], drafts)
            self.assertEqual(drafts[stable["key"]], stable["draft"])
        current = next(g for g in response.json()["queue"] if g["key"] == changed["key"])
        self.assertIsNone(current["draft"])

    def test_restored_due_date_does_not_restore_draft(self):
        group = self.make_draft("Daniel Cho")
        item = group["items"][0]
        for due in (self.state["settings"]["today"], item["Date due"]):
            response = self.client.post("/api/correct", json={"row":item["_row"], "due":due})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(group["key"], store.load()["drafts"])

    def test_failed_regeneration_preserves_approval(self):
        g = self.approve_draft("Avery Stone")
        request = {"key":g["key"], "sender":g["requesters"][0]}
        with patch("app.main.ai.generate", return_value={"valid":False}):
            self.assertEqual(self.client.post("/api/draft", json=request).status_code, 422)
        self.assertEqual(store.load()["drafts"][g["key"]], g["draft"])
        with patch("app.main.ai.generate", side_effect=RuntimeError("AI request failed.")):
            self.assertEqual(self.client.post("/api/draft", json=request).status_code, 503)
        self.assertEqual(store.load()["drafts"][g["key"]], g["draft"])

    def test_regeneration_clears_reviews(self):
        self.approve_draft("Avery Stone")
        regenerated = self.make_draft("Avery Stone")["draft"]
        self.assertEqual(regenerated["status"], "Draft")
        self.assertEqual(regenerated["reviewed"], [])

    def test_invalid_cell_type_preserves_workspace(self):
        self.approve_draft("Daniel Cho")
        before = store.load()
        for sheet, cell, field in (("Register","I2","Requested by"), ("Contacts","A2","Name"),
                                   ("Register","K2","Date due")):
            with self.subTest(field=field):
                book = load_workbook(BytesIO(SAMPLE.read_bytes()))
                book[sheet][cell] = 123
                book[sheet][cell].number_format = "General"
                buffer = BytesIO()
                book.save(buffer)
                book.close()
                response = self.client.post("/api/import", files={"file":("edited.xlsx",buffer.getvalue())})
                self.assertEqual(response.status_code, 400)
                self.assertIn(f"{sheet} row 2: {field}", response.json()["detail"])
                self.assertEqual(store.load(), before)

    def test_failed_snapshot_preserves_workspace(self):
        self.approve_draft("Daniel Cho")
        before = store.load()
        with patch("app.main.rules.snapshot", side_effect=ValueError("Invalid source data")):
            response = self.client.post("/api/sample")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(store.load(), before)

    def test_contact_correction_normalizes_related_rows(self):
        state = store.load()
        first, second = state["items"][:2]
        first["Owed by"] = first["Owed by"].upper()
        second["Organisation"] = second["Organisation"].lower()
        store.save(state)
        email = "new@fiction.example"
        response = self.client.post("/api/correct", json={"row":first["_row"],"email":email})
        self.assertEqual(response.status_code, 200)
        for row in response.json()["items"][:2]:
            self.assertEqual(row["Email"], email)
            self.assertEqual(row["contact"]["Email"], email)
            self.assertFalse(row["errors"])

    def test_invalid_settings(self):
        res=self.client.put("/api/settings",json={"today":"2026-12-29","interval":0,"escalate_after":2,"heads_up":3})
        self.assertEqual(res.status_code,400)

    def test_evaluation_records_real_check_results_from_test_double(self):
        with patch("app.main.ai.generate",side_effect=lambda group,sender: ORIGINAL_GENERATE(group,sender,model=fake_model)):
            res=self.client.post("/api/evaluate")
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.json()["evaluation"]["total"],4)
        self.assertTrue(res.json()["evaluation"]["negative_control"]["rejected"])

ORIGINAL_GENERATE = ai.generate
if __name__=="__main__": unittest.main()
