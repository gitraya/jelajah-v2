from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from datetime import timedelta, date
from django.urls import reverse
from django.utils import timezone

from .models import ItineraryItem, ItineraryType, ItineraryStatus
from trips.models import Trip, TripMember, MemberRole, MemberStatus

User = get_user_model()


class ItineraryModelTests(TestCase):
    """Model tests for itinerary items"""

    def setUp(self):
        self.user = User.objects.create_user(email="ituser@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="IT Trip", destination="Z", start_date=date.today()+timedelta(days=5), end_date=date.today()+timedelta(days=7))
        self.it_type = ItineraryType.objects.create(name="Historical")
    def test_create_itinerary_item(self):
        visit_time = timezone.now() + timedelta(days=6)
        item = ItineraryItem.objects.create(trip=self.trip, name="Visit", type=self.it_type, visit_time=visit_time)
        item = ItineraryItem.objects.create(trip=self.trip, name="Visit", type=self.it_type, visit_time=visit_time)
        self.assertEqual(item.name, "Visit")
        self.assertEqual(item.trip, self.trip)


class ItineraryAPITests(APITestCase):
    """API tests for itinerary endpoints"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(email="itapi@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="API IT Trip", destination="Z", start_date=date.today()+timedelta(days=5), end_date=date.today()+timedelta(days=8))
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.it_type = ItineraryType.objects.create(name="Adventure")
        self.client.force_authenticate(user=self.user)
    def test_create_and_list_itinerary_items(self):
        visit_time = (timezone.now() + timedelta(days=6)).isoformat()
        data = {
            "name": "Beach Visit",
            "type_id": str(self.it_type.id),
            "visit_time": visit_time,
            "status": ItineraryStatus.PLANNED
        }
        resp = self.client.post(reverse("itinerary-item-list", kwargs={"trip_id": self.trip.id}), data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        resp = self.client.get(reverse("itinerary-item-list", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(len(resp.data) >= 1)

    def test_itinerary_statistics(self):
        ItineraryItem.objects.create(trip=self.trip, name="A", type=self.it_type, status=ItineraryStatus.PLANNED)
        ItineraryItem.objects.create(trip=self.trip, name="B", type=self.it_type, status=ItineraryStatus.VISITED)
        resp = self.client.get(reverse("itinerary-statistics", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("total", resp.data)
        self.assertIn("visited", resp.data)


class ItineraryCostAndBookingTests(APITestCase):
    """cost / booking_url on itinerary items and total_cost in statistics"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(email="itcost@example.com", password="testpass123")
        self.trip = Trip.objects.create(owner=self.user, title="Cost Trip", destination="Z", start_date=date.today()+timedelta(days=5), end_date=date.today()+timedelta(days=8))
        TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.it_type = ItineraryType.objects.create(name="Museum")
        self.client.force_authenticate(user=self.user)
        self.list_url = reverse("itinerary-item-list", kwargs={"trip_id": self.trip.id})

    def _payload(self, **extra):
        return {
            "name": "Louvre",
            "type_id": str(self.it_type.id),
            "visit_time": (timezone.now() + timedelta(days=6)).isoformat(),
            **extra,
        }

    def test_create_read_and_update_cost_and_booking_url(self):
        resp = self.client.post(self.list_url, self._payload(cost="150000", booking_url="https://www.louvre.fr/"), format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data["cost"], "150000.00")
        self.assertEqual(resp.data["booking_url"], "https://www.louvre.fr/")

        detail_url = reverse("itinerary-item-detail", kwargs={"trip_id": self.trip.id, "pk": resp.data["id"]})
        resp = self.client.patch(detail_url, {"cost": "0", "booking_url": ""}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["cost"], "0.00")
        self.assertEqual(resp.data["booking_url"], "")

        resp = self.client.patch(detail_url, {"cost": None}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIsNone(resp.data["cost"])

    def test_cost_and_booking_url_are_optional(self):
        resp = self.client.post(self.list_url, self._payload(), format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(resp.data["cost"])
        self.assertEqual(resp.data["booking_url"], "")

    def test_rejects_negative_cost_and_invalid_url(self):
        resp = self.client.post(self.list_url, self._payload(cost="-1"), format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("cost", resp.data)
        resp = self.client.post(self.list_url, self._payload(booking_url="not a url"), format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("booking_url", resp.data)

    def test_statistics_total_cost_ignores_unknown_costs(self):
        ItineraryItem.objects.create(trip=self.trip, name="A", type=self.it_type, cost=100000)
        ItineraryItem.objects.create(trip=self.trip, name="B", type=self.it_type, cost=0)
        ItineraryItem.objects.create(trip=self.trip, name="C", type=self.it_type, cost=None)
        ItineraryItem.objects.create(trip=self.trip, name="D", type=self.it_type, cost="25000.50")
        resp = self.client.get(reverse("itinerary-statistics", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["total_cost"], "125000.50")

    def test_statistics_total_cost_zero_when_empty(self):
        resp = self.client.get(reverse("itinerary-statistics", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.data["total_cost"], "0.00")


from datetime import datetime, time

from django.utils import timezone

from backend.scenarios import TripRolesMixin


class ItineraryAccessTests(TripRolesMixin, APITestCase):
    """Public trips show their itinerary; only the owner and organizers change it."""

    def setUp(self):
        super().setUp()
        self.type, _ = ItineraryType.objects.get_or_create(name="Roles Test Type")
        self.stop = ItineraryItem.objects.create(trip=self.trip, name="Temple", type=self.type)

    def list_url(self):
        return reverse("itinerary-item-list", kwargs={"trip_id": self.trip.id})

    def detail_url(self):
        return reverse("itinerary-item-detail", kwargs={"trip_id": self.trip.id, "pk": self.stop.id})

    def visit(self, day_offset):
        day = self.trip.start_date + timedelta(days=day_offset)
        return timezone.make_aware(datetime.combine(day, time(10, 0))).isoformat()

    def test_private_itinerary_requires_accepted_membership(self):
        self.assert_read_access(self.list_url(), allowed={"owner", "co_organizer", "member"})
        self.assert_read_access(
            reverse("itinerary-organized-list", kwargs={"trip_id": self.trip.id}),
            allowed={"owner", "co_organizer", "member"},
        )

    def test_public_itinerary_is_readable_by_everyone(self):
        self.trip.is_public = True
        self.trip.save()
        self.assert_read_access(self.list_url(), allowed=set(self.users))

    def test_only_owner_and_organizers_can_write(self):
        for role, allowed in (("owner", True), ("co_organizer", True), ("member", False),
                              ("pending", False), ("stranger", False), ("anonymous", False)):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                response = self.client.post(self.list_url(), {
                    "name": f"Stop by {role}", "type_id": str(self.type.id), "visit_time": self.visit(1),
                }, format="json")
                if allowed:
                    self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                else:
                    self.assertDenied(response)
                    self.assertDenied(self.client.delete(self.detail_url()))
        self.assertTrue(ItineraryItem.objects.filter(id=self.stop.id).exists())

    def test_visit_time_must_fall_within_the_trip(self):
        self.as_user(self.owner)
        for offset in (-1, (self.trip.end_date - self.trip.start_date).days + 1):
            with self.subTest(offset=offset):
                response = self.client.post(self.list_url(), {
                    "name": "Out of range", "type_id": str(self.type.id), "visit_time": self.visit(offset),
                }, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
