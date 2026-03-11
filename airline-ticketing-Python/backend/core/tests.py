from __future__ import annotations

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient


class PrometheusMetricsEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_metrics_endpoint_exposes_prometheus_text(self):
        health_response = self.client.get('/health')
        self.assertEqual(health_response.status_code, 200)

        response = self.client.get('/metrics')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/plain', response['Content-Type'])

        body = response.content.decode('utf-8')
        self.assertIn('airline_http_requests_total', body)
        self.assertIn('airline_http_request_duration_seconds', body)
        self.assertIn('airline_search_requests_total', body)
        self.assertIn('airline_offer_quotes_total', body)
        self.assertIn('airline_hold_operations_total', body)
        self.assertIn('airline_business_events_total', body)
        self.assertIn('airline_agent_runs_total', body)
        self.assertIn('airline_celery_queue_depth', body)

    def test_health_request_is_counted_in_http_metrics(self):
        self.client.get('/health')
        response = self.client.get('/metrics')
        body = response.content.decode('utf-8')

        self.assertIn('view="health"', body)
        self.assertIn('status="200"', body)
