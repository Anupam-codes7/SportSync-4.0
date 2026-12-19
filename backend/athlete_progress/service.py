from collections import Counter
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import OuterRef, Subquery

from coaching.models import TrainingAttendance, TrainingEnrolment
from .models import Achievement, Award, AwardEvent


def attendance(customer_id):
    return TrainingAttendance.objects.filter(
        enrolment__customer_id=customer_id, enrolment__status=TrainingEnrolment.Status.CONFIRMED,
        enrolment__session__status="completed", enrolment__session__attendance_finalization__isnull=False,
    ).select_related("enrolment__session__batch__programme__sport").order_by("-enrolment__session__local_date", "-pk")


def monday(day):
    return day - timedelta(days=day.weekday())


def summarize(records):
    counts = dict.fromkeys(("present", "late", "absent", "excused"), 0)
    witnesses = {rule: [] for rule in ("attended", "present", "streak", "sports")}
    sports, programmes, dates = {}, {}, {}
    for record in records:
        counts[record.status] += 1
        if record.status not in ("present", "late"):
            continue
        session = record.enrolment.session
        programme = session.batch.programme
        proof = {"attendance": record.pk, "revision": record.revision, "session": str(session.reference),
                 "date": session.local_date.isoformat(), "programme": programme.name, "sport": programme.sport.name}
        witnesses["attended"].append(proof)
        if record.status == "present":
            witnesses["present"].append(proof)
        if programme.sport_id not in sports:
            witnesses["sports"].append(proof)
            sports[programme.sport_id] = programme.sport.name
        programmes[programme.pk] = programme.name
        dates.setdefault(monday(session.local_date), proof)
    streak, longest = [], []
    for week in sorted(dates):
        if streak and week != streak[-1] + timedelta(days=7):
            streak = []
        streak.append(week)
        if len(streak) > len(longest):
            longest = streak
    witnesses["streak"] = [dates[day] for day in longest]
    weekly = Counter(monday(date.fromisoformat(row["date"])).isoformat() for row in witnesses["attended"])
    monthly = Counter(row["date"][:7] for row in witnesses["attended"])
    return {
        "attendance": counts, "attended": len(witnesses["attended"]), "sports": sorted(sports.values()),
        "programmes": sorted(programmes.values()), "longestStreak": len(witnesses["streak"]),
        "weekly": sorted(weekly.items(), reverse=True)[:12], "monthly": sorted(monthly.items(), reverse=True)[:12],
    }, witnesses


@transaction.atomic
def evaluate(customer_id):
    get_user_model().objects.select_for_update().only("pk").get(pk=customer_id)
    stats, witnesses = summarize(attendance(customer_id).iterator(chunk_size=256))
    last_event = AwardEvent.objects.filter(award_id=OuterRef("pk")).order_by("-pk")
    awards = {award.achievement_id: award for award in Award.objects.filter(customer_id=customer_id)
              .annotate(latest_evidence=Subquery(last_event.values("evidence")[:1]))}
    rows = []
    for definition in Achievement.objects.filter(active=True).order_by("pk"):
        proof = witnesses[definition.rule]
        eligible = len(proof) >= definition.threshold
        evidence = {"version": definition.version, "rule": definition.rule, "threshold": definition.threshold,
                    "count": len(proof), "sessions": proof[-definition.threshold:]}
        award = awards.get(definition.pk)
        kind = None
        if award is None and eligible:
            award = Award.objects.create(customer_id=customer_id, achievement=definition)
            kind = "earned"
        elif award and eligible != award.eligible:
            award.eligible = eligible
            award.save(update_fields=["eligible"])
            kind = "requalified" if eligible else "invalidated"
        elif award and eligible and award.latest_evidence["sessions"] != evidence["sessions"]:
            kind = "evidence"
        if kind:
            AwardEvent.objects.create(award=award, kind=kind, evidence=evidence)
            award.latest_evidence = evidence
        rows.append({
            "slug": definition.slug, "name": definition.name, "description": definition.description,
            "category": definition.category, "rarity": definition.rarity, "target": definition.threshold,
            "progress": len(proof), "earnedAt": award.earned_at if award else None,
            "state": "earned" if eligible else "invalidated" if award else "in progress" if proof else "locked",
            "evidence": award.latest_evidence["sessions"] if award else [],
            "awardId": award.pk if award else None,
        })
    return stats, rows


def refresh_after_commit(customer_ids):
    def refresh():
        for customer_id in customer_ids:
            evaluate(customer_id)
    transaction.on_commit(refresh, robust=True)
