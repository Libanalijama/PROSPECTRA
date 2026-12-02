from pathlib import Path
import json
import os
import unittest
from unittest.mock import patch

from web_discovery import search_companies


class WebDiscoveryTests(unittest.TestCase):
    @patch("web_discovery.executable", return_value=None)
    @patch("web_discovery.HTTPSConnection")
    def test_web_search_can_run_without_a_local_cli(self, connection, binary):
        client=connection.return_value
        response=client.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps({"success":True,"data":{"web":[
            {"title":"Example Studio","url":"https://example-studio.example/"}
        ]}}).encode()
        rows=search_companies("animation studio UK",40)
        connection.assert_called_once_with("api.firecrawl.dev",timeout=25)
        method,path,body,headers=client.request.call_args.args
        self.assertEqual((method,path),("POST","/v2/search"))
        self.assertEqual(json.loads(body),{"query":"animation studio UK","limit":40})
        self.assertNotIn("Authorization",headers)
        self.assertEqual(rows[0]["website"],"https://example-studio.example/")
        client.close.assert_called_once()

    @patch("web_discovery.executable", return_value=Path("/test/firecrawl-local"))
    @patch("web_discovery.HTTPSConnection")
    def test_account_key_goes_only_to_the_search_endpoint(self, connection, binary):
        client=connection.return_value
        response=client.getresponse.return_value
        response.status=200
        response.read.return_value=b'{"success":true,"data":{"web":[]}}'
        self.assertEqual(search_companies("studio UK",150,"fc-testkey000"),[])
        method,path,body,headers=client.request.call_args.args
        self.assertEqual((method,path),("POST","/v2/search"))
        self.assertEqual(json.loads(body),{"query":"studio UK","limit":100})
        self.assertEqual(headers["Authorization"],"Bearer fc-testkey000")
        connection.assert_called_once_with("api.firecrawl.dev",timeout=25)

    @patch("web_discovery.executable", return_value=Path("/test/firecrawl-local"))
    @patch("web_discovery.run_json")
    def test_keyless_search_returns_company_hints_and_skips_directory_hits(self, run, binary):
        run.return_value = (0, {"success": True, "data": {"web": [
            {"title": "Top UK Marketing Agencies", "url": "https://clutch.co/uk/digital-marketing"},
            {"title": "Marketing Automation - Example Studio", "url": "https://example-studio.example/marketing-automation/"},
            {"title": "Example Team", "url": "https://linkedin.com/company/example"},
            {"title": "Internal", "url": "http://localhost/contact"},
            {"title": "Start a Sales Funnel Agency", "url": "https://example.org/start-a-sales-funnel-agency/"},
            {"title": "Build Pipelines", "url": "https://blog.example.org/build-pipelines/"},
        ]}})
        with patch.dict(os.environ, {"FIRECRAWL_API_KEY": "never-forward"}):
            items = search_companies("marketing agency UK", 10)
        command, env, timeout = run.call_args.args
        self.assertEqual(command[-2:], ["--", "marketing agency UK"])
        self.assertEqual(env["FIRECRAWL_CLOUD"], "search")
        self.assertNotIn("FIRECRAWL_API_KEY", env)
        self.assertEqual(env["FIRECRAWL_CLI_CREDENTIALS"], os.devnull)
        self.assertEqual([row["company"] for row in items], ["Example Studio"])
        self.assertEqual(items[0]["website"], "https://example-studio.example/")
        self.assertEqual(items[0]["sector"], "")
        self.assertEqual(items[0]["location"], "")
