import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogue.models import Sport


class Command(BaseCommand):
    help = "Import published editorial sports without overwriting staff changes."

    @transaction.atomic
    def handle(self, *args, **options):
        source = settings.ROOT_DIR / "frontend" / "src" / "catalogue"
        entries = [
            entry for filename in ("editorial.json", "editorial-expansion.json")
            for entry in json.loads((source / filename).read_text(encoding="utf-8"))
        ]
        if len({entry["slug"] for entry in entries}) != len(entries):
            raise CommandError("Editorial sports contain duplicate slugs.")
        created = 0
        for entry in entries:
            if Sport.objects.filter(slug=entry["slug"]).exists():
                continue
            attributes = entry.copy()
            attributes["image_alt"] = attributes.pop("imageAlt")
            attributes["featured_order"] = attributes.pop("featuredOrder")
            sport = Sport(**attributes, is_published=True)
            sport.full_clean()
            sport.save()
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Imported {created} new editorial sports."))
