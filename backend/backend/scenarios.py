"""Shared fixtures for the API tests: one trip with a user in every role.

Not a test module itself (the name doesn't match Django's `test*.py`); test
classes mix `TripRolesMixin` in before `APITestCase`.
"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from trips.models import MemberRole, MemberStatus, TripMember
from trips.services import create_trip_for_owner

User = get_user_model()

PASSWORD = "Test12#$pw"

# The statuses a denied request may come back with: 401 for anonymous, 403 for
# a signed-in user without rights, 404 where the queryset hides the object.
DENIED = (401, 403, 404)


class TripRolesMixin:
    """`setUp` builds a trip and one user per relationship to it.

    - owner          accepted ORGANIZER (added by `create_trip_for_owner`)
    - co_organizer   accepted CO_ORGANIZER
    - member         accepted MEMBER
    - pending        PENDING MEMBER (asked to join, not accepted)
    - stranger       signed in, no membership
    - anonymous      not signed in (`None`)

    Set `trip_is_public = True` on the test class for a public trip.
    """

    trip_is_public = False

    def setUp(self):
        super().setUp()
        cache.clear()  # throttle history lives in the cache
        self.client = APIClient()

        self.owner = self.make_user("owner")
        self.co_organizer = self.make_user("coorganizer")
        self.member = self.make_user("member")
        self.pending = self.make_user("pending")
        self.stranger = self.make_user("stranger")

        today = date.today()
        self.trip = create_trip_for_owner(
            self.owner,
            title="Roles Trip",
            destination="Bali",
            start_date=today + timedelta(days=10),
            end_date=today + timedelta(days=14),
            is_public=self.trip_is_public,
            member_spots=10,
        )
        self.owner_membership = self.trip.trip_members.get(user=self.owner)
        self.co_membership = self.add_member(self.co_organizer, MemberRole.CO_ORGANIZER)
        self.member_membership = self.add_member(self.member, MemberRole.MEMBER)
        self.pending_membership = self.add_member(self.pending, MemberRole.MEMBER, MemberStatus.PENDING)

        self.users = {
            "owner": self.owner,
            "co_organizer": self.co_organizer,
            "member": self.member,
            "pending": self.pending,
            "stranger": self.stranger,
            "anonymous": None,
        }

    @staticmethod
    def make_user(name, **fields):
        return User.objects.create_user(
            email=f"{name}@example.com", password=PASSWORD, first_name=name.title(), **fields
        )

    def add_member(self, user, role=MemberRole.MEMBER, status=MemberStatus.ACCEPTED, trip=None):
        return TripMember.objects.create(trip=trip or self.trip, user=user, role=role, status=status)

    def as_user(self, user):
        """Make the next requests as `user`; `None` signs out."""
        self.client.force_authenticate(user=user)

    def assertDenied(self, response, msg=None):
        self.assertIn(response.status_code, DENIED, msg or getattr(response, "data", None))

    def assert_read_access(self, url, allowed):
        """GET `url` as every role: names in `allowed` get 200, the rest are denied."""
        for role, user in self.users.items():
            with self.subTest(role=role):
                self.as_user(user)
                response = self.client.get(url)
                if role in allowed:
                    self.assertEqual(response.status_code, 200, response.data)
                else:
                    self.assertDenied(response)
        self.as_user(None)
