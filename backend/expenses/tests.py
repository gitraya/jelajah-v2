from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from datetime import date, timedelta
from decimal import Decimal
from django.urls import reverse

from .models import Expense, ExpenseCategory, ExpenseSplit
from trips.models import Trip, TripMember, MemberRole, MemberStatus

User = get_user_model()


class ExpenseModelTests(TestCase):
    """Model tests for Expense and ExpenseSplit"""

    def setUp(self):
        self.user = User.objects.create_user(email="expuser@example.com", password="testpass123")
        self.trip = Trip.objects.create(
            owner=self.user,
            title="Expense Trip",
            destination="X",
            start_date=date.today() + timedelta(days=5),
            end_date=date.today() + timedelta(days=8),
        )
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.category = ExpenseCategory.objects.create(name="Food")

    def test_create_expense_and_split(self):
        expense = Expense.objects.create(trip=self.trip, title="Dinner", amount=Decimal("1500000.00"), paid_by=self.member, category=self.category)
        split = ExpenseSplit.objects.create(expense=expense, member=self.member, amount=Decimal("1500000.00"))
        self.assertEqual(expense.splits.count(), 1)
        self.assertIn(split, expense.splits.all())


class ExpenseAPITests(APITestCase):
    """API tests for expenses"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(email="api_exp@example.com", password="testpass123")
        self.trip = Trip.objects.create(
            owner=self.user,
            title="API Expense Trip",
            destination="Y",
            start_date=date.today() + timedelta(days=6),
            end_date=date.today() + timedelta(days=9),
            budget=Decimal("15000000.00"),
        )
        self.member = TripMember.objects.create(trip=self.trip, user=self.user, role=MemberRole.ORGANIZER, status=MemberStatus.ACCEPTED)
        self.category = ExpenseCategory.objects.create(name="Places to Stay")
        self.client.force_authenticate(user=self.user)

    def test_create_expense_with_splits(self):
        data = {
            "title": "Hotel",
            "amount": "3000000.00",
            "paid_by_id": str(self.member.id),
            "category_id": str(self.category.id),
            "splits": [
                {"member_id": str(self.member.id), "amount": "3000000.00", "paid": True}
            ]
        }
        resp = self.client.post(reverse("expense-item-list", kwargs={"trip_id": self.trip.id}), data, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Expense.objects.count(), 1)
        self.assertEqual(Expense.objects.get().splits.count(), 1)

    def test_list_expenses_and_statistics(self):
        Expense.objects.create(trip=self.trip, title="E1", amount=Decimal("750000.00"), paid_by=self.member, category=self.category)
        Expense.objects.create(trip=self.trip, title="E2", amount=Decimal("2250000.00"), paid_by=self.member, category=self.category)
        resp = self.client.get(reverse("expense-item-list", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 2)

        resp = self.client.get(reverse("expense-statistics", kwargs={"trip_id": self.trip.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("trip_budget", resp.data)
        self.assertIn("amount_spent", resp.data)

    def test_update_expense_reuses_existing_splits(self):
        """A split's id is read-only, so update() has to reconcile on member.

        Matching on id instead recreated every split and violated the unique
        (expense, member) constraint, making any edit a 500.
        """
        other_user = User.objects.create_user(email="api_exp2@example.com", password="testpass123")
        other_member = TripMember.objects.create(
            trip=self.trip, user=other_user, role=MemberRole.MEMBER, status=MemberStatus.ACCEPTED
        )
        url = reverse("expense-item-list", kwargs={"trip_id": self.trip.id})
        create = self.client.post(url, {
            "title": "Dinner",
            "amount": "300000.00",
            "paid_by_id": str(self.member.id),
            "category_id": str(self.category.id),
            "splits": [
                {"member_id": str(self.member.id), "amount": "150000.00", "paid": True},
                {"member_id": str(other_member.id), "amount": "150000.00", "paid": False},
            ],
        }, format="json")
        self.assertEqual(create.status_code, status.HTTP_201_CREATED)
        expense_id = create.data["id"]
        detail = reverse("expense-item-detail", kwargs={"trip_id": self.trip.id, "pk": expense_id})

        # Same members, different amounts: must update in place, not recreate.
        resp = self.client.put(detail, {
            "title": "Dinner (updated)",
            "amount": "300000.01",
            "paid_by_id": str(self.member.id),
            "category_id": str(self.category.id),
            "splits": [
                {"member_id": str(self.member.id), "amount": "200000.01", "paid": True},
                {"member_id": str(other_member.id), "amount": "100000.00", "paid": False},
            ],
        }, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        expense = Expense.objects.get(id=expense_id)
        self.assertEqual(expense.splits.count(), 2)
        self.assertEqual(
            expense.splits.get(member=self.member).amount, Decimal("200000.01")
        )

        # Dropping a member removes only that split.
        resp = self.client.put(detail, {
            "title": "Dinner (solo)",
            "amount": "300000.01",
            "paid_by_id": str(self.member.id),
            "category_id": str(self.category.id),
            "splits": [
                {"member_id": str(self.member.id), "amount": "300000.01", "paid": True},
            ],
        }, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        expense.refresh_from_db()
        self.assertEqual(expense.splits.count(), 1)
        self.assertEqual(expense.splits.get().member, self.member)


from backend.scenarios import TripRolesMixin
from trips.services import create_trip_for_owner


class ExpenseAccessAndSplitTests(TripRolesMixin, APITestCase):
    """Expenses carry money; reads need membership, writes need an organizer role,
    and splits must always add up to the expense."""

    def setUp(self):
        super().setUp()
        self.category, _ = ExpenseCategory.objects.get_or_create(name="Roles Test Category")
        self.expense = Expense.objects.create(
            trip=self.trip, title="Dinner", amount=Decimal("300000.00"),
            paid_by=self.owner_membership, category=self.category,
        )
        ExpenseSplit.objects.create(expense=self.expense, member=self.owner_membership, amount=Decimal("300000.00"), paid=True)

    def list_url(self, trip=None):
        return reverse("expense-item-list", kwargs={"trip_id": (trip or self.trip).id})

    def detail_url(self, expense=None, trip=None):
        return reverse("expense-item-detail", kwargs={"trip_id": (trip or self.trip).id, "pk": (expense or self.expense).id})

    def payload(self, amount="200000.00", splits=None, paid_by=None):
        paid_by = paid_by or self.owner_membership
        return {
            "title": "Taxi",
            "amount": amount,
            "paid_by_id": str(paid_by.id),
            "category_id": str(self.category.id),
            "splits": splits if splits is not None else [
                {"member_id": str(paid_by.id), "amount": "100000.00", "paid": True},
                {"member_id": str(self.member_membership.id), "amount": "100000.00", "paid": False},
            ],
        }

    def test_read_requires_accepted_membership(self):
        self.assert_read_access(self.list_url(), allowed={"owner", "co_organizer", "member"})
        self.assert_read_access(self.detail_url(), allowed={"owner", "co_organizer", "member"})

    def test_public_trip_does_not_expose_expenses(self):
        self.trip.is_public = True
        self.trip.save()
        self.assert_read_access(self.list_url(), allowed={"owner", "co_organizer", "member"})

    def test_only_owner_and_organizers_can_create(self):
        for role, allowed in (("owner", True), ("co_organizer", True), ("member", False),
                              ("pending", False), ("stranger", False), ("anonymous", False)):
            with self.subTest(role=role):
                self.as_user(self.users[role])
                response = self.client.post(self.list_url(), self.payload(), format="json")
                if allowed:
                    self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                else:
                    self.assertDenied(response)
        self.assertEqual(Expense.objects.filter(trip=self.trip, title="Taxi").count(), 2)

    def test_regular_member_cannot_edit_or_delete(self):
        self.as_user(self.member)
        self.assertDenied(self.client.patch(self.detail_url(), {"title": "Changed"}, format="json"))
        self.assertDenied(self.client.delete(self.detail_url()))
        self.expense.refresh_from_db()
        self.assertEqual(self.expense.title, "Dinner")

    def test_split_total_must_equal_amount_and_nothing_is_saved_otherwise(self):
        self.as_user(self.owner)
        response = self.client.post(self.list_url(), self.payload(amount="250000.00"), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Expense.objects.filter(title="Taxi").exists())
        self.assertEqual(ExpenseSplit.objects.count(), 1)

    def test_payer_must_be_in_the_splits_and_marked_paid(self):
        self.as_user(self.owner)
        for name, splits in (
            ("payer missing", [{"member_id": str(self.member_membership.id), "amount": "200000.00", "paid": False}]),
            ("payer unpaid", [{"member_id": str(self.owner_membership.id), "amount": "200000.00", "paid": False}]),
            ("no splits", []),
            ("duplicate member", [
                {"member_id": str(self.owner_membership.id), "amount": "100000.00", "paid": True},
                {"member_id": str(self.owner_membership.id), "amount": "100000.00", "paid": True},
            ]),
        ):
            with self.subTest(name):
                response = self.client.post(self.list_url(), self.payload(splits=splits), format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertFalse(Expense.objects.filter(title="Taxi").exists())

    def test_payer_and_split_members_must_be_accepted_members_of_this_trip(self):
        other_trip = Trip.objects.create(
            owner=self.stranger, title="Other", destination="X",
            start_date=date.today() + timedelta(days=3), end_date=date.today() + timedelta(days=4),
        )
        outsider = self.add_member(self.stranger, MemberRole.ORGANIZER, trip=other_trip)
        self.as_user(self.owner)

        cases = {
            "pending payer": self.payload(paid_by=self.pending_membership, splits=[
                {"member_id": str(self.pending_membership.id), "amount": "200000.00", "paid": True}]),
            "payer from another trip": self.payload(paid_by=outsider, splits=[
                {"member_id": str(outsider.id), "amount": "200000.00", "paid": True}]),
            "split member from another trip": self.payload(splits=[
                {"member_id": str(self.owner_membership.id), "amount": "100000.00", "paid": True},
                {"member_id": str(outsider.id), "amount": "100000.00", "paid": False}]),
        }
        for name, data in cases.items():
            with self.subTest(name):
                response = self.client.post(self.list_url(), data, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertFalse(Expense.objects.filter(title="Taxi").exists())

    def test_expense_cannot_be_reached_through_another_trips_url(self):
        other_trip = create_trip_for_owner(
            self.stranger, title="Other", destination="X",
            start_date=date.today() + timedelta(days=3), end_date=date.today() + timedelta(days=4),
        )
        self.as_user(self.stranger)  # organizer of other_trip, outsider of self.trip
        url = self.detail_url(trip=other_trip)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Expense.objects.filter(id=self.expense.id).exists())

    def test_update_reconciles_splits(self):
        self.as_user(self.owner)
        response = self.client.put(self.detail_url(), {**self.payload(amount="300000.00", splits=[
            {"member_id": str(self.owner_membership.id), "amount": "150000.00", "paid": True},
            {"member_id": str(self.member_membership.id), "amount": "150000.00", "paid": False},
        ]), "title": "Dinner"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        splits = {s.member_id: s.amount for s in self.expense.splits.all()}
        self.assertEqual(splits, {
            self.owner_membership.id: Decimal("150000.00"),
            self.member_membership.id: Decimal("150000.00"),
        })

    def test_statistics_report_budget_and_spend(self):
        self.trip.budget = Decimal("1000000.00")
        self.trip.save()
        self.as_user(self.member)

        response = self.client.get(reverse("expense-statistics", kwargs={"trip_id": self.trip.id}))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(str(response.data["amount_spent"])), Decimal("300000.00"))
        self.assertEqual(Decimal(str(response.data["trip_budget"])), Decimal("1000000.00"))

