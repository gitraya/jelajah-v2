from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from datetime import date, timedelta
from django.urls import reverse

from .models import PackingItem, PackingCategory
from trips.models import Trip, TripMember, MemberRole, MemberStatus

User = get_user_model()


class PackingModelTests(TestCase):
    """Model tests for packing items"""

    def setUp(self):
        self.user = User.objects.create_user(email="packuser@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="Pack Trip", destination="P", start_date=date.today()+timedelta(days=4), end_date=date.today()+timedelta(days=6))
        self.cat = PackingCategory.objects.create(name="Clothes")
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)

    def test_create_packing_item(self):
        item = PackingItem.objects.create(trip=self.trip, name="Shirt", category=self.cat, quantity=2)
        self.assertEqual(item.name, "Shirt")
        self.assertEqual(item.trip, self.trip)


class PackingAPITests(APITestCase):
    """API tests for packing endpoints"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(email="packapi@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="API Pack Trip", destination="P", start_date=date.today()+timedelta(days=4), end_date=date.today()+timedelta(days=8))
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.cat = PackingCategory.objects.create(name="Gadgets")
        self.client.force_authenticate(user=self.user)

    def test_create_and_list_packing_items(self):
        data = {"name": "Camera", "category_id": str(self.cat.id), "quantity": 1, "packed": False, "assigned_to_id": str(self.member.id)}
        resp = self.client.post(reverse("packing-item-list", kwargs={"trip_id": self.trip.id}), data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        resp = self.client.get(reverse("packing-item-list", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_mark_packed_and_statistics(self):
        item = PackingItem.objects.create(trip=self.trip, name="Hat", category=self.cat, quantity=1, packed=False)
        resp = self.client.patch(reverse("packing-item-detail", kwargs={"trip_id": self.trip.id, "pk": item.id}), {"packed": True}, format="json")
        self.assertIn(resp.status_code, (status.HTTP_200_OK, status.HTTP_202_ACCEPTED))
        item.refresh_from_db()
        self.assertTrue(item.packed)
        resp = self.client.get(reverse("packing-statistics", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("total_items", resp.data)


from backend.scenarios import TripRolesMixin


class PackingAccessTests(TripRolesMixin, APITestCase):
    """Public trips show their packing list; writes follow the same rules as checklist."""

    def setUp(self):
        super().setUp()
        self.category, _ = PackingCategory.objects.get_or_create(name="Roles Test Gear")
        self.mine = PackingItem.objects.create(trip=self.trip, name="Mine", category=self.category, assigned_to=self.member_membership)
        self.theirs = PackingItem.objects.create(trip=self.trip, name="Theirs", category=self.category, assigned_to=self.co_membership)

    def list_url(self):
        return reverse("packing-item-list", kwargs={"trip_id": self.trip.id})

    def detail_url(self, item):
        return reverse("packing-item-detail", kwargs={"trip_id": self.trip.id, "pk": item.id})

    def item(self, assignee=None, **extra):
        data = {"name": "Tent", "category_id": str(self.category.id), **extra}
        if assignee:
            data["assigned_to_id"] = str(assignee.id)
        return data

    def test_private_list_requires_accepted_membership(self):
        self.assert_read_access(self.list_url(), allowed={"owner", "co_organizer", "member"})

    def test_public_list_is_readable_by_everyone(self):
        self.trip.is_public = True
        self.trip.save()
        self.assert_read_access(self.list_url(), allowed=set(self.users))

    def test_public_trip_is_still_read_only_for_outsiders(self):
        self.trip.is_public = True
        self.trip.save()
        for role in ("stranger", "anonymous"):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                self.assertDenied(self.client.post(self.list_url(), self.item(), format="json"))
                self.assertDenied(self.client.delete(self.detail_url(self.mine)))

    def test_organizers_create_items(self):
        self.as_user(self.co_organizer)
        response = self.client.post(self.list_url(), self.item(self.member_membership), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_member_can_create_an_item_assigned_to_themselves(self):
        self.as_user(self.member)
        response = self.client.post(self.list_url(), self.item(self.member_membership), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_member_cannot_create_for_others_or_unassigned(self):
        self.as_user(self.member)
        self.assertDenied(self.client.post(self.list_url(), self.item(self.co_membership), format="json"))
        self.assertDenied(self.client.post(self.list_url(), self.item(), format="json"))

    def test_member_updates_only_their_own_items(self):
        self.as_user(self.member)
        self.assertEqual(
            self.client.patch(self.detail_url(self.mine), {"packed": True}, format="json").status_code,
            status.HTTP_200_OK,
        )
        self.assertDenied(self.client.patch(self.detail_url(self.theirs), {"packed": True}, format="json"))
        self.theirs.refresh_from_db()
        self.assertFalse(self.theirs.packed)
