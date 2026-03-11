from __future__ import annotations

from django.test import TestCase
from rest_framework.test import APIClient

from apps.member.models import Member, Passenger, PassengerType
from core.jwt_utils import create_token


class MemberProfileSummaryApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.member = Member.objects.create(mobile="13800000000")
        self.client.credentials(HTTP_TOKEN=create_token(member_id=self.member.id, mobile=self.member.mobile))
        Passenger.objects.create(member=self.member, name="Alice", id_card="ID1001", passenger_type=PassengerType.ADULT)

    def test_profile_summary_returns_member_and_passenger_count(self):
        response = self.client.get('/member/profile/summary')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['content']['member']['mobile'], self.member.mobile)
        self.assertEqual(response.data['content']['passenger_count'], 1)


class PassengerSaveApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.member = Member.objects.create(mobile="13800000001")
        self.client.credentials(HTTP_TOKEN=create_token(member_id=self.member.id, mobile=self.member.mobile))

    def test_save_passenger_accepts_null_id_for_create(self):
        response = self.client.post(
            "/member/passenger/save",
            {
                "id": None,
                "name": "demo_01",
                "id_card": "310000000000000000",
                "passenger_type": PassengerType.ADULT,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertEqual(Passenger.objects.filter(member=self.member).count(), 1)
