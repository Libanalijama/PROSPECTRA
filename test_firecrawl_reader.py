"""Exercise the local executable contract and policy shared by both readers."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app import scan_site
from firecrawl_reader import FirecrawlReader, ReaderError
from fetch_public_pages import Collector

URL = "https://sample-studio.example/contact"
BINARY = Path("/test/firecrawl-local")
BUILTIN = '<p>General enquiries: hello@sample-studio.example</p>'
RENDERED = '<h2>Casey Example</h2><p>Executive Producer</p><p>Casey Example casey.example@sample-studio.example</p>'


class FirecrawlTests(unittest.TestCase):
    def test_exec_disables_cloud_and_passes_only_the_source(self):
        data = {"metadata": {"url": URL, "statusCode": 200}, "rawHtml": BUILTIN}

        def process(command, **options):
            self.assertIn("--public-only", command)
            self.assertEqual(command[-2:], ["--", URL])
            self.assertEqual(options["env"]["FIRECRAWL_CLOUD"], "off")
            self.assertNotIn("FIRECRAWL_API_KEY", options["env"])
            options["stdout"].write(json.dumps({"success": True, "data": data}).encode())
            return SimpleNamespace(returncode=0)

        with patch.dict(os.environ, {"FIRECRAWL_API_KEY": "never-forward"}), patch("firecrawl_reader.subprocess.run", side_effect=process):
            self.assertEqual(FirecrawlReader(BINARY).read(URL, "PROSPECTRA/1.0"), BUILTIN)
            data["metadata"]["url"] = "https://other-studio.example/contact"
            with self.assertRaisesRegex(ReaderError, "redirected"):
                FirecrawlReader(BINARY).read(URL, "PROSPECTRA/1.0")
            data["metadata"]["url"] = URL
            data["source"] = "firecrawl-cloud"
            with self.assertRaisesRegex(ReaderError, "unavailable locally"):
                FirecrawlReader(BINARY).read(URL, "PROSPECTRA/1.0")

    @patch("fetch_public_pages.throttle")
    @patch.object(Collector, "permission", return_value=1)
    @patch.object(Collector, "document")
    @patch("app.FirecrawlReader")
    @patch("app.executable", return_value=BINARY)
    def test_combined_scan_keeps_company_scope_and_tags_rendered_evidence(self, config, factory, doc, permission, throttle):
        doc.side_effect = [(URL, BUILTIN), (URL.rsplit("/", 1)[0]+"/", "<p>Studio homepage</p>")]
        factory.return_value.read.return_value = RENDERED
        result = scan_site({"site": URL, "reader": "firecrawl"})
        self.assertEqual(result["company_contacts"][0]["type"], "Company inbox")
        self.assertEqual(result["people"][0]["name"], "Casey Example")
        named = result["people"][0]["contacts"][0]
        self.assertEqual(named["type"], "Named work email")
        self.assertEqual(named["url"], URL)
        self.assertIn("Firecrawl Local", named["source_type"])
        self.assertTrue(permission.called)

    @patch.object(Collector, "document", side_effect=ValueError("Blocked by robots.txt"))
    @patch("app.FirecrawlReader")
    @patch("app.executable", return_value=BINARY)
    def test_blocked_site_never_reaches_supplemental_reader(self, config, factory, document):
        result = scan_site({"site": URL, "reader": "firecrawl"})
        self.assertFalse(result["company_contacts"])
        self.assertEqual({p["status"] for p in result["pages"]}, {"Blocked by robots.txt"})
        factory.return_value.read.assert_not_called()

    @patch("fetch_public_pages.throttle")
    @patch.object(Collector, "permission", return_value=1)
    @patch.object(Collector, "document", return_value=(URL, BUILTIN))
    @patch("app.FirecrawlReader")
    @patch("app.executable", return_value=BINARY)
    def test_reader_failure_preserves_first_pass(self, config, factory, document, permission, throttle):
        factory.return_value.read.side_effect = ReaderError("timed out")
        result = scan_site({"site": URL, "reader": "firecrawl"})
        self.assertTrue(result["company_contacts"])
        self.assertIn("Firecrawl Local: timed out", {p["status"] for p in result["pages"]})


if __name__ == "__main__":
    unittest.main()
