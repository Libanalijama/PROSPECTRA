import io
import json
import os
import unittest
from unittest.mock import patch

import app
from fetch_public_pages import BusinessPage

def page(text,url="https://example-studios.example/contact/"):
    result=BusinessPage()
    result.feed(text)
    lines,_=result.result()
    return {"company_id":"scan","url":url,"title":"Contact and team","text":"\n".join(f"L{i}: {z}" for i,z in enumerate(lines)),
            "status":"Read","retrieved_lines":len(lines),"source_ref":"","contact_context":result.contact_context}

def invoke(path,payload):
    status,content,body=app.dispatch("POST",path,json.dumps(payload).encode())
    assert content.startswith("application/json")
    return status,json.loads(body)

class ProspectraTests(unittest.TestCase):
    def test_full_company_scan(self):
        published=page("""
        <h1>London contact</h1><p>For enquiries email <a href="mailto:info@example-studios.example">our office</a>.</p>
        <p>London office +44 (0)20 7031 2700</p>
        <h2>Alex Mercer</h2><p>Producer</p><p><a href="mailto:alex.mercer@example-studios.example">Email</a></p>
        <p>Alex Mercer direct line: +44 20 7031 2705</p>
        <p>Team: hello@gmail.com</p>
        <form><input type="email" placeholder="daisy@placeholder.example"><button type="submit">Send</button></form>
        """)
        with patch.object(app,"fetch",return_value=[published]) as fetch:
            code,data=invoke("/api/scan",{"site":"example-studios.example","company":"Example Studios"})
        self.assertEqual(code,200)
        self.assertTrue(fetch.called)
        self.assertTrue(all("company_id" in x and "name" not in x for x in fetch.call_args.args[0]))
        self.assertEqual({x["type"] for x in data["company_contacts"]},{"Company inbox","Company phone"})
        self.assertEqual(len(data["people"]),1)
        self.assertEqual(data["people"][0]["name"],"Alex Mercer")
        self.assertEqual({x["type"] for x in data["people"][0]["contacts"]},{"Direct business phone","Named work email"})
        self.assertTrue(all(x["url"]==published["url"] for x in data["people"][0]["contacts"]))

    def test_company_scope_and_empty_outcome(self):
        with patch.object(app,"fetch",return_value=[{"url":"https://example-studios.example/","status":"Access unavailable","retrieved_lines":0}]):
            code,data=invoke("/api/scan",{"site":"example-studios.example","name":"Existing Person"})
        self.assertEqual((code,data["people"],data["company_contacts"]),(200,[],[]))
        for url in ("127.0.0.1","file:///etc/passwd","https://user:password@example.org","https://example.org:8080"):
            self.assertEqual(invoke("/api/scan",{"site":url})[0],400)

    def test_unrelated_phones_and_contact_form(self):
        published=page("""
        <h1>Contact our production team</h1><p>London office +44 20 7031 2701</p>
        <p>Invoicing queries: privacy@example-studios.example.</p>
        <p>Call the sales team mobile +44 7712 345678</p>
        <h2>Business contact form</h2><form><button type="submit">Submit</button></form>
        """)
        with patch.object(app,"fetch",return_value=[published]):
            code,data=invoke("/api/scan",{"site":"example-studios.example","company":"Example Studios"})
        self.assertEqual(code,200)
        self.assertFalse(data["people"])
        self.assertEqual({x["type"] for x in data["company_contacts"]},{"Company phone","Business form"})

    def test_north_american_company_phone_keeps_page_provenance(self):
        published=page("""
        <h1>Contact our office</h1><p>Boston, MA 02115</p>
        <p>Speak with a growth expert <a href="tel:12125550201">(212) 555-0201</a></p>
        <p>Fax (212) 555-0202</p><p>Example (212) 555-0100</p>
        """)
        with patch.object(app,"fetch",return_value=[published]):
            _,data=invoke("/api/scan",{"site":"example-studios.example"})
        self.assertEqual([(c["type"],c["value"],c["url"]) for c in data["company_contacts"]],
                         [("Company phone","+12125550201",published["url"])])

    def test_company_office_phone_labels_require_each_numbers_own_evidence(self):
        published=page("""
        <p>Call us +44 1632 960041</p>
        <h2><span>Nottingham</span></h2><address>Test Building, Nottingham NG1 1AA</address>
        <p><a href="https://example-studios.example/map">View on map</a></p><p>+44 1632 960041</p>
        <h2>Manchester</h2><p>+44 1632 960042</p>
        <h2>London</h2><address>Test Building, London E1 1AA</address><p>+44 1632 960043</p>
        <p>Edinburgh branch: +44 1632 960044</p>
        <h2>Newcastle</h2><address>Outdated footer address in Bristol</address><p>+44 1632 960045</p>
        """)
        with patch.object(app,"fetch",return_value=[published]):
            _,data=invoke("/api/scan",{"site":"example-studios.example"})
        phones={c["value"]:c for c in data["company_contacts"]}
        self.assertEqual({value:c.get("office") for value,c in phones.items()},
                         {"+441632960041":"Nottingham","+441632960042":None,
                          "+441632960043":"London","+441632960044":"Edinburgh","+441632960045":None})
        self.assertIn("Nottingham NG1 1AA",phones["+441632960041"]["excerpt"])
        self.assertEqual(phones["+441632960041"]["url"],published["url"])

    def test_testimonials_do_not_create_staff_even_on_a_page_with_a_team(self):
        published=page("""
        <h2>Meet Our Leadership Team</h2><p>Jamie Example, Founder</p>
        <h2>What are our clients saying?</h2><p>Our experience was excellent.</p>
        <h3>Alex Mercer</h3><p>CEO at Different Company</p>
        <a href="mailto:alex.mercer@example-studios.example">Email</a>
        <p>Jordan Arden, Producer</p>
        <a href="mailto:jordan.arden@example-studios.example">Email</a>
        <h2>Contact us</h2><p>For enquiries: hello@example-studios.example</p>
        ""","https://example-studios.example/")
        with patch.object(app,"fetch",return_value=[published]):
            _, data=invoke("/api/scan", {"site":"example-studios.example","company":"Example Studios"})
        self.assertEqual([(p["name"],p["role"]) for p in data["people"]],[("Jamie Example","Founder")])
        self.assertFalse(data["people"][0]["contacts"])
        self.assertEqual([c["type"] for c in data["company_contacts"]],["Company inbox"])

    def test_registry_uses_key_and_preserves_company_number(self):
        response=io.BytesIO(json.dumps({"items":[{"company_number":"01234567","company_name":"Example Pictures Ltd",
            "registered_office_address":{"locality":"London"}}]}).encode())
        with patch.object(app,"urlopen",return_value=response) as call:
            status,out=invoke("/api/registry",{"key":"fake-test-key","sector":"Film & TV","location":"London"})
        self.assertEqual(status,200)
        self.assertEqual(out["items"][0]["registry_number"],"01234567")
        self.assertFalse(out["items"][0]["website"])
        self.assertIn("location=London",call.call_args.args[0].full_url)
        self.assertNotIn("fake-test-key",call.call_args.args[0].full_url)
        self.assertIn("Basic ",call.call_args.args[0].get_header("Authorization"))

    def test_directory_filters_non_company_links(self):
        html=app.Directory()
        html.feed("""
          <a href="https://new-company.example.org/about">A Studios Ltd</a>
          <a href="https://new-company.example.org/contact">A Studios contact</a>
          <a href="https://linkedin.com/company/a">A Studios profile</a>
          <a href="/internal">Trade directory</a>
          <a href="https://b-studios.example.net/">Visit website</a>
          <a href="https://c-studios.example.com/">C Studios</a>""")
        rows=app.directory_links(html,"https://catalogue.example.edu/companies")
        self.assertEqual([x["company"] for x in rows],["A Studios Ltd","C Studios"])

    def test_static_and_unknown_routes(self):
        self.assertEqual(app.dispatch("GET","/")[0],200)
        self.assertEqual(app.dispatch("GET","/style.css")[0],200)
        self.assertEqual(app.dispatch("GET","/api/status")[0],200)
        self.assertEqual(app.dispatch("GET","/../README.md")[0],404)
        self.assertEqual(app.dispatch("POST","/api/scan",b"[]")[0],400)

if __name__=="__main__":
    unittest.main(verbosity=2)
