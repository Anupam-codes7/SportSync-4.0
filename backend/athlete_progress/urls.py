from django.db.models import Q
from django.http import JsonResponse
from django.urls import path

from accounts.security import api_error
from accounts.views import endpoint
from memberships.models import Subscription
from reservations.service import customer_eligible
from sports_events.models import Registration
from .models import AwardEvent
from .service import attendance, evaluate


@endpoint("GET", verified=True)
def progress(request, payload, section="overview", slug=None):
    if not customer_eligible(request.user):
        return api_error("progress_forbidden", "A verified customer account is required.", 403)
    customer = request.user.pk
    if section == "timeline":
        before = request.GET.get("before", "")
        records = attendance(customer)
        if before:
            if not before.isascii() or not before.isdecimal() or len(before) > 18:
                return api_error("invalid_cursor", "Invalid activity cursor.", 400)
            cursor = records.filter(pk=int(before)).first()
            if cursor is None:
                return api_error("invalid_cursor", "Invalid activity cursor.", 400)
            day = cursor.enrolment.session.local_date
            records = records.filter(Q(enrolment__session__local_date__lt=day)
                                     | Q(enrolment__session__local_date=day, pk__lt=cursor.pk))
        entries = list(records[:21])
        return JsonResponse({"results": [
            {"date": row.enrolment.session.local_date, "status": row.status,
             "programme": row.enrolment.session.batch.programme.name,
             "sport": row.enrolment.session.batch.programme.sport.name}
            for row in entries[:20]], "next": entries[19].pk if len(entries) > 20 else None})

    stats, awards = evaluate(customer)
    if slug:
        achievement = next((row for row in awards if row["slug"] == slug), None)
        if achievement is None:
            return api_error("achievement_missing", "Achievement unavailable.", 404)
        history = list(AwardEvent.objects.filter(award_id=achievement["awardId"], award__customer_id=customer)
                       .order_by("-pk").values("kind", "recorded_at", "evidence")[:30])
        return JsonResponse({"achievement": achievement, "history": history})
    if section == "collection":
        return JsonResponse({"achievements": awards})
    memberships = Subscription.objects.filter(customer_id=customer).order_by("-starts_at")[:6]
    events = Registration.objects.filter(customer_id=customer, checked_in_at__isnull=False,
                                         event__status__in=["completed", "archived"], event__audit__kind="complete"
                                         ).order_by("-checked_in_at").values("event__title", "event__reference", "checked_in_at")[:8]
    return JsonResponse({"statistics": stats, "achievements": awards, "memberships": [
        {"starts": row.starts_at, "ends": row.ends_at, "status": row.effective_status()} for row in memberships],
        "events": list(events)})


urlpatterns = [
    path("", progress),
    path("timeline/", progress, {"section": "timeline"}),
    path("achievements/", progress, {"section": "collection"}),
    path("achievements/<slug:slug>/", progress),
]
