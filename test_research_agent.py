import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from research_agent import codex_search_companies, discovery_queries, plan_for, qualify_company, research
from web_discovery import DiscoveryError
from workspace import Workspace

STUDIO = "https://sample-studio.example/"
OTHER = "https://example.org/"
DIRECTORY = "https://member-directory.example/"
ITEM = {"company": "Example Studio", "website": STUDIO, "location": "Bristol, UK", "sector": "Animation",
        "source": "Public directory", "source_url": DIRECTORY}
PLAN = {"industries": ["animation"], "roles": ["production manager"], "signals": ["expanding"]}
BRIEF = {"product": "Scheduling software", "industry": "Animation", "location": "Bristol",
         "role": "Production Manager", "signals": "expanding", "url": DIRECTORY}


class ResearchAgentTest(unittest.TestCase):
    @patch("research_agent.generate_terms", return_value=PLAN)
    def test_ranking_uses_observed_signals_roles_and_provenance(self, planner):
        company = {"name": "Casey Example", "role": "Production Manager",
                   "role_source_url": STUDIO + "team", "contacts": [{"type": "Named work email",
                   "value": "casey@example-studio.example", "status": "Published candidate", "url": STUDIO + "team"}],
                   "role_claims": [{"role": "Production Manager", "url": STUDIO + "team", "date": "2026-12-02"}]}
        unrelated = {"name": "Jordan Example", "role": "Receptionist", "role_claims": [], "contacts": []}
        scan = Mock(return_value={"company": "Example Studio", "company_contacts": [], "people": [company, unrelated],
            "observations": [{"text": "Our studio is expanding its production capacity.", "url": STUDIO + "about"}]})
        discover = Mock(return_value={"items": [ITEM, ITEM]})
        guide = Mock(return_value={"items": [dict(ITEM, website=OTHER)]})
        result = research(BRIEF, lambda page: None, discover, guide, scan, True)
        self.assertEqual(result["project_title"], "Bristol Animation")
        rows = result["items"]
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(scan.call_args.args[0]["reader"], "firecrawl")
        self.assertNotIn("product", scan.call_args.args[0])
        self.assertNotIn("product", discover.call_args.args[0])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["name"], "Casey Example")
        fit = rows[1]["research_fit"]
        self.assertEqual(fit["score"], fit["possible"])
        self.assertEqual({m["url"] for m in fit["matches"]}, {DIRECTORY, STUDIO + "team", STUDIO + "about"})
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "workspace.sqlite3"
            store = Workspace(database)
            staged = store.call("stage", {"rows": rows})
            lead = store.call("review", {"id": staged["ids"][1], "decision": "accept"})["lead_id"]
            reopened = Workspace(database)
            saved = reopened.call("state")["leads"][0]
            self.assertEqual(saved["record_sources"][0]["research_fit"], fit)
            self.assertIn(STUDIO + "about", reopened.call("export", {"ids": [lead]})["csv"])

    @patch("research_agent.generate_terms", return_value={
        "industries": ["software"], "roles": ["decision maker"], "workflows": ["automation"], "signals": ["growth"],
    })
    def test_marketing_product_infers_a_buyer_and_holds_out_video_studios(self, _):
        buyer = dict(ITEM, company="Example Digital", sector="Digital marketing agency", website="https://example.net/")
        adjacent = dict(ITEM, company="Example Video", sector="Video production · Advertising", website="https://example.org/")
        brief = {"product":"Marketing platform for CRM, newsletters and sales funnels",
                 "location":"United Kingdom","role":"anyone who is a decision maker","signals":"anything"}
        def scan(request, **kwargs):
            text = ("We run email marketing and implement CRM automation for clients." if request["company"] == buyer["company"]
                    else "A testimonial from the client's marketing director.")
            return {"company":request["company"], "company_contacts":[], "people":[],
                    "observations":[{"url":request["site"], "text":text}]}
        events = []
        result = research(brief, events.append, lambda _: {"items":[]}, lambda _:{"items":[buyer, adjacent]}, scan, False)
        self.assertEqual(result["project_title"], "UK Marketing Agencies · CRM & Funnels")
        self.assertEqual([r["company"] for r in result["items"]], [buyer["company"]])
        self.assertIn("founder", events[0]["plan"]["role"])
        self.assertIn("crm automation", events[0]["plan"]["workflow"])
        self.assertEqual(events[0]["plan"]["signal"], [])
        self.assertIn("Buyer workflow", {m["criterion"] for m in result["items"][0]["research_fit"]["matches"]})
        self.assertNotIn("software", events[0]["plan"]["industry"])

    @patch("research_agent.generate_terms", return_value={})
    def test_manual_fallback_does_not_score_a_negated_signal(self, _):
        scan = Mock(return_value={"company": "Example Studio", "company_contacts": [], "people": [],
            "observations": [{"text": "We are not expanding our facilities.", "url": STUDIO + "about"}]})
        entries = research(BRIEF, lambda page: None, lambda _: {"items": [ITEM]}, lambda _: {"items": []}, scan, False)
        fit = entries["items"][0]["research_fit"]
        self.assertEqual(fit["mode"], "Manual criteria")
        self.assertNotIn("Buying signal", {m["criterion"] for m in fit["matches"]})
        self.assertEqual(scan.call_args.args[0]["reader"], "builtin")

    @patch("research_agent.generate_terms", return_value={})
    @patch("research_agent.subprocess.run")
    @patch("research_agent.codex_executable", return_value=Path("/test/codex"))
    def test_codex_plans_using_brief_only_and_falls_back(self, binary, run, local):
        def response(args, **kwargs):
            brief=json.loads(kwargs["input"].split("\n")[-1])
            self.assertEqual(set(brief),{"product","industry","location","role","signals"})
            self.assertEqual(args[-1],"-")
            self.assertIn("--ephemeral",args)
            self.assertIn("shell_tool",args)
            self.assertIn('web_search="disabled"',args)
            self.assertNotIn("OPENAI_API_KEY",kwargs["env"])
            output=Path(args[args.index("--output-last-message")+1])
            self.assertEqual(output.parent,Path(kwargs["cwd"]))
            output.write_text(json.dumps({"industries":["media buying agencies"],"workflows":["campaign attribution"],
                                          "roles":["head of performance"],"signals":[]}),encoding="utf-8")
        run.side_effect=response
        brief=dict(product="GoHighLevel alternative for CRM and sales funnels", planner="codex", location="UK",
                   title="Keep this local",url=DIRECTORY)
        with patch.dict(os.environ, {"PATH":"/usr/bin:/bin:/usr/sbin:/sbin"}):
            plan=plan_for(brief)
        paths=run.call_args.kwargs["env"]["PATH"].split(os.pathsep)
        self.assertEqual(paths[:4],["/usr/bin","/bin","/usr/sbin","/sbin"])
        self.assertTrue({"/test","/opt/homebrew/bin","/usr/local/bin"}.issubset(paths))
        self.assertEqual(plan["mode"],"Codex CLI")
        self.assertIn("head of performance",plan["role"])
        self.assertIn("media buying agencies campaign attribution UK",discovery_queries(plan))
        local.assert_not_called()
        run.side_effect=OSError
        fallback=plan_for(brief)
        self.assertNotEqual(fallback["mode"],"Codex CLI")
        self.assertIn("uses the local planner",fallback["planner_notice"])

    @patch("research_agent.generate_terms", return_value={})
    def test_tutorial_and_customer_industry_do_not_establish_fit(self, _):
        item=dict(ITEM,source="Firecrawl web search",website=OTHER,source_url=OTHER+"start-a-sales-funnel-agency/",
                  sector="",location="")
        plan=plan_for({"product":"GoHighLevel alternative with sales funnels"})
        result={"company":item["company"],"company_contacts":[],"people":[],"observations":[
            {"url":item["source_url"],"text":"We run sales funnels as a marketing agency."},
            {"url":OTHER,"text":"We help digital marketing agencies set up CRM automation."},
        ]}
        self.assertEqual(qualify_company(item,result,plan,{"site":OTHER}),[])
        evidence=OTHER+"services/"
        result["observations"].append({"url":evidence,"text":"We are a digital marketing agency and run CRM automation."})
        answer=qualify_company(item,result,plan,{"site":OTHER})
        self.assertEqual(answer[0]["source_url"],evidence)

    @patch("research_agent.generate_terms", return_value={})
    def test_marketing_agency_fits_crm_brief_without_selling_crm(self, _):
        plan=plan_for({"product":"We set up CRM, sales funnels and email marketing automation for marketing agencies",
                       "location":"Manchester"})
        queries=discovery_queries(plan)
        self.assertEqual(queries[:2],["marketing agency manchester","digital marketing agency manchester"])
        self.assertFalse(any("crm" in query.casefold() for query in queries), "CRM searches find competitors")
        item=dict(ITEM,source="Firecrawl web search",website=OTHER,source_url=OTHER,sector="",location="")
        result={"company":item["company"],"company_contacts":[],"people":[],"observations":[
            {"url":OTHER,"text":"We are a digital marketing agency creating social campaigns for retail brands."},
            {"url":OTHER+"contact/","text":"4 Jordan Street, Manchester M1 5AB","address":True}]}
        row=qualify_company(item,result,plan,{"site":OTHER})[0]
        self.assertEqual({m["criterion"] for m in row["research_fit"]["matches"]},{"Industry","Location"})

    @patch("research_agent.generate_terms", return_value={})
    def test_location_needs_company_evidence_and_explicit_industry_guides_search(self, _):
        item=dict(ITEM,source="Firecrawl web search",website=OTHER,source_url=OTHER,sector="",location="")
        plan=plan_for({"product":"GoHighLevel alternative with sales funnels", "location":"UK",
                       "industry":"Estate agents"})
        self.assertTrue(all("estate agents" in q and q.endswith("UK") for q in discovery_queries(plan)))
        result={"company":item["company"],"company_contacts":[],"people":[],"observations":[
            {"url":OTHER,"text":"We are estate agents and run CRM automation for leads."},
            {"url":OTHER,"text":"Some of our clients live in London."},
        ]}
        self.assertEqual(qualify_company(item,result,plan,{"site":OTHER}),[])
        result["observations"].append({"url":OTHER+"contact/", "text":"12 End Street, EC1A 1BB", "address":True})
        row=qualify_company(item,result,plan,{"site":OTHER})[0]
        self.assertEqual(row["location"],"United Kingdom")
        location=next(m for m in row["research_fit"]["matches"] if m["criterion"]=="Location")
        self.assertEqual(location["url"],OTHER+"contact/")

    @patch("research_agent.generate_terms", return_value={})
    @patch("research_agent.search_companies")
    def test_broad_search_keeps_expanding_and_checks_each_site_once(self, search, _):
        calls=[]
        def discover_web(query, limit):
            start=len(calls)*9
            calls.append(query)
            self.assertEqual(limit,50)
            return [dict(ITEM,website=f"https://studio-{i}.example/",company=f"Studio {i}",
                         sector="",location="",source="Firecrawl web search",source_url=f"https://studio-{i}.example/")
                    for i in range(max(0,start-1),start+9)]
        search.side_effect=discover_web

        def scan(payload, **kwargs):
            url=payload["site"]
            return {"company":payload["company"],"people":[],
                    "company_contacts":[{"type":"Company inbox","value":"hello@"+url.split("/")[2],
                                         "url":url+"contact","status":"Published candidate"}],
                    "observations":[{"url":url,"text":"We are a digital content production studio."},
                                    {"url":url+"contact","text":"Test Building, Bristol BS1 1AA","address":True}]}

        checked=Mock(side_effect=scan)
        events=[]
        result=research({"product":"Editing tools","industry":"digital media creation","location":"UK",
                         "discovery":"web","max_sites":300},events.append,Mock(),lambda _:{"items":[]},checked,False)
        self.assertGreater(len(calls),3)
        self.assertTrue(any("manchester" in q for q in calls))
        self.assertEqual(checked.call_count,300)
        self.assertEqual(len({c.args[0]["site"] for c in checked.call_args_list}),300)
        self.assertEqual(result["stats"]["outreach"],300)
        self.assertIn("Website limit reached.",result["summary"])
        checkpoints=[event["checkpoint"] for event in events if "checkpoint" in event]
        self.assertGreater(len(checkpoints),1)
        self.assertEqual(sum(map(len,checkpoints)),300)

    @patch("research_agent.generate_terms", return_value={})
    @patch("research_agent.search_companies")
    def test_available_candidates_are_checked_when_search_stops_early(self, search, _):
        search.side_effect=[[ITEM],DiscoveryError("Web search rate limited.")]
        scan=Mock(return_value={"company":ITEM["company"],"people":[],"company_contacts":[],
                                "observations":[],"pages":[{"status":"Read"}]})
        result=research(dict(BRIEF,discovery="web",url="",max_sites=200),lambda _:None,Mock(),
                        lambda _:{"items":[]},scan,False)
        self.assertEqual(result["stats"]["checked"],1)
        self.assertEqual(result["stats"]["queries"],1)
        self.assertIn("Web search rate limited",result["summary"])
        self.assertEqual(result["search_warning"],"Web search rate limited.")

    @patch("research_agent.generate_terms", return_value={})
    @patch("research_agent.search_companies", side_effect=DiscoveryError("Firecrawl keyless search reached its limit."))
    def test_no_web_results_identifies_guide_and_keeps_partial_findings(self, search, _):
        scan = Mock(return_value={"company":ITEM["company"],"people":[],"company_contacts":[],
                                  "observations":[],"pages":[{"status":"Read"}]})
        result = research(dict(BRIEF,discovery="web",url=""),lambda _:None,Mock(),
                          lambda _:{"items":[ITEM]},scan,False)
        self.assertEqual(result["stats"]["queries"],0)
        self.assertEqual(len(result["items"]),1)
        self.assertIn("UK guide only · Firecrawl web search completed 0 queries",result["summary"])
        self.assertEqual(result["search_warning"],"Firecrawl keyless search reached its limit.")

    @patch("research_agent.subprocess.run")
    @patch("research_agent.codex_executable", return_value=Path("/test/codex"))
    def test_codex_web_search_only_uses_web_grounded_company_candidates(self, binary, run):
        def response(args, **kwargs):
            self.assertIn('web_search="live"',args)
            self.assertIn("--ephemeral",args)
            self.assertIn("shell_tool",args)
            self.assertNotIn("OPENAI_API_KEY",kwargs["env"])
            request=json.loads(kwargs["input"].splitlines()[-1])
            self.assertEqual(set(request),{"queries","seen_hosts"})
            hit=lambda url,title:{"type":"text_result","url":url,"title":title}
            event = {"type":"item.completed","item":{"type":"web_search",
                "action":{"type":"search","queries":["studio Bristol","studio UK"]},
                "results":[hit(STUDIO+"services/","Example Studio"),
                           hit("https://clutch.co/agencies","Top studios"),
                           hit(OTHER,"Example Org")]}}
            kwargs["stdout"].write(json.dumps(event)+"\n")
            output=Path(args[args.index("--output-last-message")+1])
            output.write_text(json.dumps({"urls":[STUDIO,STUDIO+"services/",OTHER,
                                  "https://clutch.co/agencies","https://invented.example/"]}),encoding="utf-8")
        run.side_effect=response
        items, count=codex_search_companies(["studio Bristol","studio UK"],20,{"example.org"})
        self.assertEqual(count,2)
        self.assertEqual([item["website"] for item in items],[STUDIO])
        self.assertEqual(items[0]["source_url"],STUDIO+"services/")
        self.assertEqual(items[0]["source"],"Codex web search")
        self.assertFalse(items[0]["sector"] or items[0]["location"])

    @patch("research_agent.generate_terms", return_value={})
    @patch("research_agent.search_companies")
    @patch("research_agent.codex_search_companies")
    def test_codex_discovery_requests_only_the_remaining_site_budget(self, codex, firecrawl, _):
        def candidates(start,end):
            return [dict(ITEM,website=f"https://studio-{i}.example/",source="Codex web search") for i in range(start,end)]
        codex.side_effect=[(candidates(0,8),3),(candidates(8,20),4)]
        scan=Mock(return_value={"company":ITEM["company"],"people":[],"company_contacts":[],
                                "observations":[],"pages":[{"status":"Read"}]})
        result=research(dict(BRIEF,discovery="codex",url="",max_sites=20),lambda _:None,Mock(),
                        lambda _:{"items":[]},scan,False)
        firecrawl.assert_not_called()
        self.assertEqual([call.args[1] for call in codex.call_args_list],[20,12])
        self.assertEqual(result["stats"]["checked"],20)
        self.assertEqual(result["stats"]["queries"],7)

    @patch("research_agent.codex_terms", return_value={"industries":["UK plumbing and heating services",
        "electrical contractors in the United Kingdom"],"workflows":["scheduling site visits"]})
    def test_inferred_industry_and_geography_use_separate_source_evidence(self, planner):
        plan=plan_for({"product":"A missed-call text-back service","location":"United Kingdom","planner":"codex"})
        self.assertEqual(plan["industry"],["plumbing and heating services","electrical contractors"])
        self.assertFalse(any("UK UK" in query or query.lower().startswith("uk ") for query in discovery_queries(plan)))
        candidate=dict(ITEM, sector="", location="", source="Codex web search", source_url=STUDIO)
        result={"company":"Example Plumbing","people":[],"company_contacts":[],"observations":[
            {"url":STUDIO,"text":"We provide plumbing and heating services."}]}
        self.assertEqual(qualify_company(candidate,result,plan,{"site":STUDIO}),[])
        result["observations"].append({"url":STUDIO+"contact","text":"1 Test Street, BS1 1AA","address":True})
        row=qualify_company(candidate,result,plan,{"site":STUDIO})[0]
        sources={m["criterion"]:m["url"] for m in row["research_fit"]["matches"]}
        self.assertEqual(sources,{"Industry":STUDIO,"Location":STUDIO+"contact"})


if __name__ == "__main__":
    unittest.main()
