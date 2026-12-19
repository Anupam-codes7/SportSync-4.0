from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Q
from django.http import JsonResponse
from django.urls import path
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles, api_error
from accounts.views import endpoint
from athlete_progress.models import Award
from catalogue.models import Facility, Venue
from coaching.models import TrainingAttendance, TrainingEnrolment, TrainingSession
from commerce.models import MembershipLead, MembershipOrder, MembershipPayment
from commerce.payments import visible_orders
from equipment.models import EquipmentMaintenance, EquipmentRental
from memberships.models import AthletePass, Subscription
from memberships.validity import active_subscriptions_filter
from reservations.models import Reservation
from reservations.service import customer_eligible
from sports_events.models import Event, Registration

Role = VenueRoleAssignment.Role
LABELS = {Role.COACH: "Coach", Role.RECEPTION: "Reception", Role.SALES: "Sales", Role.ADMIN: "Venue administration",
          "customer": "Customer", "platform": "Platform administration"}
LIMIT = 6


def item(title, status, path, at=None, zone=None, detail=""):
    return {"title": title, "status": status, "path": path, "at": at, "timeZone": zone, "detail": detail}


def link(title, path):
    return {"title": title, "path": path}


def panel(title, rows, *, empty=None, action=None):
    return {"title": title, "rows": rows, **({"empty": empty} if empty else {}), **({"action": action} if action else {})}


def metric(label, value):
    return {"label": label, "value": value}


def day_bounds(now, zone):
    tz = ZoneInfo(zone)
    day = now.astimezone(tz).date()
    return tuple(datetime.combine(date, time.min, tz).astimezone(UTC) for date in (day, day + timedelta(days=1)))


def customer_summary(user, now):
    bookings = Reservation.objects.filter(customer=user, status="confirmed", ends_at__gt=now).select_related("facility__venue")
    training = TrainingEnrolment.objects.filter(customer=user, status__in=["confirmed", "waitlisted"],
        session__status="scheduled", session__starts_at__gte=now).select_related("session__batch__programme", "session__facility__venue")
    loans = EquipmentRental.objects.filter(customer=user).filter(
        Q(status="issued") | Q(status="reserved", due_at__gt=now)).select_related("stock__item", "stock__venue")
    events = Registration.objects.filter(customer=user, event__status="scheduled", event__starts_at__gte=now).filter(
        Q(status="confirmed") | Q(status="waitlisted", event__closes_at__gt=now)).select_related("event__facility__venue")
    awards = Award.objects.filter(customer=user, eligible=True, achievement__active=True).select_related("achievement")
    participation = TrainingAttendance.objects.filter(enrolment__customer=user, enrolment__status="confirmed",
        enrolment__session__status="completed", enrolment__session__attendance_finalization__isnull=False,
        status__in=["present", "late"])
    memberships = Subscription.objects.filter(customer=user).filter(active_subscriptions_filter(now))
    passes = AthletePass.objects.filter(customer=user, status="active", subscription__in=memberships)
    pending_orders = MembershipOrder.objects.filter(customer=user, status="pending_payment", expires_at__gt=now)
    return {
        "metrics": [metric("Current memberships", memberships.count()), metric("Active athlete passes", passes.count()),
                    metric("Finalized sessions attended", participation.count()), metric("Achievements earned", awards.count())],
        "panels": [
            panel("Facility reservations", [item(row.facility.name, "Confirmed", "/account/reservations/" + row.reference,
                  row.starts_at, row.facility.venue.time_zone, row.facility.venue.name) for row in bookings.order_by("starts_at", "pk")[:LIMIT]],
                  empty="No upcoming or in-progress bookings.", action=link("Browse booking history", "/account?section=reservations")),
            panel("Training commitments", [item(row.session.batch.programme.name, row.get_status_display(),
                  "/account/training/" + str(row.reference), row.session.starts_at, row.session.time_zone,
                  row.session.facility.venue.name) for row in training.order_by("session__starts_at")[:LIMIT]],
                  empty="No upcoming training bookings or waitlists.", action=link("Find training", "/programmes")),
            panel("Membership orders awaiting payment", [item(row.plan_version.name, "Payment not verified",
                  "/account/orders/" + row.reference, row.expires_at, detail="Order expires")
                  for row in pending_orders.select_related("plan_version").order_by("expires_at", "pk")[:LIMIT]],
                  empty="No pending membership orders.", action=link("Compare memberships", "/memberships")),
            panel("Equipment due and reserved", [item(row.stock.item.name,
                  "Overdue" if row.status == "issued" and row.due_at <= now else row.get_status_display(),
                  "/account/equipment", row.due_at, row.stock.venue.time_zone,
                  "Expected return · " + row.stock.venue.name) for row in loans.order_by("due_at")[:LIMIT]]),
            panel("Event registrations", [item(row.event.title, row.get_status_display(), "/account/events",
                  row.event.starts_at, row.event.time_zone, row.event.facility.venue.name)
                  for row in events.order_by("event__starts_at")[:LIMIT]],
                  empty="No upcoming event registrations.", action=link("Find upcoming events", "/events")),
            panel("Recent achievements", [item(row.achievement.name, "Earned", "/account/achievements",
                  row.earned_at) for row in awards.order_by("-earned_at")[:LIMIT]]),
            panel("Recent participation", [item(row.enrolment.session.batch.programme.name, row.get_status_display(),
                  "/account/training/attendance", row.enrolment.session.starts_at, row.enrolment.session.time_zone)
                  for row in participation.select_related("enrolment__session__batch__programme")
                  .order_by("-enrolment__session__starts_at")[:LIMIT]]),
        ],
        "links": [link("Find a facility", "/facilities"), link("Explore training", "/programmes"), link("Browse equipment", "/equipment"),
                  link("Browse events", "/events"), link("Memberships & pass", "/account?section=memberships"),
                  link("My progress", "/account/progress"), link("My achievements", "/account/achievements"),
                  link("Upcoming reservations", "/account?section=reservations&period=upcoming"), link("My training", "/account/training"),
                  link("My equipment", "/account/equipment"), link("My events", "/account/events"),
                  link("My membership orders", "/account/orders")],
    }


def coaching_summary(venue, role, user, now, start_day, end_day):
    sessions = TrainingSession.objects.filter(batch__programme__venue=venue)
    if role == Role.COACH:
        sessions = sessions.filter(pk__in=TrainingSession.objects.filter(coaches__user=user).values("pk"))
    schedule = sessions.filter(status="scheduled", ends_at__gt=now)
    waiting = sessions.filter(status="scheduled", ends_at__lte=now)
    review = sessions.filter(status="completed", attendance_finalization__isnull=True)
    scope = sessions.filter(Q(status="scheduled", ends_at__gt=now) | Q(pk__in=waiting) | Q(pk__in=review))
    rows = scope.select_related("batch__programme", "facility").prefetch_related("coaches").annotate(
        confirmed=Count("enrolments", filter=Q(enrolments__status="confirmed")),
        unmarked=Count("enrolments", filter=Q(enrolments__status="confirmed", enrolments__attendance__isnull=True)))
    attendance_path = "/account/coaching/attendance/" if role == Role.COACH else "/staff/coaching/attendance/"
    link_path = "/staff/coaching/check-in/" if role == Role.RECEPTION else attendance_path
    metrics = [metric("Today's scheduled sessions", sessions.filter(status="scheduled", starts_at__gte=start_day, starts_at__lt=end_day).count())]
    if role == Role.ADMIN:
        metrics += [metric("Attendance awaiting finalization", review.count()), metric("Sessions awaiting completion", waiting.count())]
    elif role == Role.COACH:
        metrics += [metric("Sessions awaiting authorized completion", waiting.count()),
                    metric("Unmarked participants on ended sessions", TrainingEnrolment.objects.filter(
                        session_id__in=scope.filter(ends_at__lte=now).values("pk"), status="confirmed", attendance__isnull=True).count())]
    links = ([link("My coaching", "/account/coaching"), link("Assigned attendance", "/account/coaching/attendance")] if role == Role.COACH
             else [link("Training check-in & pass lookup", "/staff/coaching/check-in")] if role == Role.RECEPTION
             else [link("Training calendar", "/staff/coaching/schedule"), link("Attendance review", "/staff/coaching/attendance")])
    upcoming = [item(row.batch.programme.name, f"{row.confirmed} confirmed", link_path + str(row.reference),
                row.starts_at, row.time_zone, row.facility.name + (f" · Capacity {row.enrolment_capacity}" if row.enrolment_capacity else "")
                + (" · " + ", ".join(coach.display_name for coach in row.coaches.all()) if role == Role.ADMIN else ""))
                for row in rows.filter(pk__in=schedule).order_by("starts_at")[:LIMIT]]
    panels = [panel("Upcoming training", upcoming, empty="No upcoming sessions for this workspace.", action=links[0])]
    if role != Role.RECEPTION:
        panels.append(panel("Training attention", [item(row.batch.programme.name,
            "Awaiting completion" if row.status == "scheduled" else "Attendance review",
            attendance_path + str(row.reference), row.ends_at, row.time_zone, f"{row.unmarked} unmarked")
            for row in rows.filter(ends_at__lte=now).order_by("-ends_at")[:LIMIT]]))
    return metrics, panels, links


def commerce_summary(venue, user, now, review):
    leads = MembershipLead.objects.filter(venue=venue)
    orders = visible_orders(user, staff=True).filter(Q(originating_venue=venue) | Q(originating_venue__isnull=True, plan_venue=venue))
    pending = orders.filter(status="pending_payment", expires_at__gt=now)
    payments = MembershipPayment.objects.filter(order__in=orders)
    due = leads.filter(status__in=["new", "contacted", "qualified"], follow_up_at__lte=now)
    metrics = [metric("Follow-ups due", due.count()), metric("Qualified leads", leads.filter(status="qualified").count()),
               metric("Orders awaiting payment", pending.count()), metric("Orders expiring in 24 hours", pending.filter(expires_at__lte=now+timedelta(days=1)).count()),
               metric("Recorded payment claims", payments.filter(status="submitted").count()),
               metric("Verified conversions", leads.filter(status="converted", orders__in=orders.filter(
                   status="paid", payments__status="verified")).distinct().count())]
    panels = [
        panel("Follow-up priority", [item(row.reference, row.get_status_display(), "/commerce/leads/" + row.reference, row.follow_up_at, venue.time_zone)
                                    for row in due.order_by("follow_up_at", "pk")[:LIMIT]]),
        panel("Orders awaiting payment", [item(row.reference, "Pending payment", "/commerce/orders/" + row.reference, row.expires_at,
                                           venue.time_zone, "Order expires") for row in pending.order_by("expires_at")[:LIMIT]]),
        panel("Recent sales activity", [item(row.reference, row.get_status_display(), "/commerce/leads/" + row.reference,
                                        row.updated_at, venue.time_zone) for row in leads.order_by("-updated_at", "-pk")[:LIMIT]]),
    ]
    if review:
        reviewable = payments.filter(status="submitted").exclude(recorded_by=user)
        metrics.append(metric("Submitted claims from another recorder", reviewable.count()))
        panels.append(panel("Independent payment review", [item(row.reference, "Submitted claim", "/commerce/payments/" + row.reference,
                            row.created_at, venue.time_zone) for row in reviewable.order_by("created_at")[:LIMIT]]))
    return metrics, panels, [link("Membership commerce", "/commerce")]


def venue_summary(venue, role, user, now, *, analytics_role):
    start_day, end_day = day_bounds(now, venue.time_zone)
    desk = role in [Role.RECEPTION, Role.ADMIN]
    metrics, panels, links = coaching_summary(venue, role, user, now, start_day, end_day) if role != Role.SALES else ([], [], [])
    if desk:
        bookings = Reservation.objects.filter(facility__venue=venue, status="confirmed", starts_at__gte=start_day, starts_at__lt=end_day)
        issued = EquipmentRental.objects.filter(stock__venue=venue, status="issued").select_related("stock__item")
        awaiting_issue = EquipmentRental.objects.filter(stock__venue=venue, status="reserved", due_at__gt=now).select_related("stock__item")
        events = Event.objects.filter(facility__venue=venue, status="scheduled", ends_at__gt=now, published_at__isnull=False)
        metrics += [metric("Today's confirmed reservations", bookings.count()), metric("Equipment loans awaiting issue", awaiting_issue.count()),
                    metric("Equipment loans awaiting return", issued.count()), metric("Overdue equipment loans", issued.filter(due_at__lte=now).count()),
                    metric("Scheduled events", events.count())]
        panels += [
            panel("Today's facility arrivals", [item(row.facility.name, "Confirmed", "/venues/" + venue.slug,
                row.starts_at, venue.time_zone, "Facility reservation") for row in bookings.filter(ends_at__gt=now)
                .select_related("facility").order_by("starts_at")[:LIMIT]]),
            panel("Equipment awaiting issue", [item(row.stock.item.name, "Reserved", "/staff/equipment",
                row.starts_at, venue.time_zone) for row in awaiting_issue.order_by("starts_at")[:LIMIT]]),
            panel("Equipment returns", [item(row.stock.item.name, "Overdue" if row.due_at <= now else "Issued",
                "/staff/equipment", row.due_at, venue.time_zone) for row in issued.order_by("due_at")[:LIMIT]]),
            panel("Event operations", [item(row.title, f"{row.confirmed} confirmed", "/staff/events", row.starts_at, row.time_zone,
                f"Capacity {row.capacity}") for row in events.annotate(confirmed=Count("registrations", filter=Q(registrations__status="confirmed")))
                .order_by("starts_at")[:LIMIT]]),
        ]
        links += [link("Equipment desk", "/staff/equipment"), link("Event check-in", "/staff/events")]
    if role == Role.ADMIN:
        holds = EquipmentMaintenance.objects.filter(stock__venue=venue, status="open")
        expiring = Subscription.objects.filter(venue=venue, ends_at__lte=now + timedelta(days=30)).filter(active_subscriptions_filter(now))
        metrics += [metric("Published active facilities", Facility.objects.filter(venue=venue, is_active=True, is_published=True).count()),
                    metric("Open equipment maintenance cases", holds.count()),
                    metric("Active venue terms ending in 30 days", expiring.count())]
        panels.append(panel("Maintenance attention", [item(row.stock.item.name, "Open hold", "/staff/equipment")
            for row in holds.select_related("stock__item").order_by("-pk")[:LIMIT]]))
        links += [link("Facility availability", "/venues/" + venue.slug), link("Coaching management", "/staff/coaching")]
        analytics_path = f"/staff/analytics?role={analytics_role}&venue={venue.slug}"
        links += [link("Verified revenue and refunds", analytics_path + "&report=financial"),
                  link("Membership activity", analytics_path + "&report=memberships"),
                  link("Facility bookings and capacity", analytics_path + "&report=facilities")]
    if role in [Role.ADMIN, Role.SALES]:
        money, sales_panels, sales_links = commerce_summary(venue, user, now, role == Role.ADMIN)
        metrics += money
        panels += sales_panels
        links += sales_links
    if role in [Role.ADMIN, Role.COACH, Role.SALES]:
        links.append(link("Historical analytics", f"/staff/analytics?role={analytics_role}&venue={venue.slug}"))
    return {"metrics": metrics, "panels": panels, "links": links}


def platform_summary(venues, user, now, *, staff=False):
    ids = [venue.pk for venue in venues]
    counts = defaultdict(dict)
    for label, query, field in [
        ("facilities", Facility.objects.filter(venue_id__in=ids, is_active=True, is_published=True), "venue_id"),
        ("training", TrainingSession.objects.filter(batch__programme__venue_id__in=ids, status="scheduled", ends_at__gt=now), "batch__programme__venue_id"),
        ("events", Event.objects.filter(facility__venue_id__in=ids, status="scheduled", ends_at__gt=now), "facility__venue_id"),
        ("overdue", EquipmentRental.objects.filter(stock__venue_id__in=ids, status="issued", due_at__lte=now), "stock__venue_id"),
    ]:
        for row in query.order_by().values(field).annotate(total=Count("pk")):
            counts[row[field]][label] = row["total"]
    orders = visible_orders(user, staff=True)
    staff_rows = []
    if staff:
        assignments = VenueRoleAssignment.objects.filter(revoked_at__isnull=True, user__is_active=True).select_related("user", "venue")
        staff_rows = [item(row.user.get_full_name() or f"Account {row.user_id}", row.get_role_display(),
                           "?role=platform&venue=" + row.venue.slug, row.granted_at, row.venue.time_zone, row.venue.name)
                      for row in assignments.order_by("venue__name", "role", "pk")[:30]]
    return {"metrics": [metric("Venues", Venue.objects.count()), metric("Orders awaiting payment", orders.filter(
                status="pending_payment", expires_at__gt=now).count()), metric("Submitted claims from another recorder",
                MembershipPayment.objects.filter(order__in=orders, status="submitted").exclude(recorded_by=user).count())],
            "panels": [panel("Operational activity by venue", [item(venue.name, "Venue operations", "?role=platform&venue=" + venue.slug,
                detail=" · ".join(f"{counts[venue.pk].get(label, 0)} {label}" for label in ["facilities", "training", "events", "overdue"]))
                for venue in venues])] + ([panel("Active venue role grants", staff_rows)] if staff else []),
            "links": [link("Review staff and venue roles", "?role=platform&staff=1"),
                      link("Historical analytics", "/staff/analytics?role=platform"),
                      link("Membership commerce", "/commerce"), link("Equipment operations", "/staff/equipment"),
                      link("Event operations", "/staff/events"), link("Training calendar", "/staff/coaching/schedule")]}


@endpoint("GET", verified=True)
def dashboard(request, payload):
    user = request.user
    choices = defaultdict(list)
    if customer_eligible(user):
        choices["customer"] = []
    if user.is_active:
        for assignment in active_roles(user).select_related("venue").order_by("venue__name"):
            if assignment.role in LABELS:
                choices[assignment.role].append(assignment.venue)
        if user.is_superuser and user.is_staff:
            choices["platform"] = list(Venue.objects.order_by("name", "pk")[:50])
    if not choices:
        return api_error("dashboard_forbidden", "No operational dashboard is assigned to this account.", 403)
    role = request.GET.get("role") or next(iter(choices))
    if role not in choices:
        return api_error("dashboard_role_forbidden", "This dashboard role is unavailable.", 403)
    venues = choices[role]
    slug = request.GET.get("venue", "")
    venue = next((row for row in venues if row.slug == slug), None) if slug else (
        venues[0] if venues and role != "platform" else None)
    if slug and not venue:
        if role == "platform":
            venue = Venue.objects.filter(slug=slug).first()
        if not venue:
            return api_error("dashboard_venue_unavailable", "This venue is unavailable for the selected role.", 404)
    now = timezone.now()
    staff = request.GET.get("staff") == "1"
    data = (customer_summary(user, now) if role == "customer" else platform_summary(venues, user, now, staff=staff)
            if role == "platform" and venue is None else venue_summary(
                venue, Role.ADMIN if role == "platform" else role, user, now, analytics_role=role))
    return JsonResponse({"role": role, "label": LABELS[role], "venue": venue.slug if venue else "",
        "venueName": venue.name if venue else "", "roles": [[key, LABELS[key]] for key in choices],
        "venues": [[row.slug, row.name] for row in venues], **data})


urlpatterns = [path("", dashboard)]
