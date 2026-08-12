import json
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse


# #136 - TestCase (not SimpleTestCase) because health_check now pings
# the DB with `SELECT 1` to fail closed when Postgres is unreachable.
class HealthCheckTests(TestCase):
    def test_health_endpoint_returns_ok(self):
        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {"status": "ok"})

    def test_api_health_endpoint_returns_ok(self):
        response = self.client.get(reverse("api-health"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {"status": "ok"})

    def test_health_endpoint_returns_503_when_db_unreachable(self):
        """#136 - fail-closed on DB outage so docker HEALTHCHECK +
        `depends_on: service_healthy` flip red. Patches the cursor() call
        site to raise DatabaseError; the view should swallow + 503."""
        with patch(
            "vezilka_data_donations.views.connection.cursor",
            side_effect=DatabaseError("simulated outage"),
        ):
            response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 503)
        body = json.loads(response.content)
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["db"], "unreachable")
