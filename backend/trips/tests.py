from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from datetime import date, timedelta
from decimal import Decimal

from .models import Trip, TripMember, TripStatus, MemberStatus, MemberRole, SavedTrip, TripReview
from users.tests import LOCAL_STORAGES

User = get_user_model()


class TripModelTests(TestCase):
    """Model-level tests for Trip and TripMember"""

    def setUp(self):
        self.user = User.objects.create_user(
            email="modeluser@example.com",
            password="testpass123",
            first_name="Model",
            last_name="User",
        )

    def test_create_trip_and_str(self):
        trip = Trip.objects.create(
            owner=self.user,
            title="Test Trip",
            destination="Testland",
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=8),
            budget=Decimal("15000000.00"),
        )
        self.assertEqual(str(trip), "Test Trip")
        self.assertEqual(trip.owner, self.user)

    def test_trip_member_creation(self):
        trip = Trip.objects.create(
            owner=self.user,
            title="Member Trip",
            destination="Somewhere",
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=7),
        )
        member = TripMember.objects.create(
            trip=trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED
        )
        self.assertEqual(member.role, MemberRole.ORGANIZER)
        self.assertIn(member, trip.trip_members.all())


class TripAPITests(APITestCase):
    """API tests for TripViewSet and TripMember endpoints"""

    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email="owner@example.com", password="testpass123", first_name="Owner"
        )
        self.user = User.objects.create_user(
            email="user@example.com", password="testpass123", first_name="User"
        )
        self.client.force_authenticate(user=self.owner)

    def test_create_trip(self):
        data = {
            "title": "API Trip",
            "destination": "APIland",
            "start_date": (date.today() + timedelta(days=10)).isoformat(),
            "end_date": (date.today() + timedelta(days=12)).isoformat(),
            "budget": "18500000.00",
            "duration": 2,
            "is_public": True,
        }
        resp = self.client.post(reverse("trip-list"), data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Trip.objects.filter(title="API Trip").exists())

    def test_list_and_filter_trips(self):
        Trip.objects.create(
            owner=self.owner,
            title="Bali Trip",
            destination="Bali",
            start_date=date.today() + timedelta(days=10),
            end_date=date.today() + timedelta(days=15),
            is_public=True,
        )
        Trip.objects.create(
            owner=self.owner,
            title="Jakarta Trip",
            destination="Jakarta",
            start_date=date.today() + timedelta(days=20),
            end_date=date.today() + timedelta(days=23),
            is_public=True,
        )
        resp = self.client.get(reverse("trip-list") + "?destination=Bali")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]["destination"], "Bali")

    def test_retrieve_update_and_soft_delete(self):
        trip = Trip.objects.create(
            owner=self.owner,
            title="To Update",
            destination="City",
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=7),
        )
        # retrieve
        resp = self.client.get(reverse("trip-detail", kwargs={"pk": trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        # update
        patch = {"title": "Updated Title"}
        resp = self.client.patch(reverse("trip-detail", kwargs={"pk": trip.id}), patch, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        trip.refresh_from_db()
        self.assertEqual(trip.title, "Updated Title")
        # soft delete
        resp = self.client.delete(reverse("trip-detail", kwargs={"pk": trip.id}))
        self.assertIn(resp.status_code, (status.HTTP_204_NO_CONTENT, status.HTTP_200_OK))
        trip.refresh_from_db()
        self.assertEqual(trip.status, TripStatus.DELETED)

    def test_trip_member_api(self):
        trip = Trip.objects.create(
            owner=self.owner,
            title="Members API",
            destination="Dest",
            start_date=date.today() + timedelta(days=3),
            end_date=date.today() + timedelta(days=5),
        )
        TripMember.objects.create(
            trip=trip, user=self.owner, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED
        )
    
        # add member
        data = {"user_id": str(self.user.id), "role": MemberRole.MEMBER, "status": MemberStatus.PENDING}
        resp = self.client.post(reverse("trip-member-list", kwargs={"trip_id": trip.id}), data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TripMember.objects.filter(trip=trip).count(), 2)  # owner created in create() or owner-only test

        # list members
        resp = self.client.get(reverse("trip-member-list", kwargs={"trip_id": trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # update member status
        member = TripMember.objects.filter(trip=trip, user=self.user).first()
        patch = {"status": MemberStatus.ACCEPTED}
        resp = self.client.patch(
            reverse("trip-member-detail", kwargs={"trip_id": trip.id, "pk": member.id}), patch, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        member.refresh_from_db()
        self.assertEqual(member.status, MemberStatus.ACCEPTED)


class TripCoverTests(APITestCase):
    """PUT/DELETE /api/trips/<id>/cover/ manage the trip's cover image."""

    def setUp(self):
        import tempfile
        from django.core.cache import cache
        from django.test import override_settings

        cache.clear()  # throttle history lives in the cache
        self.media_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.media_dir.name, STORAGES=LOCAL_STORAGES)
        self.override.enable()

        self.owner = User.objects.create_user(email="cover-owner@example.com", password="testpass123")
        self.member = User.objects.create_user(email="cover-member@example.com", password="testpass123")
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Cover Trip",
            destination="Bali",
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=8),
        )
        TripMember.objects.create(trip=self.trip, user=self.owner, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        TripMember.objects.create(trip=self.trip, user=self.member, role=MemberRole.MEMBER, status=MemberStatus.ACCEPTED)
        self.url = reverse("trip-cover", args=[self.trip.id])

    def tearDown(self):
        self.override.disable()
        self.media_dir.cleanup()

    def image(self, size=(3000, 1500)):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        buffer = BytesIO()
        Image.new("RGB", size, "blue").save(buffer, format="JPEG")
        return SimpleUploadedFile("cover.jpg", buffer.getvalue(), content_type="image/jpeg")

    def upload(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.put(self.url, {"cover_image": self.image()}, format="multipart")

    def test_organizer_uploads_resized_webp_cover(self):
        from PIL import Image

        self.client.force_authenticate(user=self.owner)
        response = self.upload()

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["cover_image"].endswith(".webp"))
        self.trip.refresh_from_db()
        with Image.open(self.trip.cover_image.path) as stored:
            self.assertEqual(stored.size, (1600, 800))

    def test_replacing_and_removing_cover_deletes_old_files(self):
        import os

        self.client.force_authenticate(user=self.owner)
        self.upload()
        self.trip.refresh_from_db()
        first = self.trip.cover_image.path

        self.upload()
        self.trip.refresh_from_db()
        second = self.trip.cover_image.path
        self.assertFalse(os.path.exists(first))

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["cover_image"])
        self.assertFalse(os.path.exists(second))

    def test_regular_member_cannot_change_cover(self):
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.upload().status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_change_cover(self):
        self.assertIn(self.upload().status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_rejects_invalid_image_and_missing_file(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_authenticate(user=self.owner)
        bogus = SimpleUploadedFile("cover.jpg", b"nope", content_type="image/jpeg")
        response = self.client.put(self.url, {"cover_image": bogus}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.put(self.url, {}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_trip_edit_cannot_set_cover(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(
            reverse("trip-detail", args=[self.trip.id]), {"cover_image": "trip_covers/evil.webp"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.trip.refresh_from_db()
        self.assertFalse(self.trip.cover_image)


class TripDuplicateTests(APITestCase):
    """POST /api/trips/<id>/duplicate/"""

    def setUp(self):
        from itineraries.models import ItineraryItem, ItineraryType, ItineraryStatus
        from packing.models import PackingItem
        from checklist.models import ChecklistItem
        from expenses.models import Expense
        from .models import Tag

        self.client = APIClient()
        self.owner = User.objects.create_user(email="dup-owner@example.com", password="testpass123")
        self.stranger = User.objects.create_user(email="dup-stranger@example.com", password="testpass123")
        self.start = date.today() + timedelta(days=10)
        self.source = Trip.objects.create(
            owner=self.owner, title="Kyoto", destination="Kyoto, Japan", description="Temples",
            notes="Bring cash", start_date=self.start, end_date=self.start + timedelta(days=3),
            member_spots=4, duration=4, budget=Decimal("9000000.00"), difficulty="MODERATE",
            status=TripStatus.ONGOING, is_public=True, is_joinable=False,
        )
        self.tag = Tag.objects.create(name="Temples", slug="temples", usage_count=1)
        self.source.tags.add(self.tag)
        self.owner_member = TripMember.objects.create(trip=self.source, user=self.owner, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.it_type = ItineraryType.objects.create(name="Temple")
        from django.utils import timezone
        from datetime import datetime, time
        self.visit_time = timezone.make_aware(datetime.combine(self.start + timedelta(days=1), time(9, 30)))
        ItineraryItem.objects.create(
            trip=self.source, name="Kinkaku-ji", type=self.it_type, visit_time=self.visit_time,
            status=ItineraryStatus.VISITED, cost=Decimal("50000"), booking_url="https://www.shokoku-ji.jp/kinkakuji/",
        )
        PackingItem.objects.create(trip=self.source, name="Shoes", quantity=2, packed=True, assigned_to=self.owner_member)
        ChecklistItem.objects.create(trip=self.source, title="Buy JR pass", is_completed=True, assigned_to=self.owner_member, due_date=self.start)
        Expense.objects.create(trip=self.source, title="Hotel", amount=Decimal("100"), paid_by=self.owner_member)
        self.url = reverse("trip-duplicate", kwargs={"pk": self.source.id})

    def test_member_duplicates_with_defaults(self):
        from itineraries.models import ItineraryStatus
        self.client.force_authenticate(user=self.owner)
        resp = self.client.post(self.url, {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        new = Trip.objects.get(id=resp.data["id"])
        self.assertNotEqual(new.id, self.source.id)
        self.assertEqual(new.title, "Kyoto (copy)")
        self.assertEqual(new.owner, self.owner)
        self.assertEqual((new.start_date, new.end_date), (self.source.start_date, self.source.end_date))
        self.assertEqual(new.status, TripStatus.PLANNING)
        self.assertFalse(new.is_public)
        self.assertFalse(new.is_joinable)
        self.assertEqual(new.budget, self.source.budget)
        self.assertEqual((new.member_spots, new.duration, new.difficulty), (4, 4, "MODERATE"))
        self.assertEqual((new.description, new.notes), ("Temples", "Bring cash"))
        self.assertEqual(list(new.tags.all()), [self.tag])
        self.assertFalse(new.cover_image)
        # Requester is the only member, as organizer
        members = list(new.trip_members.all())
        self.assertEqual(len(members), 1)
        self.assertEqual((members[0].user, members[0].role, members[0].status), (self.owner, MemberRole.ORGANIZER, MemberStatus.ACCEPTED))
        # Items copied with progress reset
        item = new.itinerary_items.get()
        self.assertEqual((item.name, item.status, item.cost, item.booking_url, item.visit_time),
                         ("Kinkaku-ji", ItineraryStatus.PLANNED, Decimal("50000"), "https://www.shokoku-ji.jp/kinkakuji/", self.visit_time))
        packing = new.packing_items.get()
        self.assertEqual((packing.name, packing.quantity, packing.packed, packing.assigned_to), ("Shoes", 2, False, None))
        check = new.checklist_items.get()
        self.assertEqual((check.title, check.is_completed, check.assigned_to), ("Buy JR pass", False, None))
        self.assertFalse(new.expenses.exists())
        # Source untouched
        self.assertEqual(self.source.itinerary_items.get().status, ItineraryStatus.VISITED)
        # Response is a normal TripSerializer payload
        self.assertEqual(resp.data["title"], "Kyoto (copy)")
        self.assertIn("is_saved", resp.data)
        self.assertEqual(resp.data["user_role"], MemberRole.ORGANIZER)

    def test_title_and_start_date_shift_all_dates(self):
        self.client.force_authenticate(user=self.owner)
        new_start = self.start + timedelta(days=30)
        resp = self.client.post(self.url, {"title": "Kyoto again", "start_date": new_start.isoformat()}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        new = Trip.objects.get(id=resp.data["id"])
        self.assertEqual(new.title, "Kyoto again")
        self.assertEqual(new.start_date, new_start)
        self.assertEqual(new.end_date, new_start + timedelta(days=3))
        self.assertEqual(new.itinerary_items.get().visit_time, self.visit_time + timedelta(days=30))
        self.assertEqual(new.checklist_items.get().due_date, new_start)

    def test_invalid_start_date(self):
        self.client.force_authenticate(user=self.owner)
        resp = self.client.post(self.url, {"start_date": "next week"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Trip.objects.count(), 1)

    def test_non_member_can_duplicate_public_trip(self):
        self.client.force_authenticate(user=self.stranger)
        resp = self.client.post(self.url, {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        new = Trip.objects.get(id=resp.data["id"])
        self.assertEqual(new.owner, self.stranger)
        self.assertEqual(list(new.trip_members.values_list("user", flat=True)), [self.stranger.id])

    def test_non_member_cannot_duplicate_private_trip(self):
        self.source.is_public = False
        self.source.save()
        self.client.force_authenticate(user=self.stranger)
        resp = self.client.post(self.url, {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Trip.objects.count(), 1)

    def test_accepted_member_can_duplicate_private_trip(self):
        self.source.is_public = False
        self.source.save()
        TripMember.objects.create(trip=self.source, user=self.stranger, role=MemberRole.MEMBER, status=MemberStatus.ACCEPTED)
        self.client.force_authenticate(user=self.stranger)
        resp = self.client.post(self.url, {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_anonymous_cannot_duplicate(self):
        resp = self.client.post(self.url, {}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


class TripBookmarkTests(APITestCase):
    """POST/DELETE /api/trips/<id>/bookmark/, is_saved / saves_count, ?saved=true"""

    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(email="bm-owner@example.com", password="testpass123")
        self.user = User.objects.create_user(email="bm-user@example.com", password="testpass123")
        self.public_trip = Trip.objects.create(
            owner=self.owner, title="Public", destination="Bali", is_public=True,
            start_date=date.today() + timedelta(days=5), end_date=date.today() + timedelta(days=7),
        )
        self.private_trip = Trip.objects.create(
            owner=self.owner, title="Private", destination="Bali",
            start_date=date.today() + timedelta(days=5), end_date=date.today() + timedelta(days=7),
        )
        TripMember.objects.create(trip=self.public_trip, user=self.owner, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        TripMember.objects.create(trip=self.private_trip, user=self.owner, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)

    def _url(self, trip):
        return reverse("trip-bookmark", kwargs={"pk": trip.id})

    def test_add_is_idempotent_and_remove(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(self._url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data, {"is_saved": True, "saves_count": 1})
        resp = self.client.post(self._url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data, {"is_saved": True, "saves_count": 1})

        self.client.force_authenticate(user=self.owner)
        resp = self.client.post(self._url(self.public_trip))
        self.assertEqual(resp.data, {"is_saved": True, "saves_count": 2})

        resp = self.client.delete(self._url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data, {"is_saved": False, "saves_count": 1})
        resp = self.client.delete(self._url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data, {"is_saved": False, "saves_count": 1})

    def test_cannot_bookmark_unreadable_trip(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(self._url(self.private_trip))
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(SavedTrip.objects.exists())

    def test_anonymous_cannot_bookmark(self):
        resp = self.client.post(self._url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_trip_serializer_exposes_is_saved_and_saves_count(self):
        SavedTrip.objects.create(user=self.user, trip=self.public_trip)
        SavedTrip.objects.create(user=self.owner, trip=self.public_trip)

        self.client.force_authenticate(user=self.user)
        resp = self.client.get(reverse("trip-detail", kwargs={"pk": self.public_trip.id}))
        self.assertTrue(resp.data["is_saved"])
        self.assertEqual(resp.data["saves_count"], 2)

        resp = self.client.get(reverse("trip-list") + "?is_public=true")
        by_id = {t["id"]: t for t in resp.data}
        self.assertTrue(by_id[str(self.public_trip.id)]["is_saved"])
        self.assertEqual(by_id[str(self.public_trip.id)]["saves_count"], 2)

        self.client.force_authenticate(user=None)
        resp = self.client.get(reverse("trip-detail", kwargs={"pk": self.public_trip.id}))
        self.assertFalse(resp.data["is_saved"])
        self.assertEqual(resp.data["saves_count"], 2)

    def test_list_saved_trips(self):
        other_public = Trip.objects.create(
            owner=self.owner, title="Other", destination="Lombok", is_public=True,
            start_date=date.today() + timedelta(days=5), end_date=date.today() + timedelta(days=7),
        )
        SavedTrip.objects.create(user=self.user, trip=self.public_trip)
        SavedTrip.objects.create(user=self.owner, trip=other_public)
        # A bookmark on a trip the user can no longer read is hidden.
        SavedTrip.objects.create(user=self.user, trip=self.private_trip)

        self.client.force_authenticate(user=self.user)
        resp = self.client.get(reverse("trip-list") + "?saved=true")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual([t["id"] for t in resp.data], [str(self.public_trip.id)])
        self.assertTrue(resp.data[0]["is_saved"])

        # Removing a bookmark on an unreadable trip is still allowed.
        resp = self.client.delete(self._url(self.private_trip))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(SavedTrip.objects.filter(user=self.user, trip=self.private_trip).exists())

    def test_saved_list_empty_for_anonymous(self):
        SavedTrip.objects.create(user=self.user, trip=self.public_trip)
        resp = self.client.get(reverse("trip-list") + "?saved=true")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data, [])


class TripReviewTests(APITestCase):
    """GET/POST /api/trips/<id>/reviews/, DELETE .../reviews/mine/, rating fields on TripSerializer."""

    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(email="rv-owner@example.com", password="x", first_name="Owner")
        self.member = User.objects.create_user(email="rv-member@example.com", password="x", first_name="Member")
        self.visitor = User.objects.create_user(email="rv-visitor@example.com", password="x", first_name="Visitor")
        self.outsider = User.objects.create_user(email="rv-outsider@example.com", password="x")
        dates = {"start_date": date.today() + timedelta(days=5), "end_date": date.today() + timedelta(days=7)}
        self.public_trip = Trip.objects.create(owner=self.owner, title="Public", destination="Bali", is_public=True, **dates)
        self.private_trip = Trip.objects.create(owner=self.owner, title="Private", destination="Bali", **dates)
        for trip in (self.public_trip, self.private_trip):
            TripMember.objects.create(trip=trip, user=self.owner, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        TripMember.objects.create(trip=self.private_trip, user=self.member, status=MemberStatus.ACCEPTED)

    def _url(self, trip):
        return reverse("trip-reviews", kwargs={"pk": trip.id})

    def _mine_url(self, trip):
        return reverse("trip-reviews-mine", kwargs={"pk": trip.id})

    def test_create_then_update_is_an_upsert(self):
        self.client.force_authenticate(user=self.visitor)
        resp = self.client.post(self._url(self.public_trip), {"rating": 4, "comment": "Great"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)
        self.assertEqual(resp.data["rating"], 4)
        self.assertEqual(resp.data["comment"], "Great")
        self.assertEqual(
            set(resp.data["user"]), {"id", "first_name", "last_name", "email", "avatar"},
        )
        review_id = resp.data["id"]

        resp = self.client.post(self._url(self.public_trip), {"rating": 2}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["id"], review_id)
        self.assertEqual(resp.data["rating"], 2)
        self.assertEqual(TripReview.objects.filter(trip=self.public_trip).count(), 1)

    def test_list_newest_first_and_readable_by_anonymous_on_public_trip(self):
        TripReview.objects.create(trip=self.public_trip, user=self.visitor, rating=5)
        TripReview.objects.create(trip=self.public_trip, user=self.outsider, rating=3, comment="ok")
        resp = self.client.get(self._url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual([r["rating"] for r in resp.data], [3, 5])
        self.assertEqual(
            set(resp.data[0]), {"id", "user", "rating", "comment", "created_at", "updated_at"},
        )

    def test_private_trip_reviews_hidden_from_non_members(self):
        self.client.force_authenticate(user=self.outsider)
        self.assertEqual(self.client.get(self._url(self.private_trip)).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self._url(self.private_trip)).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_cannot_review_own_trip(self):
        self.client.force_authenticate(user=self.owner)
        resp = self.client.post(self._url(self.public_trip), {"rating": 5}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(TripReview.objects.exists())

    def test_private_trip_member_can_review_but_non_member_cannot(self):
        self.client.force_authenticate(user=self.outsider)
        resp = self.client.post(self._url(self.private_trip), {"rating": 5}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.member)
        resp = self.client.post(self._url(self.private_trip), {"rating": 5}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_anonymous_cannot_review(self):
        resp = self.client.post(self._url(self.public_trip), {"rating": 5}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_rating_and_comment_validation(self):
        self.client.force_authenticate(user=self.visitor)
        for payload in ({"rating": 0}, {"rating": 6}, {"rating": "abc"}, {}, {"rating": 3, "comment": "x" * 1001}):
            resp = self.client.post(self._url(self.public_trip), payload, format="json")
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, payload)
        self.assertFalse(TripReview.objects.exists())

    def test_delete_mine(self):
        TripReview.objects.create(trip=self.public_trip, user=self.visitor, rating=5)
        TripReview.objects.create(trip=self.public_trip, user=self.outsider, rating=1)
        self.client.force_authenticate(user=self.visitor)
        resp = self.client.delete(self._mine_url(self.public_trip))
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(list(TripReview.objects.values_list("user_id", flat=True)), [self.outsider.id])
        # Idempotent.
        self.assertEqual(self.client.delete(self._mine_url(self.public_trip)).status_code, status.HTTP_204_NO_CONTENT)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.delete(self._mine_url(self.public_trip)).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_trip_serializer_rating_fields(self):
        detail = reverse("trip-detail", kwargs={"pk": self.public_trip.id})
        self.client.force_authenticate(user=self.visitor)
        resp = self.client.get(detail)
        self.assertIsNone(resp.data["rating_avg"])
        self.assertEqual(resp.data["reviews_count"], 0)
        self.assertIsNone(resp.data["my_review"])

        TripReview.objects.create(trip=self.public_trip, user=self.visitor, rating=5, comment="Loved it")
        TripReview.objects.create(trip=self.public_trip, user=self.outsider, rating=4)
        TripReview.objects.create(trip=self.public_trip, user=self.member, rating=4)

        resp = self.client.get(detail)
        self.assertEqual(resp.data["rating_avg"], 4.3)
        self.assertEqual(resp.data["reviews_count"], 3)
        self.assertEqual(resp.data["my_review"], {"rating": 5, "comment": "Loved it"})

        resp = self.client.get(reverse("trip-list") + "?is_public=true")
        by_id = {t["id"]: t for t in resp.data}
        listed = by_id[str(self.public_trip.id)]
        self.assertEqual((listed["rating_avg"], listed["reviews_count"]), (4.3, 3))
        self.assertEqual(listed["my_review"], {"rating": 5, "comment": "Loved it"})

        self.client.force_authenticate(user=None)
        resp = self.client.get(detail)
        self.assertEqual((resp.data["rating_avg"], resp.data["reviews_count"]), (4.3, 3))
        self.assertIsNone(resp.data["my_review"])

        # Owner's list of own trips (joins trip_members) still counts each review once.
        self.client.force_authenticate(user=self.owner)
        resp = self.client.get(reverse("trip-list"))
        by_id = {t["id"]: t for t in resp.data}
        self.assertEqual(by_id[str(self.public_trip.id)]["reviews_count"], 3)
        self.assertEqual(by_id[str(self.private_trip.id)]["reviews_count"], 0)
        self.assertIsNone(by_id[str(self.private_trip.id)]["rating_avg"])


# ---------------------------------------------------------------------------
# Access control on the trip hub. Every other domain trusts these checks.
# ---------------------------------------------------------------------------

from unittest.mock import patch

from backend.scenarios import TripRolesMixin


class TripAccessMatrixTests(TripRolesMixin, APITestCase):
    """Who can read, list, edit and delete a private trip."""

    def detail_url(self, trip=None):
        return reverse("trip-detail", kwargs={"pk": (trip or self.trip).id})

    def test_private_trip_readable_only_by_owner_and_accepted_members(self):
        self.assert_read_access(self.detail_url(), allowed={"owner", "co_organizer", "member"})

    def test_public_trip_readable_by_everyone(self):
        self.trip.is_public = True
        self.trip.save()
        self.assert_read_access(self.detail_url(), allowed=set(self.users))

    def test_deleted_trip_is_not_readable_even_by_its_owner(self):
        self.trip.status = TripStatus.DELETED
        self.trip.is_public = True
        self.trip.save()
        self.assert_read_access(self.detail_url(), allowed=set())

    def test_list_only_shows_trips_the_user_can_read(self):
        other = Trip.objects.create(
            owner=self.stranger, title="Stranger Private", destination="X",
            start_date=date.today() + timedelta(days=3), end_date=date.today() + timedelta(days=4),
        )
        public = Trip.objects.create(
            owner=self.stranger, title="Stranger Public", destination="X", is_public=True,
            start_date=date.today() + timedelta(days=3), end_date=date.today() + timedelta(days=4),
        )

        def listed(user):
            self.as_user(user)
            return {row["id"] for row in self.client.get(reverse("trip-list")).data}

        self.assertEqual(listed(self.member), {str(self.trip.id)})
        self.assertNotIn(str(self.trip.id), listed(self.pending))
        self.assertEqual(listed(self.stranger), {str(other.id), str(public.id)})
        self.assertEqual(listed(None), {str(public.id)})

    def test_create_requires_auth_and_makes_the_creator_accepted_organizer(self):
        data = {
            "title": "New Trip", "destination": "Lombok",
            "start_date": (date.today() + timedelta(days=5)).isoformat(),
            "end_date": (date.today() + timedelta(days=7)).isoformat(),
        }
        self.assertDenied(self.client.post(reverse("trip-list"), data, format="json"))

        self.as_user(self.stranger)
        response = self.client.post(reverse("trip-list"), {**data, "owner": str(self.owner.id)}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        trip = Trip.objects.get(id=response.data["id"])
        self.assertEqual(trip.owner, self.stranger)
        membership = trip.trip_members.get(user=self.stranger)
        self.assertEqual((membership.role, membership.status), (MemberRole.ORGANIZER, MemberStatus.ACCEPTED))

    def test_create_rejects_past_or_inverted_dates(self):
        self.as_user(self.stranger)
        for start, end in ((-2, 3), (5, 5), (6, 4)):
            with self.subTest(start=start, end=end):
                response = self.client.post(reverse("trip-list"), {
                    "title": "Bad", "destination": "X",
                    "start_date": (date.today() + timedelta(days=start)).isoformat(),
                    "end_date": (date.today() + timedelta(days=end)).isoformat(),
                }, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_owner_and_organizers_can_edit(self):
        for role, allowed in (("owner", True), ("co_organizer", True), ("member", False),
                              ("pending", False), ("stranger", False), ("anonymous", False)):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                response = self.client.patch(self.detail_url(), {"title": f"By {role}"}, format="json")
                self.trip.refresh_from_db()
                if allowed:
                    self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
                    self.assertEqual(self.trip.title, f"By {role}")
                else:
                    self.assertDenied(response)
                    self.assertNotEqual(self.trip.title, f"By {role}")

    def test_edit_cannot_transfer_ownership(self):
        self.as_user(self.co_organizer)
        self.client.patch(self.detail_url(), {"owner": str(self.co_organizer.id)}, format="json")
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.owner, self.owner)

    def test_member_spots_cannot_drop_below_accepted_members(self):
        self.as_user(self.owner)
        response = self.client.patch(self.detail_url(), {"member_spots": 2}, format="json")  # 3 accepted
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_owner_can_delete_and_delete_is_soft(self):
        for role in ("co_organizer", "member", "stranger", "anonymous"):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                self.assertDenied(self.client.delete(self.detail_url()))
        self.trip.refresh_from_db()
        self.assertNotEqual(self.trip.status, TripStatus.DELETED)

        self.as_user(self.owner)
        response = self.client.delete(self.detail_url())
        self.assertIn(response.status_code, (status.HTTP_200_OK, status.HTTP_204_NO_CONTENT))
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.status, TripStatus.DELETED)
        self.assertTrue(Trip.objects.filter(id=self.trip.id).exists())


@patch("trips.views.send_templated_email")
class TripMemberAccessTests(TripRolesMixin, APITestCase):
    """/api/trips/<id>/members/items/: membership is what grants access to everything else."""

    def list_url(self, trip=None):
        return reverse("trip-member-list", kwargs={"trip_id": (trip or self.trip).id})

    def detail_url(self, membership):
        return reverse("trip-member-detail", kwargs={"trip_id": membership.trip_id, "pk": membership.id})

    def test_member_list_hidden_from_non_members(self, send_email):
        # Rows include emergency contacts and dietary needs.
        self.assert_read_access(self.list_url(), allowed={"owner", "co_organizer", "member"})

    def test_public_trip_members_listed_for_signed_in_users_only(self, send_email):
        # v2's Travelers tab on a public trip loads this list for any visitor.
        self.trip.is_public = True
        self.trip.save()
        self.assert_read_access(self.list_url(), allowed=set(self.users) - {"anonymous"})

    def test_stranger_cannot_add_themselves_to_a_public_trip_either(self, send_email):
        self.trip.is_public = True
        self.trip.save()
        self.as_user(self.stranger)
        response = self.client.post(self.list_url(), {
            "user_id": str(self.stranger.id), "status": MemberStatus.ACCEPTED,
        }, format="json")
        self.assertDenied(response)
        self.assertFalse(self.trip.trip_members.filter(user=self.stranger).exists())

    def test_missing_trip_is_404(self, send_email):
        self.as_user(self.owner)
        url = reverse("trip-member-list", kwargs={"trip_id": "00000000-0000-0000-0000-000000000000"})
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_stranger_cannot_add_themselves_to_a_private_trip(self, send_email):
        self.as_user(self.stranger)
        response = self.client.post(self.list_url(), {
            "user_id": str(self.stranger.id), "role": MemberRole.ORGANIZER, "status": MemberStatus.ACCEPTED,
        }, format="json")

        self.assertDenied(response)
        self.assertFalse(self.trip.trip_members.filter(user=self.stranger).exists())

    def test_only_owner_and_organizer_can_add_members(self, send_email):
        for role in ("member", "pending", "co_organizer"):
            with self.subTest(role=role):
                newcomer = self.make_user(f"newcomer-{role}")
                self.as_user(self.users[role])
                response = self.client.post(self.list_url(), {"user_id": str(newcomer.id)}, format="json")
                self.assertDenied(response)
                self.assertFalse(self.trip.trip_members.filter(user=newcomer).exists())

    def test_owner_adds_existing_user_auto_accepted_and_notified(self, send_email):
        newcomer = self.make_user("newcomer")
        self.as_user(self.owner)

        response = self.client.post(self.list_url(), {"user_id": str(newcomer.id)}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.trip.trip_members.get(user=newcomer).status, MemberStatus.ACCEPTED)
        self.assertEqual(send_email.call_args.kwargs["template_name"], "trip_membership_added")
        self.assertEqual(send_email.call_args.kwargs["recipient_email"], "newcomer@example.com")

    def test_inviting_unknown_email_creates_passwordless_user_with_set_password_link(self, send_email):
        self.as_user(self.owner)

        response = self.client.post(self.list_url(), {"email": "invitee@example.com", "first_name": "Inv"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        invitee = User.objects.get(email="invitee@example.com")
        self.assertFalse(invitee.has_usable_password())
        kwargs = send_email.call_args.kwargs
        self.assertEqual(kwargs["template_name"], "trip_membership_added_new_user")
        self.assertIn(f"/set-password/{invitee.id}/", kwargs["context"]["set_password_url"])

    def test_cannot_add_the_same_user_twice(self, send_email):
        self.as_user(self.owner)
        response = self.client.post(self.list_url(), {"user_id": str(self.member.id)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_owner_accepts_a_join_request_and_the_user_is_emailed(self, send_email):
        self.as_user(self.owner)

        response = self.client.patch(self.detail_url(self.pending_membership), {"status": MemberStatus.ACCEPTED}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.pending_membership.refresh_from_db()
        self.assertEqual(self.pending_membership.status, MemberStatus.ACCEPTED)
        self.assertEqual(send_email.call_args.kwargs["template_name"], "trip_membership_accepted")

    def test_regular_members_cannot_change_other_memberships(self, send_email):
        for role in ("member", "co_organizer", "stranger"):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                response = self.client.patch(
                    self.detail_url(self.pending_membership), {"status": MemberStatus.ACCEPTED}, format="json"
                )
                self.assertDenied(response)
        self.pending_membership.refresh_from_db()
        self.assertEqual(self.pending_membership.status, MemberStatus.PENDING)

    def test_nobody_can_promote_themselves(self, send_email):
        self.as_user(self.member)
        response = self.client.patch(self.detail_url(self.member_membership), {"role": MemberRole.ORGANIZER}, format="json")
        self.assertIn(response.status_code, (status.HTTP_400_BAD_REQUEST, *DENIED_STATUSES))
        self.member_membership.refresh_from_db()
        self.assertEqual(self.member_membership.role, MemberRole.MEMBER)

    def test_owner_membership_cannot_be_changed_or_removed(self, send_email):
        organizer = self.make_user("organizer")
        self.add_member(organizer, MemberRole.ORGANIZER)
        for user in (self.owner, organizer):
            with self.subTest(user=user.email):
                self.as_user(user)
                self.assertDenied(self.client.delete(self.detail_url(self.owner_membership)))
                response = self.client.patch(
                    self.detail_url(self.owner_membership), {"status": MemberStatus.BLOCKED}, format="json"
                )
                self.assertIn(response.status_code, (status.HTTP_400_BAD_REQUEST, *DENIED_STATUSES))
        self.owner_membership.refresh_from_db()
        self.assertEqual(self.owner_membership.status, MemberStatus.ACCEPTED)

    def test_blocked_member_loses_access_to_the_trip(self, send_email):
        self.as_user(self.owner)
        self.client.patch(self.detail_url(self.member_membership), {"status": MemberStatus.BLOCKED}, format="json")

        self.as_user(self.member)
        self.assertDenied(self.client.get(reverse("trip-detail", kwargs={"pk": self.trip.id})))
        self.assertEqual(send_email.call_args.kwargs["template_name"], "trip_membership_blocked")


DENIED_STATUSES = (401, 403, 404)


@patch("trips.views.send_templated_email")
class JoinTripTests(TripRolesMixin, APITestCase):
    """POST /api/trips/<id>/join/ files a PENDING request and emails the owner."""

    trip_is_public = True

    def url(self, trip=None):
        return reverse("join-trip", kwargs={"trip_id": (trip or self.trip).id})

    def test_anonymous_cannot_join(self, send_email):
        self.assertDenied(self.client.post(self.url()))

    def test_join_creates_pending_request_and_emails_the_owner(self, send_email):
        self.as_user(self.stranger)

        response = self.client.post(self.url())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        membership = self.trip.trip_members.get(user=self.stranger)
        self.assertEqual((membership.status, membership.role), (MemberStatus.PENDING, MemberRole.MEMBER))
        self.assertEqual(send_email.call_args.kwargs["recipient_email"], self.owner.email)
        self.assertEqual(send_email.call_args.kwargs["template_name"], "join_trip_request")

    def test_pending_request_grants_no_access(self, send_email):
        self.trip.is_public = False
        self.trip.save()
        self.as_user(self.stranger)
        self.client.post(self.url())
        self.assertDenied(self.client.get(reverse("trip-detail", kwargs={"pk": self.trip.id})))

    def test_cannot_join_twice_or_rejoin_after_being_blocked(self, send_email):
        self.pending_membership.status = MemberStatus.BLOCKED
        self.pending_membership.save()
        for role in ("member", "pending"):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                self.assertEqual(self.client.post(self.url()).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.trip.trip_members.get(user=self.pending).status, MemberStatus.BLOCKED)

    def test_cannot_join_a_full_trip(self, send_email):
        self.trip.member_spots = 3  # owner + co_organizer + member are accepted
        self.trip.save()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(self.url()).status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_join_a_closed_or_missing_trip(self, send_email):
        self.trip.is_joinable = False
        self.trip.save()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(self.url()).status_code, status.HTTP_404_NOT_FOUND)
        missing = reverse("join-trip", kwargs={"trip_id": "00000000-0000-0000-0000-000000000000"})
        self.assertEqual(self.client.post(missing).status_code, status.HTTP_404_NOT_FOUND)
        send_email.assert_not_called()


class TripStatisticsAccessTests(TripRolesMixin, APITestCase):
    """Per-trip statistics and summaries leak trip contents; they follow the trip's read rules."""

    def test_member_statistics_follow_trip_read_rules(self):
        url = reverse("trip-member-statistics", kwargs={"trip_id": self.trip.id})
        self.assert_read_access(url, allowed={"owner", "co_organizer", "member"})

    def test_itinerary_summary_follows_trip_read_rules(self):
        url = reverse("trip-itinerary-summary", kwargs={"trip_id": self.trip.id})
        self.assert_read_access(url, allowed={"owner", "co_organizer", "member"})

    def test_itinerary_summary_of_missing_trip_is_404(self):
        self.as_user(self.owner)
        url = reverse("trip-itinerary-summary", kwargs={"trip_id": "00000000-0000-0000-0000-000000000000"})
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_domain_statistics_follow_trip_read_rules(self):
        for name in ("expense-statistics", "checklist-statistics", "packing-statistics", "itinerary-statistics"):
            with self.subTest(endpoint=name):
                url = reverse(name, kwargs={"trip_id": self.trip.id})
                self.assert_read_access(url, allowed={"owner", "co_organizer", "member"})
