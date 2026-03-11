from __future__ import annotations

from django.test import TestCase
from rest_framework.test import APIClient

from apps.ops.models import OpsUser
from apps.supply.management.commands.seed_demo_data import Command as SeedDemoCommand


class OpsApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        SeedDemoCommand().handle(days=2, train_pricing_model=False)

    def setUp(self):
        self.client = APIClient()

    def login_ops(self):
        response = self.client.post(
            "/ops/api/v1/auth/login/",
            {"username": "admin", "password": "admin123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        return response.data["content"]["token"]

    def test_ops_default_admin_can_login(self):
        response = self.client.post(
            "/ops/api/v1/auth/login/",
            {"username": "admin", "password": "admin123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(OpsUser.objects.filter(username="admin").exists())
        self.assertIn("token", response.data["content"])

    def test_dashboard_requires_ops_auth(self):
        response = self.client.get("/ops/api/v1/dashboard/summary/")
        self.assertEqual(response.status_code, 401)

    def test_dashboard_and_observability_with_ops_auth(self):
        token = self.login_ops()
        self.client.credentials(HTTP_X_OPS_TOKEN=token)

        dashboard = self.client.get("/ops/api/v1/dashboard/summary/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("cards", dashboard.data["content"])

        observability = self.client.get("/ops/api/v1/observability/overview/")
        self.assertEqual(observability.status_code, 200)
        self.assertIn("links", observability.data["content"])

    def test_pricing_overview_with_ops_auth(self):
        token = self.login_ops()
        self.client.credentials(HTTP_X_OPS_TOKEN=token)
        response = self.client.get("/ops/api/v1/pricing/overview/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("models", response.data["content"])


    def test_ops_pricing_preview_sample_works(self):
        token = self.login_ops()
        self.client.credentials(HTTP_X_OPS_TOKEN=token)
        overview = self.client.get("/ops/api/v1/pricing/overview/")
        sample = overview.data["content"]["preview_samples"][0]["payload"]
        response = self.client.post("/ops/api/v1/pricing/preview/", sample, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("inference", response.data["content"])

    def test_base_airport_crud_page_with_ops_auth(self):
        token = self.login_ops()
        self.client.credentials(HTTP_X_OPS_TOKEN=token)

        listing = self.client.get("/ops/api/v1/base/airports/")
        self.assertEqual(listing.status_code, 200)
        self.assertIsInstance(listing.data["content"], list)

        created = self.client.post(
            "/ops/api/v1/base/airports/",
            {
                "iata_code": "TST",
                "name": "Test Airport",
                "city": "Test City",
                "country": "Testland",
                "timezone": "UTC",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["content"]["iata_code"], "TST")

    def test_service_meta_and_agent_pages_with_ops_auth(self):
        token = self.login_ops()
        self.client.credentials(HTTP_X_OPS_TOKEN=token)

        meta = self.client.get("/ops/api/v1/service/meta/")
        self.assertEqual(meta.status_code, 200)
        self.assertIn("cabin_class_options", meta.data["content"])

        sessions = self.client.get("/ops/api/v1/agent/sessions/")
        self.assertEqual(sessions.status_code, 200)
        self.assertIsInstance(sessions.data["content"], list)

        runs = self.client.get("/ops/api/v1/agent/runs/")
        self.assertEqual(runs.status_code, 200)
        self.assertIsInstance(runs.data["content"], list)
