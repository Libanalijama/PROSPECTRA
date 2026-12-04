import csv
import io
import json
import unittest
from unittest.mock import Mock, patch

import people_finder as pf
from contact_data import export_project_csv, normalize, outreach_contacts

SITE = "https://acme-studio.co.uk/"
OFFICERS = pf.CH_SITE + "/company/08284662/officers"

SEARCH_PAGE = """
<ul id='results'>
<li class="type-company"><h3><a class="govuk-link" href="/company/08284662"
 onclick="javascript:_paq.push(['trackEvent', 'SearchSuggestions', 'SearchResult-1' ]);"title="View company">
 ACME STUDIO LIMITED</a></h3><p class="meta crumbtrail"> 08284662 - Incorporated on 7 November 2012 </p></li>
<li class="type-company"><h3><a class="govuk-link" href="/company/01234567" title="View company">ACME STUDIO GROUP LTD</a></h3>
<p class="meta crumbtrail"> 01234567 - Incorporated on 1 May 2001 </p></li>
<li class="type-company"><h3><a class="govuk-link" href="/company/07654321" title="View company">ACME STUDIO LTD</a></h3>
<p class="meta crumbtrail"> 07654321 - Dissolved on 2 June 2019 </p></li>
</ul>"""

OFFICER_PAGE = """
<div class="appointment-1"><h2><span id="officer-name-1"><a class="govuk-link" href="/officers/x/appointments">HARTLEY, Thomas James</a></span></h2>
<dt>Role <span id="officer-status-tag-1" class="status-tag font-xsmall">Active</span></dt>
<dd id="officer-role-1" class="data"> Director </dd>
<dd id="officer-date-of-birth-1" class="data"> April 1986 </dd></div>
<div class="appointment-2"><span id="officer-name-2"><a href="/officers/y/appointments">O&#39;BRIEN, Mary, Dr</a></span>
<span id="officer-status-tag-2" class="status-tag">Active</span><dd id="officer-role-2" class="data">Director</dd></div>
<div class="appointment-3"><span id="officer-name-3"><a href="/officers/z/appointments">SMITH, Former</a></span>
<span id="officer-status-tag-3" class="status-tag">Resigned</span><dd id="officer-role-3" class="data">Director</dd></div>
<div class="appointment-4"><span id="officer-name-4"><a href="/officers/w/appointments">JONES, Anna</a></span>
<span id="officer-status-tag-4" class="status-tag">Active</span><dd id="officer-role-4" class="data">Secretary</dd></div>
<div class="appointment-5"><span id="officer-name-5"><a href="/officers/v/appointments">ACME HOLDINGS LIMITED</a></span>
<span id="officer-status-tag-5" class="status-tag">Active</span><dd id="officer-role-5" class="data">Director</dd></div>
"""


class FakeSMTP:
    """Answers RCPT TO from a fixed table, like a company mail server."""
    replies = {}
    default = (550, b"5.1.1 The email account that you tried to reach does not exist")
    connections = 0

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def connect(self, host, port):
        FakeSMTP.connections += 1
        return 220, b"ready"

    def ehlo_or_helo_if_needed(self):
        pass

    def mail(self, sender):
        return 250, b"ok"

    def rcpt(self, address):
        return self.replies.get(address, self.replies.get("*", self.default))


def mail_server(replies):
    FakeSMTP.replies = replies
    FakeSMTP.connections = 0
    return patch.multiple(pf, mail_exchangers=Mock(return_value=["mx.acme-studio.co.uk"]),
                          public_address=Mock(return_value="203.0.113.10")), patch.object(pf.smtplib, "SMTP", FakeSMTP)


class CompaniesHouseTest(unittest.TestCase):
    def test_reads_registered_numbers_but_not_vat_or_charity_numbers(self):
        lines = ["© Acme Studio Ltd. Registered in England and Wales No. 8284662",
                 "Company number: SC123456 · VAT No. 123456789",
                 "VAT registration no 12345678", "Registered charity no. 1234567", "Reg. No: 08284662"]
        self.assertEqual(pf.company_numbers(lines), ["08284662", "SC123456"])

    def test_converts_register_names_and_keeps_active_people_only(self):
        self.assertEqual(pf.officer_name("HARTLEY, Thomas James"), "Thomas Hartley")
        self.assertEqual(pf.officer_name("MCDONALD-SMITH, Jo"), "Jo McDonald-Smith")
        self.assertEqual(pf.officer_name("ACME HOLDINGS LIMITED"), "")
        self.assertEqual(pf.parse_officers(OFFICER_PAGE),
                         [{"name": "Thomas Hartley", "role": "Director"}, {"name": "Mary O'Brien", "role": "Director"}])

    def test_matches_a_company_only_on_an_exact_unique_active_name(self):
        registry = pf.CompaniesHouse()
        registry._page = Mock(return_value=SEARCH_PAGE)
        self.assertEqual(registry.registered_company("Acme Studio", SITE), "08284662")
        self.assertEqual(registry.registered_company("Acme Studio", SITE, ["SC123456"]), "SC123456")
        self.assertEqual(registry.registered_company("Acme", "https://acme.co.uk/"), "")
        registry._page = Mock(return_value=SEARCH_PAGE)
        self.assertEqual(registry.registered_company("Acme Studio", "https://acmefilms.co.uk/"), "",
                         "A trading-name match on another web address is not the same company")
        registry._page = Mock(return_value=SEARCH_PAGE.replace("ACME STUDIO GROUP LTD", "ACME STUDIO LTD"))
        self.assertEqual(registry.registered_company("Acme Studio", SITE), "", "Two active matches are ambiguous")

    def test_searches_the_words_inside_the_web_address(self):
        self.assertEqual(pf.registry_queries("Brightwave", "brightwavedigital"), ["Brightwave", "Brightwave digital"])
        self.assertEqual(pf.registry_queries("acme-studio.co.uk", "acme-studio"), ["acme studio"])
        registry = pf.CompaniesHouse()
        registry._page = Mock(side_effect=["<ul></ul>", SEARCH_PAGE])
        self.assertEqual(registry.registered_company("Acme", "https://acmestudio.co.uk/"), "08284662")
        self.assertIn("q=Acme+studio", registry._page.call_args.args[0])

    def test_registry_people_carry_the_register_as_role_source(self):
        registry = pf.CompaniesHouse()
        registry._page = Mock(side_effect=[OFFICER_PAGE])
        people = pf.registry_people("Acme Studio", SITE, ["08284662"], registry)
        self.assertEqual([p["name"] for p in people], ["Thomas Hartley", "Mary O'Brien"])
        self.assertEqual(people[0]["role_source_url"], OFFICERS)
        self.assertEqual(people[0]["role_origin"], "Companies House")

    def test_registry_failure_is_reported_not_raised(self):
        registry = Mock()
        registry.directors.side_effect = OSError("timed out")
        events = []
        self.assertEqual(pf.registry_people("Acme", SITE, [], registry, events.append), [])
        self.assertIn("Companies House unavailable", events[0]["status"])


class EmailPredictionTest(unittest.TestCase):
    def setUp(self):
        pf._MAIL_CACHE.clear()

    def test_learns_the_company_pattern_and_tries_nicknames(self):
        self.assertEqual(pf.email_patterns([("Jane Smith", "jane.smith@acme-studio.co.uk")]), ["first.last"])
        self.assertEqual(pf.candidate_emails("Thomas Hartley", "acme-studio.co.uk", ["first.last"])[:2],
                         ["thomas.hartley@acme-studio.co.uk", "tom.hartley@acme-studio.co.uk"])
        self.assertEqual(pf.shape_hints(["info@acme-studio.co.uk", "sam.lee@acme-studio.co.uk"]), ["first.last"])

    def test_mail_server_confirms_a_mailbox(self):
        dns, smtp = mail_server({"tom.hartley@acme-studio.co.uk": (250, b"2.1.5 OK")})
        with dns, smtp:
            contact = pf.predicted_email("Thomas Hartley", "acme-studio.co.uk",
                                         [("Jane Smith", "jane.smith@acme-studio.co.uk")], [], OFFICERS)
        self.assertEqual(contact["value"], "tom.hartley@acme-studio.co.uk")
        self.assertEqual(contact["confidence"], "Verified")
        self.assertIn("jane.smith@", contact["excerpt"])

    def test_catch_all_domain_keeps_the_pattern_guess_unconfirmed(self):
        dns, smtp = mail_server({"*": (250, b"OK")})
        with dns, smtp:
            contact = pf.predicted_email("Thomas Hartley", "acme-studio.co.uk",
                                         [("Jane Smith", "jane.smith@acme-studio.co.uk")], [], OFFICERS)
            again = pf.predicted_email("Mary Lee", "acme-studio.co.uk", [], [], OFFICERS)
        self.assertEqual((contact["value"], contact["confidence"]), ("thomas.hartley@acme-studio.co.uk", "Company pattern"))
        self.assertIn("accepts every address", contact["deliverability"])
        self.assertEqual(again["confidence"], "Best guess")
        self.assertEqual(FakeSMTP.connections, 1, "A catch-all domain is checked once per run")

    def test_rejected_candidates_are_dropped_and_policy_blocks_are_unknown(self):
        dns, smtp = mail_server({})
        with dns, smtp:
            self.assertIsNone(pf.predicted_email("Thomas Hartley", "acme-studio.co.uk", [], [], OFFICERS))
        pf._MAIL_CACHE.clear()
        dns, smtp = mail_server({"*": (550, b"5.7.1 Client host blocked using Spamhaus")})
        with dns, smtp:
            contact = pf.predicted_email("Thomas Hartley", "acme-studio.co.uk", [], [], OFFICERS)
        self.assertEqual(contact["confidence"], "Best guess")
        self.assertEqual(contact["deliverability"], "Mail server did not confirm")

    def test_people_with_published_emails_are_left_alone(self):
        people = [{"name": "Jane Smith", "role": "Founder", "role_source_url": SITE + "team/",
                   "contacts": [{"type": "Named work email", "value": "jane.smith@acme-studio.co.uk"}]},
                  {"name": "Thomas Hartley", "role": "Director", "role_source_url": OFFICERS, "contacts": []}]
        pf.add_predicted_emails(people, SITE, [], check=False)
        self.assertEqual(len(people[0]["contacts"]), 1)
        self.assertEqual(people[1]["contacts"][0]["value"], "thomas.hartley@acme-studio.co.uk")
        self.assertEqual(people[1]["contacts"][0]["deliverability"], "Not checked")


class MergeTest(unittest.TestCase):
    def test_register_and_web_records_merge_under_the_public_name(self):
        self.assertTrue(pf.same_person("Michael Lowry", "Mikey Lowry"))
        self.assertTrue(pf.same_person("Thomas Hartley", "Tom Hartley"))
        self.assertFalse(pf.same_person("Tom Hartley", "Sam Hartley"))
        registry = [{"name": "Michael Lowry", "role": "Director", "role_source_url": OFFICERS, "role_origin": "Companies House",
                     "registered_director": True, "role_claims": [{"role": "Director (Companies House)", "url": OFFICERS,
                                                                   "date": "2026-12-04"}], "contacts": []}]
        web = [{"name": "Mikey Lowry", "role": "Chief Commercial Officer", "role_source_url": "https://news.example/a",
                "role_origin": "Web search", "role_claims": [{"role": "Chief Commercial Officer", "url": "https://news.example/a",
                                                               "date": "2026-12-04"}], "contacts": []}]
        [person] = pf.merge_people(registry, web)
        self.assertEqual((person["name"], person["registered_name"], person["role"]),
                         ("Mikey Lowry", "Michael Lowry", "Chief Commercial Officer"))
        self.assertTrue(person["registered_director"])
        self.assertEqual(len(person["role_claims"]), 2)
        self.assertIn("michael@acme.co.uk", pf.candidate_emails("Mikey Lowry", "acme.co.uk", also="Michael Lowry"))


class WebSearchGroundingTest(unittest.TestCase):
    COMPANY = {"company": "Acme Studio", "website": SITE}

    def hits(self):
        return [
            {"url": "https://acme-studio.co.uk/team/tom-hartley/", "title": "Tom Hartley | Founder | Acme Studio",
             "snippet": "Tom founded Acme Studio in 2012. Call Tom on 07700 900123 or email tom@acme-studio.co.uk"},
            {"url": "https://www.linkedin.com/in/tom-hartley-123", "title": "Tom Hartley - Founder - Acme Studio | LinkedIn",
             "snippet": "Mobile 07700 900999"},
            {"url": "https://rocketreach.co/acme-studio", "title": "Acme Studio employees",
             "snippet": "Sara Doe, Managing Director, 07700 900555"},
            {"url": "https://news.example/award", "title": "Awards", "snippet": "Acme Studio managing director Lee Park won"},
            {"url": "https://acme-studio.co.uk/about/", "title": "About | Acme Studio",
             "snippet": "Founder Tom Hartley. Reach the team at clientservices@acme-studio.co.uk or sam@acme-studio.co.uk"},
        ]

    def person(self, **fields):
        base = dict(name="Tom Hartley", title="Founder", source_url="https://acme-studio.co.uk/team/tom-hartley/", email="",
                    email_source_url="", phone="", phone_source_url="", linkedin_url="")
        return dict(base, **fields)

    def ground(self, *people):
        answer = {"companies": [{"website": SITE, "people": list(people)}]}
        return pf.grounded_people(answer, self.hits(), [self.COMPANY])[SITE]

    def test_keeps_published_name_email_and_mobile(self):
        page = "https://acme-studio.co.uk/team/tom-hartley/"
        [person] = self.ground(self.person(email="tom@acme-studio.co.uk", email_source_url=page, phone="07700 900123",
                                           phone_source_url=page, linkedin_url="https://www.linkedin.com/in/tom-hartley-123"))
        self.assertEqual(person["role_origin"], "Web search")
        kinds = {c["type"]: c["value"] for c in person["contacts"]}
        self.assertEqual(kinds, {"Named work email": "tom@acme-studio.co.uk", "Direct business phone": "07700 900123",
                                 "Professional profile": "https://www.linkedin.com/in/tom-hartley-123"})

    def test_rejects_values_the_results_do_not_show(self):
        page = "https://acme-studio.co.uk/team/tom-hartley/"
        [person] = self.ground(self.person(email="tom.hartley@acme-studio.co.uk", email_source_url=page,
                                           phone="07700 900111", phone_source_url=page))
        self.assertEqual(person["contacts"], [], "Constructed email and unseen number are dropped")
        self.assertEqual(self.ground(self.person(name="Jo Bloggs")), [], "Name absent from the cited result")
        self.assertEqual(self.ground(self.person(source_url="https://acme-studio.co.uk/invented/")), [])

    def test_never_uses_contact_vendors_or_linkedin_for_numbers(self):
        linked = "https://www.linkedin.com/in/tom-hartley-123"
        [person] = self.ground(self.person(phone="07700 900999", phone_source_url=linked))
        self.assertEqual(person["contacts"], [])
        vendor = self.person(name="Sara Doe", title="Managing Director", source_url="https://rocketreach.co/acme-studio")
        self.assertEqual(self.ground(vendor), [])

    def test_shared_or_colleague_inbox_is_not_the_persons_email(self):
        about = "https://acme-studio.co.uk/about/"
        [person] = self.ground(self.person(email="clientservices@acme-studio.co.uk", email_source_url=about))
        self.assertEqual([(c["type"], c["scope"]) for c in person["contacts"]], [("Company inbox", "Company")])
        [person] = self.ground(self.person(email="sam@acme-studio.co.uk", email_source_url=about))
        self.assertEqual(person["contacts"], [], "A colleague's address is dropped")

    def test_company_name_is_trimmed_from_search_titles(self):
        [person] = self.ground(self.person(title="Founder | Acme Studio"))
        self.assertEqual(person["role"], "Founder")

    def test_third_party_page_must_name_the_company(self):
        [person] = self.ground(self.person(name="Lee Park", title="Managing Director",
                                           source_url="https://news.example/award"))
        self.assertEqual(person["role_source_url"], "https://news.example/award")


class OutreachTest(unittest.TestCase):
    def row(self, **fields):
        base = dict(company="Acme Studio", website=SITE, name="Thomas Hartley", role="Director", role_source_url=OFFICERS,
                    role_origin="Companies House", source_url=OFFICERS,
                    contacts=[{"type": "Predicted work email", "value": "thomas.hartley@acme-studio.co.uk", "url": OFFICERS,
                               "status": "Predicted; mailbox confirmed by mail server", "confidence": "Verified",
                               "deliverability": "Mailbox exists (company mail server)"},
                              {"type": "Direct business phone", "value": "+44 7700 900123", "url": "https://news.example/a",
                               "status": "Published; found by web search", "source_type": "Web search result",
                               "ownership": "Published association; web search result"}])
        return normalize(dict(base, **fields), set())

    def test_register_directors_with_predicted_emails_are_outreach_leads(self):
        row = self.row()
        self.assertEqual([c["type"] for c in outreach_contacts(row)], ["Predicted work email", "Direct business phone"])
        self.assertEqual(row["contacts"][0]["confidence"], "Verified")
        self.assertEqual(row["contacts"][1]["line"], "Mobile")

    def test_unknown_role_origin_still_needs_the_company_site(self):
        self.assertEqual(outreach_contacts(self.row(role_origin="Invented")), [])
        self.assertEqual(outreach_contacts(self.row(role_source_url="https://elsewhere.example/")), [])

    def test_predicted_email_must_use_the_company_domain(self):
        row = self.row()
        row["contacts"][0]["value"] = "thomas@other.example"
        self.assertEqual([c["type"] for c in outreach_contacts(row)], ["Direct business phone"])

    def test_project_csv_puts_people_columns_first(self):
        row = dict(self.row(), decision="pending")
        exported = list(csv.DictReader(io.StringIO(export_project_csv([row]).lstrip("﻿"))))[0]
        self.assertEqual(exported["predicted_work_email"], "thomas.hartley@acme-studio.co.uk")
        self.assertEqual(exported["email_confidence"], "Verified")
        self.assertEqual(exported["mobile_phone"], "'+44 7700 900123", "Formula-safe cell")
        self.assertEqual(exported["tps_status"], "Not checked")
        self.assertEqual(exported["contact_scope"], "Named person")


class ResearchPipelineTest(unittest.TestCase):
    def test_lead_research_adds_directors_and_predicted_emails(self):
        from research_agent import research
        item = {"company": "Acme Studio", "website": SITE, "location": "Bristol", "sector": "Video production company",
                "registry_number": "", "source": "Codex web search", "source_url": SITE + "services/", "search_hint": ""}
        scan = Mock(return_value={"company": "Acme Studio", "company_contacts": [], "people": [], "registry_numbers": ["08284662"],
                                  "pages": [{"url": SITE, "status": "Read"}],
                                  "observations": [{"url": SITE + "services/", "text": "We are a video production company based in Bristol", "address": False}]})
        registry = Mock()
        registry.directors.return_value = (OFFICERS, [{"name": "Thomas Hartley", "role": "Director"}])
        brief = {"product": "Scheduling software for video teams", "industry": "video production", "location": "Bristol",
                 "role": "founder", "people_search": "registry", "check_email": "on", "discovery": "local", "max_sites": "10"}
        dns, smtp = mail_server({"thomas@acme-studio.co.uk": (250, b"OK")})
        pf._MAIL_CACHE.clear()
        with patch.object(pf, "CompaniesHouse", return_value=registry), dns, smtp:
            result = research(brief, lambda _: None, lambda _: {"items": []}, lambda _: {"items": [item]}, scan, False)
        registry.directors.assert_called_once_with("Acme Studio", SITE, ["08284662"])
        person = next(row for row in result["items"] if row.get("name"))
        self.assertEqual((person["name"], person["role_origin"]), ("Thomas Hartley", "Companies House"))
        self.assertEqual(person["contacts"][0]["value"], "thomas@acme-studio.co.uk")
        self.assertEqual(person["contacts"][0]["confidence"], "Verified")
        self.assertTrue(any(m["term"] == "company director" for m in person["research_fit"]["matches"]))
        self.assertEqual(result["stats"]["people"], 1)
        self.assertIn("1 person with an email or phone", result["summary"])

    def test_people_search_is_off_unless_requested(self):
        from research_agent import research
        item = {"company": "Acme Studio", "website": SITE, "location": "Bristol", "sector": "Video production company",
                "registry_number": "", "source": "UK guide", "source_url": SITE, "search_hint": ""}
        scan = Mock(return_value={"company": "Acme Studio", "company_contacts": [], "people": [], "pages": None,
                                  "observations": []})
        with patch.object(pf, "CompaniesHouse") as registry:
            research({"product": "Editing tools", "industry": "video production", "location": "Bristol", "max_sites": "10"},
                     lambda _: None, lambda _: {"items": []}, lambda _: {"items": [item]}, scan, False)
        registry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
