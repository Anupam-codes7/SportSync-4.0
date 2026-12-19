from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from athlete_progress.models import Achievement
from athlete_progress.service import evaluate


class Command(BaseCommand):
    help = "Install fixed achievement rules and reconcile historical finalized attendance."

    def handle(self, *args, **options):
        definitions = [
            ("First Move", "attended", 1, "Common"), ("Getting Started", "attended", 5, "Common"),
            ("Momentum", "attended", 10, "Rare"), ("Dedicated Athlete", "attended", 25, "Rare"),
            ("Training Veteran", "attended", 50, "Epic"), ("Century Club", "attended", 100, "Legendary"),
            ("On the Clock", "present", 5, "Rare"), ("Consistency Champion", "streak", 4, "Epic"),
            ("Multi-Sport Explorer", "sports", 3, "Rare"), ("Versatile Athlete", "sports", 5, "Epic"),
        ]
        descriptions = {
            "attended": ("Participation", "Attend {} finalized training session(s)."),
            "present": ("Punctuality", "Record {} finalized on-time attendances."),
            "streak": ("Consistency", "Attend training in {} consecutive Monday-start weeks."),
            "sports": ("Variety", "Attend finalized training in {} distinct sports."),
        }
        created = 0
        with transaction.atomic():
            for name, rule, threshold, rarity in definitions:
                category, template = descriptions[rule]
                _, new = Achievement.objects.get_or_create(slug=slugify(name), defaults={
                    "name": name, "rule": rule, "threshold": threshold, "rarity": rarity,
                    "category": category, "description": template.format(threshold),
                })
                created += new
        from coaching.models import TrainingAttendance
        for customer in TrainingAttendance.objects.order_by("enrolment__customer_id").values_list(
            "enrolment__customer_id", flat=True,
        ).distinct().iterator():
            evaluate(customer)
        self.stdout.write(f"Created {created} achievement definitions.")
