import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from workspace import Workspace


def candidate(**kwargs):
    return dict({"company":"Far Lantern","website":"https://far-lantern.example",
                 "source":"Public website","source_url":"https://far-lantern.example/team","observed":"2026-01-15"},**kwargs)


def route(kind,value,url="https://far-lantern.example/team",**extra):
    return dict(type=kind,value=value,url=url,status="Published candidate",date="2026-01-15",**extra)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.scratch=tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.path=Path(self.scratch.name)/"workspace.sqlite3"
        self.workspace=Workspace(self.path)

    def call(self,action,**payload):
        return self.workspace.call(action,payload)

    def stage(self,**kwargs):
        return self.call("stage",rows=[candidate(**kwargs)])["ids"][0]

    def accept(self,**kwargs):
        return self.call("review",id=self.stage(**kwargs),decision="accept")["lead_id"]

    def test_review_runs_record_membership_and_preserve_earlier_findings(self):
        self.call("stage", rows=[{"company":"Older example"}])
        first = "0" * 32
        second = "1" * 32
        self.call("stage", rows=[{"company":"Shared example"}], run={"id":first,"kind":"research"})
        result = self.call("stage", rows=[{"company":"Newest example"},{"company":"Shared example"}],
                           run={"id":second,"kind":"research"})
        self.assertEqual((result["count"],result["pending_count"]),(1,2))
        self.workspace = Workspace(self.path)
        state = self.call("state")
        self.assertEqual([r["id"] for r in state["runs"]],[second,first,"earlier"])
        entries = {r["company"]:r["runs"] for r in state["review"]}
        self.assertEqual(entries["Older example"],{})
        self.assertEqual(entries["Shared example"],{first:0,second:1})
        self.assertEqual(entries["Newest example"],{second:0})
        backup = self.call("backup")["backup"]
        self.assertEqual(backup["version"],4)
        self.call("restore",backup=backup)
        self.assertEqual(self.call("state")["runs"],state["runs"])
        backup["version"]=3
        for run in backup["tables"]["review_runs"]:
            del run["title"]
        self.call("restore",backup=backup)
        self.assertEqual(self.call("state")["runs"],state["runs"])
        backup["version"]=2
        backup["tables"].pop("review_runs")
        backup["tables"].pop("review_run_items")
        self.call("restore",backup=backup)
        self.assertEqual([r["id"] for r in self.call("state")["runs"]],["earlier"])
        self.assertEqual(len(self.call("state")["review"]),3)

    def test_project_csv_tracks_its_own_findings_and_review_decisions(self):
        first, second = "a" * 32, "b" * 32
        inbox = route("Company inbox","studio@far-lantern.example")
        phone = route("Company phone","+442070312700")
        row = candidate(contacts=[inbox,phone])
        pending, rejected = self.call("stage",rows=[row,{"company":"Rejected example"}],
                                      run={"id":first,"kind":"research","title":"First project"})["ids"]
        self.call("review",id=pending,decision="accept",edits={"contacts":[inbox]})
        self.call("review",id=rejected,decision="reject")
        other = candidate(company="Second project only",contacts=[route("Company inbox","info@second.example")])
        self.call("stage",rows=[row,other],run={"id":second,"kind":"research"})
        self.call("project-rename",id=first,title="Renamed project")
        self.workspace=Workspace(self.path)

        first_rows=self.call("project",id=first)["rows"]
        second_rows=self.call("project",id=second)["rows"]
        self.assertEqual([row["company"] for row in first_rows],["Far Lantern"])
        self.assertEqual([row["company"] for row in second_rows],["Far Lantern","Second project only"])
        self.assertEqual([row["decision"] for row in second_rows],["accepted","pending"])
        csv_rows=list(csv.DictReader(io.StringIO(self.call("project-export",id=first)["csv"].lstrip("\ufeff"))))
        self.assertEqual(csv_rows[0]["review_status"],"accepted")
        self.assertEqual(csv_rows[0]["company_email"],inbox["value"])
        self.assertEqual(csv_rows[0]["email_sources"],inbox["url"])
        self.assertEqual(csv_rows[0]["company_phone"],"")
        self.assertEqual(self.call("state")["runs"][1]["title"],"Renamed project")
        self.call("suppress",value=inbox["value"])
        self.assertNotIn(inbox["value"],self.call("project-export",id=first)["csv"])

    def test_research_checkpoints_append_without_overwriting_review_or_name(self):
        run="1"*32
        source=route("Company inbox","studio@far-lantern.example")
        row=candidate(contacts=[source])
        details={"id":run,"kind":"research","title":"Original","append":True}
        first=self.call("stage",rows=[row],run=dict(details,summary="First batch"))
        self.call("review",id=first["ids"][0],decision="accept")
        self.call("project-rename",id=run,title="Renamed during search")
        self.workspace=Workspace(self.path)
        self.assertEqual(self.call("project-export",id=run)["count"],1)
        second=self.call("stage",rows=[row,{"company":"Later company"}],run=dict(details,summary="Second batch"))
        self.assertEqual((second["count"],second["pending_count"]),(1,1))
        self.call("stage",rows=[],run=dict(details,summary="Finished"))
        project=self.call("state")["runs"][0]
        self.assertEqual((project["title"],project["summary"],project["count"]),("Renamed during search","Finished",2))
        self.assertEqual([r["decision"] for r in self.call("project",id=run)["rows"]],["accepted","pending"])

    def test_project_title_upgrade_uses_target_and_preserves_custom_names(self):
        legacy, custom = "a" * 32, "b" * 32
        self.call("stage",rows=[candidate(sector="marketing agency")],
                  run={"id":legacy,"kind":"research",
                       "title":"A Go High-Level alternative for agencies where it helps with… · United Kingdom"})
        self.call("stage",rows=[],run={"id":custom,"kind":"research","title":"Next quarter… · London"})
        with self.workspace.connect() as db:
            db.execute("PRAGMA user_version=4")
        self.workspace=Workspace(self.path)
        titles={run["id"]:run["title"] for run in self.call("state")["runs"]}
        self.assertEqual(titles[legacy],"UK Marketing Agencies · CRM & Funnels")
        self.assertEqual(titles[custom],"Next quarter… · London")
        self.assertEqual(self.call("project",id=legacy)["rows"][0]["company"],"Far Lantern")

    def test_office_labels_survive_review_backup_and_both_csv_exports(self):
        run="a"*32
        phone=route("Company phone","+441632960043",office="London")
        staged=self.call("stage",rows=[candidate(contacts=[phone])],run={"id":run,"kind":"scan"})
        lead=self.call("review",id=staged["ids"][0],decision="accept")["lead_id"]
        self.call("restore",backup=self.call("backup")["backup"])
        self.assertEqual(self.call("project",id=run)["rows"][0]["contacts"][0]["office"],"London")
        for output in (self.call("project-export",id=run),self.call("export",ids=[lead])):
            cells=next(csv.DictReader(io.StringIO(output["csv"].lstrip("\ufeff"))))
            self.assertEqual(cells["company_phone_offices"],"London office (+441632960043)")
            self.assertEqual(json.loads(cells["contact_evidence_json"])[0]["office"],"London")

    def test_outreach_export_requires_a_source_and_keeps_company_and_person_routes_separate(self):
        team = "https://far-lantern.example/team"
        rows = [
            candidate(contacts=[route("Company inbox","studio@far-lantern.example")]),
            candidate(observed="2026-01-16", contacts=[route("Company phone","+441632960042",office="London")]),
            candidate(name="Jamie Test",role="Founder",role_source_url=team,
                      contacts=[route("Named work email","jamie.test@far-lantern.example")]),
            candidate(name="Rowan Vale",role="Managing Director",role_source_url=team),
            candidate(name="Rory North",role="CEO at Different Company",role_source_url=team,
                      contacts=[route("Named work email","rory.north@far-lantern.example")]),
            candidate(name="Ellis March",role="Producer",role_source_url=team,
                      contacts=[route("Company inbox","studio@far-lantern.example")]),
            candidate(name="Morgan Day",role="Producer",role_source_url=team,
                      contacts=[route("Named work email","morgan.day@other-business.example")]),
            candidate(company="Form only",website="https://form-only.example/",
                      contacts=[route("Business form","https://form-only.example/contact")]),
        ]
        run="e"*32
        self.call("stage",rows=rows,run={"id":run,"kind":"research"})
        results=self.call("project",id=run)["rows"]
        self.assertEqual(len(results),7)
        self.assertNotIn("Rory North",{r["name"] for r in results})
        self.assertEqual(self.call("state")["runs"][0]["count"],7)
        downloaded=list(csv.DictReader(io.StringIO(self.call("project-export",id=run)["csv"].lstrip("\ufeff"))))
        self.assertEqual([(r["name"],r["contact_scope"]) for r in downloaded],
                         [("","Company (shared)"),("Jamie Test","Named person")])
        shared,named=downloaded
        self.assertEqual(shared["company_email"],"studio@far-lantern.example")
        self.assertEqual(shared["company_phone_offices"],"London office (+441632960042)")
        self.assertEqual(named["role_source_url"],team)
        self.assertEqual(named["email_sources"],team)
        self.assertFalse(named["company_email"])
        self.assertEqual(self.call("project-export",id=run,scope="research")["count"],7)
        imported=self.call("import",csv=self.call("project-export",id=run)["csv"])
        self.assertEqual(self.call("project-export",id=imported["run_id"])["count"],2)

    def test_evidence_and_shortlist_survive_restart_and_export(self):
        cid=self.accept(contacts=[route("Company inbox","studio@far-lantern.example")])
        pid=self.accept(name="Jamie Test",role="Producer",role_source_url="https://far-lantern.example/team",
            contacts=[route("Named work email","jamie@far-lantern.example"),route("Direct business phone","+44 1632 960041")])
        self.call("save",id=pid,saved=True)
        self.workspace=Workspace(self.path)
        leads={r["id"]:r for r in self.call("state")["leads"]}
        self.assertTrue(leads[pid]["saved"])
        self.assertEqual({c["scope"] for c in leads[pid]["contacts"]},{"person","company"})
        self.assertEqual({c["scope"] for c in leads[cid]["contacts"]},{"company"})
        self.assertEqual(leads[pid]["role_status"],"Source-observed")
        out=list(csv.DictReader(io.StringIO(self.call("export",ids=[pid])["csv"].lstrip("\ufeff"))))
        self.assertEqual(len(out),1)
        self.assertEqual(out[0]["named_work_email"],"jamie@far-lantern.example")
        evidence=json.loads(out[0]["contact_evidence_json"])
        self.assertTrue(all(c["url"] and c["date"] and c["permitted_use"]=="Unassessed" for c in evidence))
        self.assertEqual({c["type"] for c in evidence},{"Company inbox","Named work email","Direct business phone"})

    def test_sharing_requires_company_identifier(self):
        self.accept(contacts=[route("Company phone","+44 1632 960040")])
        person=self.accept(website="https://elsewhere.example",name="Unrelated Person")
        self.assertFalse(next(r for r in self.call("state")["leads"] if r["id"]==person)["usable"])

    def test_supplied_consumer_and_form_validation(self):
        f=self.accept(name="Test User",contacts=[
            route("Business form","javascript:alert(1)"),route("Named work email","sample@gmail.com"),
            route("Professional profile","https://corp.example/account"),route("Direct business phone","+44 1632 960044",url="")])
        r=self.call("state")["leads"][0]
        self.assertEqual([(c["type"],c["ownership"]) for c in r["contacts"]],[("Unconfirmed phone","Unconfirmed")])
        clean=self.accept(company="Empty",name="Other User",website="",contacts=[route("Company inbox","user@hotmail.com")])
        self.assertEqual(self.call("export",ids=[clean])["count"],0)
        with self.assertRaises(ValueError):self.call("save",id=clean,saved=True)
        self.assertNotEqual(f,clean)

    def test_duplicate_refresh_new_evidence_retains_edits_and_rejection(self):
        first=self.accept(contacts=[route("Company inbox","studio@far-lantern.example")])
        self.call("edit",id=first,fields={"company":"Renamed Lantern"})
        match=self.stage(contacts=[route("Company inbox","studio@far-lantern.example",url="https://far-lantern.example/contact")])
        self.assertEqual(self.call("state")["review"][0]["match"],"duplicate")
        self.assertEqual(self.call("review",id=match,decision="accept")["lead_id"],first)
        r=self.call("state")["leads"][0]
        self.assertEqual((len(r["contacts"]),r["company"]),(2,"Renamed Lantern"))
        q=self.stage(company="Rejected",website="https://rejected.example")
        self.call("review",id=q,decision="reject")
        r=candidate(company="Rejected",website="https://rejected.example",observed="2026-12-10")
        self.assertEqual(self.call("stage",rows=[r])["count"],0)
        self.assertEqual(self.call("review",id=match,decision="accept")["lead_id"],first)

    def test_role_changes_and_employer_conflicts(self):
        profile="https://www.linkedin.com/in/synthetic-jamie-prospectra"
        pid=self.accept(name="Jamie Test",role="Producer",role_source_url="https://far-lantern.example/team",profile=profile)
        q=self.stage(name="Jamie Test",role="Director",profile=profile)
        state=self.call("state")
        self.assertEqual(state["review"][0]["match"],"conflict")
        with self.assertRaises(ValueError):self.call("review",id=q,decision="accept")
        self.call("review",id=q,decision="accept",resolution="link",target_id=pid)
        self.assertEqual({c["role"] for c in self.call("state")["leads"][0]["claims"]},{"Producer","Director"})
        q=self.stage(name="Jamie Test",role="Director",profile=profile,website="https://other.example",company="Other")
        with self.assertRaises(ValueError):self.call("review",id=q,decision="accept",resolution="link",target_id=pid)
        self.call("review",id=q,decision="accept",resolution="separate")
        self.assertEqual(len(self.call("state")["leads"]),2)

    def test_filename_and_source_ids_master_import_holds(self):
        raw="Company name,Full name,Work or company inbox,Other phone (unconfirmed),Lead ID,Source record ids,Contact restriction,Suppression status\nFar Lantern,Example User,info@far-lantern.example,01632 960042,LEAD-5,A12 | A13,Hold until governance review,review_pending\n"
        self.assertTrue(self.call("import-preview",csv=raw)["rows"][0]["held"])
        idx=self.call("import",csv=raw)["ids"][0]
        self.call("review",id=idx,decision="accept")
        r=self.call("state")["leads"][0]
        self.assertEqual(r["source_ids"],{"source_id":"LEAD-5","source_record_ids":"A12 | A13"})
        self.assertTrue(r["held"])
        self.assertFalse(r["contacts"])
        self.assertEqual(self.call("export",ids=[r["id"]])["count"],0)
        self.assertEqual(self.call("import-preview",csv=raw)["rows"][0]["match"],"duplicate")

    def test_explicit_restriction_and_persistent_normalized_suppression(self):
        val="team@far-lantern.example"
        self.accept(contacts=[route("Company inbox",val),route("Company phone","+44 (0)1632 960044")])
        original=self.call("backup")["backup"]
        row=candidate(company="Other",contacts=[{"type":"Company inbox","value":val.upper(),"suppressed":True}])
        self.call("stage",rows=[row])
        self.call("suppress",value="+44 1632 960044")
        self.assertFalse(self.call("state")["leads"][0]["contacts"])
        self.assertNotIn(val,json.dumps(self.call("backup")))
        self.call("restore",backup=original)
        self.assertFalse(self.call("state")["leads"][0]["contacts"])
        q=self.stage(contacts=[route("Company inbox",val)])
        self.assertFalse(next(x for x in self.call("state")["review"] if x["id"]==q)["contacts"])

    def test_csv_preview_in_batch_formula_safety_and_legacy_restore(self):
        raw="company,website,company_phone,source_url\n=Two,https://two.example,+44 1632 960046,javascript:boo\n=Two,https://two.example,+44 1632 960046,javascript:boo\n"
        self.assertEqual([r["match"] for r in self.call("import-preview",csv=raw)["rows"]],["new","duplicate"])
        self.assertFalse(self.call("state")["review"])
        ids=self.call("import",csv=raw)["ids"]
        self.assertEqual(len(ids),1)
        lid=self.call("review",id=ids[0],decision="accept")["lead_id"]
        row=list(csv.DictReader(io.StringIO(self.call("export",ids=[lid])["csv"].lstrip("\ufeff"))))[0]
        self.assertEqual(row["company"],"'=Two")
        self.assertTrue(row["company_phone"].startswith("'+44"))
        self.assertFalse(row["source_url"])
        data=self.call("restore",backup={"version":1,"leads":[candidate(id="legacy1",company="Legacy Example",saved=True)]})
        self.assertTrue(data["legacy"])
        self.assertEqual(self.call("state")["review"][0]["source_ids"]["source_id"],"legacy1")

    def test_backup_roundtrip_restore_failure_is_atomic(self):
        pid=self.accept(name="Mira Example",role="Producer",profile="https://linkedin.com/in/mira-example-synthetic",
                        contacts=[route("Named work email","mira@far-lantern.example")])
        self.call("save",id=pid,saved=True)
        self.call("history",kind="Scan",summary="1 page",pages=[{"url":"https://far-lantern.example/contact","status":"Read"}])
        backup=self.call("backup")["backup"]
        self.workspace=Workspace(Path(self.scratch.name)/"restored.sqlite3")
        self.call("restore",backup=backup)
        restored=self.call("state")
        self.assertTrue(restored["leads"][0]["saved"])
        self.assertEqual(restored["history"][1]["pages"][0]["status"],"Read")
        bad=json.loads(json.dumps(backup))
        bad["tables"]["evidence"][0]["data"]="{}"
        with self.assertRaises(ValueError):self.call("restore",backup=bad)
        self.assertEqual(self.call("state"),restored)


if __name__=="__main__":
    unittest.main()
