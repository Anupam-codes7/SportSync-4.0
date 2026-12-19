from django.conf import settings
from django.db import models


class Achievement(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    category = models.CharField(max_length=30)
    rarity = models.CharField(max_length=12, choices=[(value, value) for value in ("Common", "Rare", "Epic", "Legendary")])
    rule = models.CharField(max_length=16, choices=[(value, value) for value in ("attended", "present", "streak", "sports")])
    threshold = models.PositiveSmallIntegerField()
    version = models.PositiveSmallIntegerField(default=1)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(threshold__gte=1, version__gte=1), name="achievement_positive_rule"),
            models.CheckConstraint(condition=models.Q(rule__in=["attended", "present", "streak", "sports"]), name="achievement_rule_supported"),
        ]


class Award(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    achievement = models.ForeignKey(Achievement, on_delete=models.PROTECT)
    earned_at = models.DateTimeField(auto_now_add=True)
    eligible = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["customer", "achievement"], name="achievement_one_award_per_customer")]


class AwardEvent(models.Model):
    award = models.ForeignKey(Award, on_delete=models.PROTECT, related_name="history")
    kind = models.CharField(max_length=14, choices=[(value, value) for value in ("earned", "invalidated", "requalified", "evidence")])
    evidence = models.JSONField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
