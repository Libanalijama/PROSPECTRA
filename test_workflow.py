"""Exercise the shipping launcher and API with offline source fixtures."""
from http.cookiejar import CookieJar
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from demo_sources import DIRECTORY, SITE, TEAM


class WorkflowTest(unittest.TestCase):
    def start_service(self):
        self.service = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("app.py")), "--port", "0", "--no-browser",
             "--data-dir", str(self.root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        launch_url = self.service.stdout.readline().strip()
        self.assertTrue(launch_url.startswith("http://127.0.0.1:"))
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        with self.opener.open(launch_url, timeout=5) as response:
            self.assertIn(b"PROSPECTRA", response.read())
            self.url = response.url
        with self.assertRaises(HTTPError) as error:
            urlopen(self.url + "api/workspace", timeout=5)
        with error.exception as response:
            self.assertEqual(response.code, 403)

    def stop_service(self):
        if self.service:
            self.service.terminate()
            self.service.communicate(timeout=5)
            self.service = None

    def request(self, path, data=None, demo=True):
        headers = {"X-Prospectra-Workspace": "demo"} if demo else {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.url + "api/" + path,
                          data=None if data is None else json.dumps(data).encode(), headers=headers)
        with self.opener.open(request, timeout=5) as response:
            return json.load(response)

    def job(self, **params):
        job = self.request("jobs", params)
        for _ in range(80):
            state = self.request("jobs/" + job["id"])
            if state["status"] in {"complete", "failed"}:
                self.assertEqual(state["status"], "complete", state)
                return state
            time.sleep(.05)
        self.fail("Fixture job did not complete")

    def test_demo_review_restart_and_export(self):
        self.service = None
        self.addCleanup(self.stop_service)
        with TemporaryDirectory() as scratch:
            self.root = Path(scratch)
            self.start_service()
            self.assertFalse(self.request("workspace", demo=False)["leads"])
            self.assertEqual(self.job(kind="directory", url=DIRECTORY)["count"], 1)
            company = self.request("workspace")["review"][0]
            company_id = self.request("workspace/review", {"id": company["id"], "decision": "accept"})["lead_id"]
            self.assertEqual(self.job(kind="scan", site=SITE, company=company["company"])["count"], 3)
            for row in self.request("workspace")["review"]:
                decision = "reject" if row["name"] == "Ellis March" else "accept"
                self.request("workspace/review", {"id": row["id"], "decision": decision})
            leads = self.request("workspace")["leads"]
            self.assertEqual(len(leads), 2)
            self.assertEqual(next(row["id"] for row in leads if not row["name"]), company_id)
            person = next(row for row in leads if row["name"] == "Rowan Vale")
            self.assertTrue(any(c["url"] == TEAM and c["type"] == "Named work email" for c in person["contacts"]))
            self.assertTrue(any(c["scope"] == "company" and c["type"] == "Company phone" for c in person["contacts"]))
            self.request("workspace/save", {"id": person["id"], "saved": True})
            self.stop_service()
            self.start_service()
            state = self.request("workspace")
            self.assertFalse(state["review"])
            self.assertTrue(next(row for row in state["leads"] if row["id"] == person["id"])["saved"])
            self.assertFalse(self.request("workspace", demo=False)["leads"])
            exported = self.request("workspace/export", {"ids": [person["id"]]})
            self.assertEqual(exported["count"], 1)
            rows = list(csv.DictReader(io.StringIO(exported["csv"].lstrip("\ufeff"))))
            self.assertEqual(rows[0]["named_work_email"], "rowan.vale@northline-studios.example")
            self.assertIn(TEAM, rows[0]["contact_evidence_json"])
            self.assertIn(SITE + "contact", rows[0]["contact_evidence_json"])
            self.stop_service()


if __name__ == "__main__":
    unittest.main()
