"""Exercise provisioning without a PostHog account or network."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from posthog_dashboard import NAME, insights, provision


class DashboardTests(unittest.TestCase):
    def test_offline_preview(self):
        output = subprocess.check_output(
            [sys.executable, str(Path(__file__).with_name("posthog_dashboard.py"))],
            stdin=subprocess.DEVNULL,
        )
        self.assertEqual(json.loads(output), {"name": NAME, "insights": insights()})
        self.assertEqual(len(insights()), 8)
        setup = insights()["Setup to saved negotiation"]["source"]["series"]
        self.assertEqual(setup[0]["properties"][0]["value"], ["setup"])
        self.assertEqual(setup[1]["event"], "scenario_created")
        for insight in insights().values():
            source = insight["source"]
            if source["kind"] == "HogQLQuery":
                self.assertIn("distinct_id != 'anonymous'", source["query"])
                self.assertIn("INTERVAL 30 DAY", source["query"])
                self.assertNotIn("SELECT *", source["query"])

    def test_resume_after_partial_setup_and_skip_existing(self):
        dashboards = [{"name": "Other", "id": 1}]
        tiles = [{"text": "Keep manual notes"}]

        def request(path, data=None):
            if path == "dashboards/":
                dashboards.append({"name": data["name"], "id": 32})
                return dashboards[-1]
            if path == "dashboards/32/":
                return {"tiles": tiles}
            if path == "insights/":
                self.assertEqual(data["dashboards"], [32])
                tiles.append({"insight": data})
                return {}
            offset = int(path.split("offset=")[1])
            return {
                "results": dashboards[offset : offset + 1],
                "next": "next" if len(dashboards) > offset + 1 else None,
            }

        self.assertEqual(provision(request), (32, 8))
        tiles.pop()
        self.assertEqual(provision(request), (32, 1))
        self.assertEqual(provision(request), (32, 0))
        self.assertEqual(len(tiles), 9)
        dashboards.append({"name": NAME, "id": 33})
        with self.assertRaises(ValueError):
            provision(request)
