from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from datetime import date, timedelta
from django.urls import reverse

from .models import ChecklistItem, ChecklistCategory, ChecklistPriority
from trips.models import Trip, TripMember, MemberRole, MemberStatus

User = get_user_model()


class ChecklistModelTests(TestCase):
    """Model tests for checklist items"""

    def setUp(self):
        self.user = User.objects.create_user(email="checkuser@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="Check Trip", destination="C", start_date=date.today()+timedelta(days=2), end_date=date.today()+timedelta(days=4))
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)

    def test_create_checklist_item(self):
        item = ChecklistItem.objects.create(trip=self.trip, title="Pack passport", category=ChecklistCategory.PRE_TRIP, priority=ChecklistPriority.HIGH, is_completed=False)
        self.assertEqual(item.title, "Pack passport")
        self.assertFalse(item.is_completed)


class ChecklistAPITests(APITestCase):
    """API tests for checklist endpoints"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(email="checkapi@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="API Check Trip", destination="C", start_date=date.today()+timedelta(days=2), end_date=date.today()+timedelta(days=6))
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.client.force_authenticate(user=self.user)

    def test_create_and_list_checklist_items(self):
        data = {"title": "Buy adapter", "category": ChecklistCategory.PRE_TRIP, "priority": ChecklistPriority.MEDIUM, "position": 1, "assigned_to_id": str(self.member.id)}
        resp = self.client.post(reverse("checklist-item-list", kwargs={"trip_id": self.trip.id}), data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        resp = self.client.get(reverse("checklist-item-list", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_mark_completed_and_statistics(self):
        item = ChecklistItem.objects.create(trip=self.trip, title="Visa", category=ChecklistCategory.PRE_TRIP, is_completed=False)
        resp = self.client.patch(reverse("checklist-item-detail", kwargs={"trip_id": self.trip.id, "pk": item.id}), {"is_completed": True}, format="json")
        self.assertIn(resp.status_code, (status.HTTP_200_OK, status.HTTP_202_ACCEPTED))
        item.refresh_from_db()
        self.assertTrue(item.is_completed)
        resp = self.client.get(reverse("checklist-statistics", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("total_items", resp.data)


from backend.scenarios import TripRolesMixin


class ChecklistAccessTests(TripRolesMixin, APITestCase):
    """Organizers manage every task; a regular member only tasks assigned to them."""

    def setUp(self):
        super().setUp()
        self.mine = ChecklistItem.objects.create(trip=self.trip, title="Mine", assigned_to=self.member_membership)
        self.theirs = ChecklistItem.objects.create(trip=self.trip, title="Theirs", assigned_to=self.co_membership)

    def list_url(self):
        return reverse("checklist-item-list", kwargs={"trip_id": self.trip.id})

    def detail_url(self, item):
        return reverse("checklist-item-detail", kwargs={"trip_id": self.trip.id, "pk": item.id})

    def test_read_requires_accepted_membership(self):
        self.assert_read_access(self.list_url(), allowed={"owner", "co_organizer", "member"})

    def test_organizers_create_tasks_for_anyone(self):
        for role in ("owner", "co_organizer"):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                response = self.client.post(self.list_url(), {
                    "title": f"From {role}", "assigned_to_id": str(self.member_membership.id),
                }, format="json")
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_member_can_create_a_task_assigned_to_themselves(self):
        self.as_user(self.member)
        response = self.client.post(self.list_url(), {
            "title": "Self task", "assigned_to_id": str(self.member_membership.id),
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_member_cannot_create_a_task_for_someone_else(self):
        self.as_user(self.member)
        response = self.client.post(self.list_url(), {
            "title": "For co", "assigned_to_id": str(self.co_membership.id),
        }, format="json")
        self.assertDenied(response)

    def test_member_updates_only_their_own_tasks(self):
        self.as_user(self.member)
        self.assertEqual(
            self.client.patch(self.detail_url(self.mine), {"is_completed": True}, format="json").status_code,
            status.HTTP_200_OK,
        )
        self.assertDenied(self.client.patch(self.detail_url(self.theirs), {"is_completed": True}, format="json"))
        self.assertDenied(self.client.delete(self.detail_url(self.theirs)))
        self.theirs.refresh_from_db()
        self.assertFalse(self.theirs.is_completed)

    def test_outsiders_cannot_write(self):
        for role in ("pending", "stranger", "anonymous"):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                self.assertDenied(self.client.post(self.list_url(), {"title": "x"}, format="json"))
                self.assertDenied(self.client.delete(self.detail_url(self.mine)))
        self.assertTrue(ChecklistItem.objects.filter(id=self.mine.id).exists())

    def test_cannot_assign_to_a_pending_member(self):
        self.as_user(self.owner)
        response = self.client.post(self.list_url(), {
            "title": "x", "assigned_to_id": str(self.pending_membership.id),
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
