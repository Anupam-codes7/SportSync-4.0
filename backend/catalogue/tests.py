import json
import secrets
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Sport


class CatalogueTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("import_editorial_sports", verbosity=0)
        Sport.objects.filter(slug="badminton").update(is_published=False)

    def test_search_sort_and_filter_only_published_sports(self):
        catalogue = reverse("sports-list")
        response = self.client.get(catalogue, {"sort": "-name"})
        sports = response.json()["sports"]
        self.assertEqual(len(sports), 23)
        self.assertEqual([item["name"] for item in sports], sorted((item["name"] for item in sports), reverse=True))
        self.assertNotIn("badminton", [item["slug"] for item in sports])
        self.assertIn("Racquet sports", response.json()["categories"])
        response = self.client.get(catalogue, {"q": "rhythm", "category": "Aquatics"})
        self.assertEqual([item["slug"] for item in response.json()["sports"]], ["swimming"])
        self.assertEqual(self.client.get(reverse("sports-detail", args=["badminton"])).status_code, 404)
        self.assertEqual(self.client.post(catalogue).status_code, 405)

    def test_expansion_is_repeatable_and_keeps_public_feature_and_editorial_decisions(self):
        original = dict(Sport.objects.values_list("slug", "pk"))
        self.assertEqual(len(original), 24)
        output = StringIO()
        call_command("import_editorial_sports", stdout=output)
        self.assertIn("Imported 0", output.getvalue())
        self.assertEqual(dict(Sport.objects.values_list("slug", "pk")), original)
        self.assertFalse(Sport.objects.get(slug="badminton").is_published)
        Sport.objects.filter(slug="badminton").update(is_published=True)
        catalogue = reverse("sports-list")
        featured = self.client.get(catalogue, {"featured": 1}).json()["sports"]
        self.assertEqual([sport["slug"] for sport in featured], ["athletics", "football", "badminton", "swimming"])
        self.assertEqual(len(self.client.get(catalogue).json()["categories"]), 7)
        for slug in original:
            with self.subTest(slug=slug):
                self.assertEqual(self.client.get(reverse("sports-detail", args=[slug])).json()["slug"], slug)
        team = self.client.get(catalogue, {"category": "Team sports", "q": "cricket"}).json()["sports"]
        self.assertEqual([sport["slug"] for sport in team], ["cricket"])

    def test_authenticated_admin_edit_is_visible_in_public_catalogue(self):
        password = secrets.token_urlsafe(24)
        user = get_user_model().objects.create_superuser(
            "editor@example.com", password=password, email_verified_at=timezone.now(),
        )
        sport = Sport.objects.get(slug="football")
        admin_url = reverse("admin:catalogue_sport_change", args=[sport.pk])
        self.assertEqual(self.client.get(admin_url).status_code, 302)
        self.assertTrue(self.client.login(email=user.email, password=password))
        response = self.client.post(admin_url, {
            "slug": sport.slug,
            "name": sport.name,
            "category": sport.category,
            "setting": sport.setting,
            "format": sport.format,
            "image": sport.image,
            "image_alt": sport.image_alt,
            "line": sport.line,
            "summary": "Updated and published by a catalogue editor.",
            "description": sport.description,
            "equipment": json.dumps(sport.equipment),
            "featured_order": sport.featured_order,
            "is_published": "on",
            "_save": "Save",
        })
        self.assertEqual(response.status_code, 302)
        self.client.logout()
        response = self.client.get(reverse("sports-detail", args=[sport.slug]))
        self.assertEqual(response.json()["summary"], "Updated and published by a catalogue editor.")
