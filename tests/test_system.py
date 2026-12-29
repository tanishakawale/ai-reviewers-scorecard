import unittest
from fastapi.testclient import TestClient
from backend.scorecard.main import app

class SystemTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app,base_url="http://localhost")
        self.addCleanup(self.client.close)

    def test_health(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "scorecard"})

    def test_openapi_documents_health(self):
        response = self.client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("/api/v1/health", response.json()["paths"])

    def test_unregistered_route(self):
        self.assertEqual(self.client.get("/api/v1/runs").status_code, 404)

if __name__ == "__main__":
    unittest.main()
