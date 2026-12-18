from fastapi.testclient import TestClient
from src.main import app
import unittest


class TestHealthCheck(unittest.TestCase):
    def test_health_check(self) -> None:
        """Test the health check endpoint"""
        client = TestClient(app)
        response = client.get("/dev_tools/health")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"status": "ok"})