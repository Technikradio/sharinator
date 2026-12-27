from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from sharinator.equipment.models import Item
from sharinator.shares.models import Lending


class ItemDetailViewTestCase(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(username="owner")
        self.borrower = User.objects.create_user(username="borrower")
        self.other_item = Item.objects.create(name="Tripod", owner=self.owner)
        self.item = Item.objects.create(name="Camera", owner=self.owner)
        self.url = reverse("show_equipment_detail", args=[self.item.pk])
        self.client.force_login(self.owner)
        # Lending.save() only accepts new bookings in the future.
        self.today = date.today() + timedelta(days=30)

    def lend(self, item, offset):
        start = self.today + timedelta(days=offset)
        return Lending.objects.create(
            item_to_lend=item, lending_user=self.borrower,
            start_of_lending=start, end_of_lending=start + timedelta(days=1))

    def get_detail(self):
        with patch("sharinator.equipment.equipment_views.datetime") as clock:
            clock.date.today.return_value = self.today
            return self.client.get(self.url)

    def test_fetches_requested_item_and_its_upcoming_lendings_in_order(self):
        later = self.lend(self.item, 4)
        starts_today = self.lend(self.item, 0)
        self.lend(self.other_item, 2)

        response = self.get_detail()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["item"], self.item)
        self.assertEqual(list(response.context["upcomming_lendings"]), [starts_today, later])
        self.assertEqual(list(response.context["past_lendings"]), [])

    def test_fetches_only_the_ten_most_recent_completed_lendings(self):
        history = [self.lend(self.item, offset) for offset in range(-23, -1, 2)]
        self.lend(self.item, -1)  # Ends today, so it is still in progress.
        self.lend(self.other_item, -2)

        response = self.get_detail()

        self.assertEqual(list(response.context["past_lendings"]), list(reversed(history))[:10])
        self.assertEqual(list(response.context["upcomming_lendings"]), [])

    def test_missing_item_returns_404(self):
        self.item.delete()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_unrelated_user_gets_403(self):
        self.client.force_login(self.borrower)
        self.assertEqual(self.client.get(self.url).status_code, 403)
