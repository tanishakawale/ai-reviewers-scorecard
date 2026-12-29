import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.scorecard.main import app
from backend.scorecard.api import dashboard

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/"reports").mkdir()
        self.patcher=patch.object(dashboard,"ROOT",self.root);self.patcher.start();self.addCleanup(self.patcher.stop)
        self.client=TestClient(app,base_url="http://localhost");self.addCleanup(self.client.close)
    def test_empty_reports_no_fabrication(self):
        self.assertEqual(self.client.get("/api/v1/dashboard/experiments").json()["experiments"],[])
    def test_report_listing(self):
        data={"experiment":"mock-A","conditions":{}}
        (self.root/"reports"/"mock-A-comparison.json").write_text(json.dumps(data))
        self.assertEqual(self.client.get("/api/v1/dashboard/experiments").json()["experiments"],[data])
    def test_missing_report_404(self):
        self.assertEqual(self.client.get("/api/v1/dashboard/experiments/missing").status_code,404)
    def test_private_inspection_off_by_default(self):
        with patch.dict(os.environ,{"SCORECARD_PRIVATE_DASHBOARD":"0"}):
            self.assertEqual(self.client.get("/api/v1/dashboard/runs/"+"a"*32).status_code,403)
    def test_private_invalid_id(self):
        with patch.dict(os.environ,{"SCORECARD_PRIVATE_DASHBOARD":"1"}):
            self.assertEqual(self.client.get("/api/v1/dashboard/runs/not-valid").status_code,404)
    def test_download_csv(self):
        (self.root/"reports"/"mock-A-comparison.csv").write_text("condition,f1\nA,0.5")
        response=self.client.get("/api/v1/dashboard/download/mock-A/csv")
        self.assertEqual(response.status_code,200)
        self.assertIn("A,0.5",response.text)

    def test_leaderboard_empty_and_present(self):
        route="/api/v1/dashboard/leaderboard"
        self.assertEqual(self.client.get(route).json(),{"leaderboard":None})
        data={"schema_version":1,"models":[]}
        (self.root/"reports"/"leaderboard.json").write_text(json.dumps(data))
        self.assertEqual(self.client.get(route).json(),{"leaderboard":data})

    def test_leaderboard_download_allowlist(self):
        (self.root/"reports"/"leaderboard.csv").write_text("model,f1\nmock,0.5")
        self.assertEqual(self.client.get("/api/v1/dashboard/leaderboard/download/csv").status_code,200)
        self.assertEqual(self.client.get("/api/v1/dashboard/leaderboard/download/txt").status_code,404)

    def test_context_study_report(self):
        route="/api/v1/dashboard/context-study"
        self.assertEqual(self.client.get(route).json(),{"study":None})
        data={"models":[]}
        (self.root/"reports"/"context-study.json").write_text(json.dumps(data))
        self.assertEqual(self.client.get(route).json(),{"study":data})
        self.assertEqual(self.client.get(route+"/download/json").status_code,200)
        self.assertEqual(self.client.get(route+"/download/txt").status_code,404)

    def test_nonlocal_host_denied(self):
        self.assertEqual(self.client.get("/api/v1/health",headers={"host":"untrusted.example"}).status_code,400)

    def test_private_cross_origin_denied(self):
        with patch.dict(os.environ,{"SCORECARD_PRIVATE_DASHBOARD":"1"}):
            path="/api/v1/dashboard/runs/"+"a"*32
            self.assertEqual(self.client.get(path,headers={"origin":"https://untrusted.example"}).status_code,403)
            self.assertEqual(self.client.get(path,headers={"sec-fetch-site":"cross-site"}).status_code,403)

    def test_security_response_headers(self):
        response=self.client.get("/api/v1/dashboard/experiments")
        self.assertEqual(response.headers["cache-control"],"no-store")
        self.assertEqual(response.headers["x-content-type-options"],"nosniff")

    def test_report_symlink_escape(self):
        target=self.root/"outside.json";target.write_text("{}")
        link=self.root/"reports"/"leaderboard.json"
        try:link.symlink_to(target)
        except OSError:self.skipTest("Symlink creation unavailable on this OS")
        self.assertEqual(self.client.get("/api/v1/dashboard/leaderboard").status_code,404)
