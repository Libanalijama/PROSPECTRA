import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from research_agent import research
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
        rows = research(BRIEF, lambda page: None, discover, guide, scan, True)["items"]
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

    @patch("research_agent.generate_terms", return_value={})
    def test_manual_fallback_does_not_score_a_negated_signal(self, _):
        scan = Mock(return_value={"company": "Example Studio", "company_contacts": [], "people": [],
            "observations": [{"text": "We are not expanding our facilities.", "url": STUDIO + "about"}]})
        entries = research(BRIEF, lambda page: None, lambda _: {"items": [ITEM]}, lambda _: {"items": []}, scan, False)
        fit = entries["items"][0]["research_fit"]
        self.assertEqual(fit["mode"], "Manual criteria")
        self.assertNotIn("Buying signal", {m["criterion"] for m in fit["matches"]})
        self.assertEqual(scan.call_args.args[0]["reader"], "builtin")


if __name__ == "__main__":
    unittest.main()
