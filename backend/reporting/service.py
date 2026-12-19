from dataclasses import dataclass
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Case, CharField, Count, F, Q, Sum, Value, When
from django.db.models.functions import Greatest, Least
from django.utils import timezone

from accounts.models import VenueRoleAssignment
from accounts.security import active_roles
from accounts.views import InvalidInput
from catalogue.models import Facility, Sport, Venue
from coaching.models import EnrolmentEvent, TrainingAttendance, TrainingEnrolment, TrainingSession
from commerce.models import MembershipLead, MembershipOrder, MembershipPayment, ReconciliationCase, RefundCase, RefundEvidence
from equipment.models import EquipmentAsset, EquipmentAuditEvent, EquipmentMaintenance, EquipmentRental, VenueEquipmentStock
from memberships.models import Subscription
from reservations.models import Reservation
from sports_events.models import Event, EventAudit, Registration

ROLE = VenueRoleAssignment.Role
LABELS = {"overview": "Executive overview", "memberships": "Memberships", "sales": "Sales",
          "financial": "Financial summaries", "facilities": "Facilities and sports", "training": "Training",
          "attendance": "Attendance", "equipment": "Equipment", "events": "Events"}
MODULES = {
    ROLE.ADMIN: tuple(LABELS), "platform": tuple(LABELS),
    ROLE.COACH: ("training", "attendance"), ROLE.SALES: ("sales",),
}
ROLE_LABELS = {ROLE.ADMIN: "Venue administrator", "platform": "Platform administrator",
               ROLE.COACH: "Assigned coach", ROLE.SALES: "Sales executive"}
SPORT_MODULES = {"facilities", "training", "attendance", "events", "equipment"}
DAYS = {"7": 7, "30": 30, "90": 90}
MAX_DAYS = 366


class ReportError(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


def parse_day(raw, field):
    try:
        if len(raw) == 10:
            return date.fromisoformat(raw)
    except ValueError:
        pass
    raise InvalidInput({field: ["Enter a calendar date as YYYY-MM-DD."]})


@dataclass
class Context:
    user: object
    role: str
    venue: object
    venues: list
    roles: list
    module: str
    sport: str
    category: str
    status: str
    zone: ZoneInfo
    now: datetime
    first: date
    last: date
    previous_first: date
    previous_last: date

    def scoped(self, rows, field, sport_field=""):
        if self.venue:
            rows = rows.filter(**{field: self.venue.pk})
        if self.sport and sport_field:
            rows = rows.filter(**{sport_field: self.sport})
        return rows

    def midnight(self, day):
        return datetime.combine(day, time.min, self.zone).astimezone(UTC)

    def window(self, rows, field, *, previous=False):
        first, last = (self.previous_first, self.previous_last) if previous else (self.first, self.last)
        start, stop = self.midnight(first), self.midnight(last + timedelta(days=1))
        return rows.filter(**{field + "__gte": start, field + "__lt": stop})


def context(user, query, *, now=None):
    if not user.is_active:
        raise ReportError("Analytics requires an active staff account.", 403)
    now = now or timezone.now()
    grants = active_roles(user).filter(role__in=MODULES.keys()).order_by("role", "venue__name").values_list("role", "venue_id")
    choices = {}
    platform = user.is_staff and user.is_superuser
    if platform:
        choices["platform"] = None
    for role, venue_id in grants:
        choices.setdefault(role, set()).add(venue_id)
    role = query.get("role") or next(iter(choices), "")
    if role not in choices:
        raise ReportError("This analytics role is unavailable.", 403)
    venue_set = Venue.objects.order_by("name", "pk")
    if not platform or role != "platform":
        venue_set = venue_set.filter(pk__in=choices[role])
    venues = list(venue_set[:100])
    slug = query.get("venue", "")
    venue = venue_set.filter(slug=slug).first() if slug else (venues[0] if role != "platform" else None)
    if slug and not venue:
        raise ReportError("This venue is unavailable for the selected role.", 404)
    if venue and venue not in venues:
        venues.append(venue)
    zone = ZoneInfo(venue.time_zone if venue else "UTC")
    today = now.astimezone(zone).date()
    preset = query.get("period", "30")
    if preset in DAYS:
        first, last = today - timedelta(days=DAYS[preset] - 1), today
    elif preset == "ytd":
        first, last = today.replace(month=1, day=1), today
    elif preset == "custom":
        first, last = (parse_day(query.get(field, ""), field) for field in ("from", "to"))
    else:
        raise ReportError("Choose a supported reporting period.")
    span = (last - first).days + 1
    if first.year < 2000 or not 1 <= span <= MAX_DAYS or last > today:
        raise ReportError("Choose up to 366 calendar days through today's date.")
    module = query.get("report") or MODULES[role][0]
    if module not in MODULES[role]:
        raise ReportError("This report is unavailable for the selected role.", 403)
    sport, category, status = (query.get(field, "") for field in ("sport", "category", "status"))
    if sport and (module not in SPORT_MODULES or len(sport) > 64 or not Sport.objects.filter(slug=sport).exists()):
        raise ReportError("Choose a sport supported by this report.")
    if category and (module != "events" or category not in Event.Category.values):
        raise ReportError("Choose a valid event category.")
    if status and (module != "sales" or status not in MembershipLead.Status.values):
        raise ReportError("Choose a valid lead status.")
    return Context(user, role, venue, venues, list(choices), module, sport, category, status, zone,
                   now, first, last, first - timedelta(days=span), first - timedelta(days=1))


def number(value):
    if isinstance(value, timedelta):
        return value.days * 86400 + value.seconds
    return int(value or 0)


class Report:
    def __init__(self, ctx):
        self.ctx = ctx
        self.metrics = []
        self.series = []
        self.tables = []
        self.limitations = []

    def metric(self, label, value, definition, *, unit="count", previous=None, basis="period"):
        current = None if value is None else number(value)
        self.metrics.append({"label": label, "value": current, "unit": unit, "previous": previous, "basis": basis,
                             "definition": definition})

    def period(self, label, rows, field, definition, *, value_field=None, unit="count", trend=False):
        aggregate, amount = (Sum, value_field) if value_field else (Count, "pk")
        operation = aggregate(amount)
        current, prior = (self.ctx.window(rows, field, previous=previous) for previous in (False, True))
        if trend:
            # The isolated server has no named MySQL timezone tables. Use the
            # same Python-derived UTC calendar boundaries as the range filter.
            first = self.ctx.first
            dates = (first + timedelta(days=index) for index in range((self.ctx.last - first).days + 1))
            day = Case(*(When(**{field + "__lt": self.ctx.midnight(date + timedelta(days=1))}, then=Value(date.isoformat()))
                         for date in dates), output_field=CharField())
            values = list(current.annotate(day=day)
                          .order_by("day").values("day").annotate(total=operation))
            total = sum(number(row["total"]) for row in values)
            self.series.append({"label": label, "unit": unit, "points": [[row["day"], number(row["total"])] for row in values]})
            previous = number(prior.aggregate(total=operation)["total"])
        else:
            split = self.ctx.midnight(self.ctx.first)
            combined = rows.filter(**{field + "__gte": self.ctx.midnight(self.ctx.previous_first),
                                      field + "__lt": self.ctx.midnight(self.ctx.last + timedelta(days=1))})
            counts = combined.aggregate(
                current=aggregate(amount, filter=Q(**{field + "__gte": split})),
                previous=aggregate(amount, filter=Q(**{field + "__lt": split})),
            )
            total, previous = number(counts["current"]), number(counts["previous"])
        self.metric(label, total, definition, unit=unit, previous=previous)
        return total, previous

    def snapshot(self, label, rows, definition, *, value_field=None, unit="count"):
        total = rows.aggregate(total=Sum(value_field))["total"] if value_field else rows.count()
        self.metric(label, total, definition, basis="snapshot", unit=unit)

    def breakdown(self, title, rows, label_field, *, value_field=None, unit="count"):
        grouped = rows.order_by().values(label_field).annotate(total=Sum(value_field) if value_field else Count("pk"))
        values = list(grouped.order_by("-total", label_field)[:31])
        if len(values) > 30:
            self.limitations.append(f"{title} shows the top 30 groups.")
        self.tables.append({"label": title, "unit": unit, "rows": [[row[label_field] or "Unassigned", number(row["total"])]
                                                                for row in values[:30]]})

    def rate(self, label, numerator, denominator, definition):
        # Integer basis points allow round-half-up display without a floating-point ratio.
        value = (10000 * numerator * 2 + denominator) // (2 * denominator) if denominator else None
        self.metric(label, value, definition + f" ({numerator}/{denominator}).", unit="basis_points")


def orders(ctx):
    rows = MembershipOrder.objects.all()
    if ctx.venue:
        rows = rows.filter(Q(originating_venue=ctx.venue) | Q(originating_venue__isnull=True, plan_venue=ctx.venue))
    return rows


def memberships(report, *, summary=False):
    ctx = report.ctx
    rows = Subscription.objects.all()
    if ctx.venue:
        # Global plan entitlements retain their global scope. An independently
        # verified order still supplies commercial attribution to its venue.
        references = orders(ctx).filter(status="paid").values("reference")
        rows = rows.filter(Q(venue=ctx.venue) | Q(venue__isnull=True, provenance="verified_order", order_reference__in=references))
    commenced = rows.filter(starts_at__lte=ctx.now).exclude(
        Q(cancelled_at__lte=F("starts_at")) | Q(status="suspended", suspended_at__lte=F("starts_at")))
    report.period("Membership activations", commenced, "starts_at", "Membership terms that began, including renewals.", trend=True)
    if summary:
        return
    current = commenced.filter(status__in=["active", "scheduled"], ends_at__gt=ctx.now)
    report.snapshot("Active memberships", current, "Effective active terms at report generation.")
    report.period("Membership expirations", rows.filter(status__in=["expired", "active", "scheduled"], ends_at__lte=ctx.now),
                  "ends_at", "Terms that reached their scheduled end without a recorded termination or suspension.")
    report.period("Membership terminations", rows, "cancelled_at", "Recorded cancellation or termination timestamp.")
    report.period("Recorded renewals", commenced.filter(renewed_from__isnull=False), "starts_at", "Commenced terms with an explicit renewal relationship.")
    report.breakdown("Current membership intervals", current, "interval")
    report.breakdown("Current plan distribution", current, "plan_version__name")
    report.limitations.append("Venue reports attribute global-plan memberships only when a verified paid order identifies that venue.")


def sales(report):
    ctx = report.ctx
    leads = ctx.scoped(MembershipLead.objects.all(), "venue_id")
    if ctx.status:
        leads = leads.filter(status=ctx.status)
    order_rows = orders(ctx)
    if ctx.status:
        order_rows = order_rows.filter(lead__in=leads)
    report.period("Leads created", leads, "created_at", "Lead creation date; the status filter uses current lifecycle state.", trend=True)
    cohort = ctx.window(leads, "created_at")
    verified = order_rows.filter(status="paid", payments__status="verified")
    converted = cohort.filter(orders__in=verified).distinct().count()
    lead_count = cohort.count()
    report.breakdown("Lead cohort by current status", cohort, "status")
    report.period("Orders initiated", order_rows, "created_at", "Order creation date, including direct orders.")
    report.period("Orders cancelled", order_rows.filter(status="cancelled"), "cancelled_at", "Recorded order cancellation date.")
    report.period("Orders expired", order_rows.filter(status__in=["expired", "pending_payment"], expires_at__lte=ctx.now),
                  "expires_at", "Effective expirations of unpaid, uncancelled orders.")
    report.period("Verified paid orders", order_rows.filter(pk__in=verified), "paid_at", "Paid orders backed by a verified payment.", trend=True)
    report.rate("Lead cohort conversion", converted, lead_count, "Leads created in this period with a verified paid linked order by report generation.")
    report.tables.append({"label": "Lead cohort funnel", "unit": "count", "rows": [
        ["Leads created", lead_count],
        ["Qualified or later", cohort.filter(status__in=["qualified", "order_initiated", "converted"]).count()],
        ["With an initiated order", cohort.filter(orders__in=order_rows).distinct().count()],
        ["With a verified paid order", converted],
    ]})
    report.limitations.append("The funnel uses current lead flags and linked orders. Intermediate transitions without a recorded qualified state are not reconstructed.")


def financial(report, *, summary=False):
    ctx = report.ctx
    scope = orders(ctx)
    payments = MembershipPayment.objects.filter(order__in=scope, currency="INR")
    verified = payments.filter(status="verified", order__status="paid")
    refunds = RefundEvidence.objects.filter(refund__payment__in=payments, status="verified", refund__finalized_at__isnull=False)
    allocated = refunds.filter(refund__payment__status="verified", refund__payment__order__status="paid")
    collected = report.period("Verified membership collections", verified, "received_at",
                              "Allocated INR membership payments independently verified, grouped by actual receipt date.",
                              value_field="received_amount_minor", unit="inr_minor", trend=True)
    returned = report.period("Verified allocated refunds", allocated, "returned_at",
                             "Independently verified returns against allocated membership payments, with finalized refund cases.",
                             value_field="amount_minor", unit="inr_minor", trend=True)
    report.metric("Net verified collections", collected[0] - returned[0],
                  "Allocated receipts less finalized verified allocated returns within the period. Operational INR total.",
                  unit="inr_minor", previous=collected[1] - returned[1])
    if summary:
        return
    report.period("Verified unallocated funds", payments.filter(status="unreconciled"), "received_at",
                  "Independently recorded receipt of funds outside paid membership allocation.", value_field="received_amount_minor",
                  unit="inr_minor")
    report.period("Verified returns of unallocated funds", refunds.filter(refund__payment__status="unreconciled"), "returned_at",
                  "Finalized verified returns against unallocated receipts, excluded from net membership collections.",
                  value_field="amount_minor", unit="inr_minor")
    report.snapshot("Submitted payment claims", payments.filter(status="submitted"), "Recorded claims pending independent review.")
    report.snapshot("Open reconciliation cases", ReconciliationCase.objects.filter(order__in=scope).exclude(status="resolved"),
                    "Reconciliation cases currently unresolved.")
    report.snapshot("Approved refunds awaiting verified evidence", RefundCase.objects.filter(payment__in=payments,
                    status="approved", finalized_at__isnull=True).exclude(evidence__status="verified"),
                    "Approved amounts reserved for refund with no verified return. Count of cases.")
    report.snapshot("Verified returns awaiting finalization", RefundCase.objects.filter(payment__in=payments,
                    finalized_at__isnull=True, evidence__status="verified").distinct(), "Verified evidence exists and case finalization remains pending.")
    report.breakdown("Collections by payment method", ctx.window(verified, "received_at"), "method",
                     value_field="received_amount_minor", unit="inr_minor")
    report.limitations.append("Demonstration operational report. Amounts are INR minor units and exclude submitted claims, unrelated returns and accounting adjustments.")


def booked_seconds(report, label, rows, definition):
    ctx = report.ctx
    totals = []
    for first, last in ((ctx.first, ctx.last), (ctx.previous_first, ctx.previous_last)):
        start, stop = ctx.midnight(first), ctx.midnight(last + timedelta(days=1))
        clipped = rows.filter(starts_at__lt=stop, ends_at__gt=start).annotate(
            duration=Least(F("ends_at"), stop) - Greatest(F("starts_at"), start))
        totals.append(number(clipped.aggregate(total=Sum("duration"))["total"]))
    report.metric(label, totals[0], definition, unit="seconds", previous=totals[1])


def event_scope(ctx):
    events = ctx.scoped(Event.objects.all(), "facility__venue_id", "sport__slug")
    return events.filter(category=ctx.category) if ctx.category else events


def training_scope(ctx):
    sessions = ctx.scoped(TrainingSession.objects.all(), "batch__programme__venue_id", "batch__programme__sport__slug")
    if ctx.role == ROLE.COACH:
        sessions = sessions.filter(coaches__user=ctx.user)
    return sessions


def facility_bookings(ctx):
    rows = ctx.scoped(Reservation.objects.all(), "facility__venue_id")
    if ctx.sport:
        single = Facility.objects.annotate(sport_count=Count("sports", distinct=True)).filter(sport_count=1, sports__slug=ctx.sport)
        rows = rows.filter(facility__in=single)
    return rows


def facilities(report, *, summary=False):
    ctx = report.ctx
    rows = facility_bookings(ctx)
    confirmed = rows.filter(status="confirmed")
    report.period("Confirmed facility bookings", confirmed, "starts_at", "Currently confirmed bookings starting in the selected period.", trend=True)
    if summary:
        return
    report.period("Cancelled bookings", rows.filter(status="cancelled"), "cancelled_at", "Recorded booking cancellation date.")
    booked_seconds(report, "Reserved facility time", confirmed, "Confirmed booking intervals clipped to the selected calendar period.")
    booked_seconds(report, "Training allocation time", training_scope(ctx).filter(status__in=["scheduled", "completed"]),
                   "Scheduled and completed training intervals clipped to the period.")
    events = event_scope(ctx)
    completed = EventAudit.objects.filter(event__in=events, kind="complete").values("event_id")
    booked_seconds(report, "Event allocation time", events.filter(Q(status="scheduled") | Q(pk__in=completed)),
                   "Scheduled and explicitly completed events, including archived completions, clipped to the period.")
    period = ctx.window(confirmed, "starts_at")
    report.breakdown("Bookings by facility", period, "facility__name")
    single = Facility.objects.annotate(sport_count=Count("sports", distinct=True)).filter(sport_count=1)
    exact = period.filter(facility__in=single)
    report.breakdown("Bookings by single-sport facility association", exact, "facility__sports__name")
    report.metric("Bookings with ambiguous sport", period.exclude(facility__in=single).count(),
                  "Bookings at facilities with zero or multiple current sport associations.")
    starts = list(period.order_by("starts_at").values_list("starts_at", flat=True)[:20001])
    if len(starts) <= 20000:
        local = (start.astimezone(ctx.zone) for start in starts)
        counts = Counter((start.weekday(), start.hour) for start in local)
        weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
        report.tables.append({"label": "Booking start demand by weekday and hour", "unit": "count", "rows": [
            [f"{weekdays[day]} {hour:02d}:00", count] for (day, hour), count in sorted(counts.items())]})
    else:
        report.limitations.append("Narrow the date range to show the hourly demand table for at most 20,000 booking starts.")
    report.limitations.append("Bookings are reserved time, not visits. Historical operating hours are unavailable as a denominator. Sport attribution uses current single-sport facility associations only.")


def training(report):
    ctx = report.ctx
    sessions = training_scope(ctx)
    eligible = sessions.filter(status__in=["scheduled", "completed"])
    for status, label in (("scheduled", "Scheduled sessions"), ("completed", "Completed sessions"), ("cancelled", "Cancelled sessions")):
        report.period(label, sessions.filter(status=status), "starts_at", "Current session lifecycle state, grouped by scheduled start.")
    enrolments = TrainingEnrolment.objects.filter(session__in=eligible, status="confirmed")
    report.period("Confirmed training enrolments", enrolments, "session__starts_at", "Currently confirmed seats, grouped by session start.")
    history = EnrolmentEvent.objects.filter(enrolment__session__in=sessions)
    report.period("Training waitlist entries", history.filter(to_status="waitlisted"), "recorded_at", "Recorded transitions into a training waitlist.")
    report.period("Training promotions", history.filter(from_status="waitlisted", to_status="confirmed"), "recorded_at",
                  "Recorded transitions from waitlisted to confirmed.")
    capacity_sessions = ctx.window(eligible.filter(enrolment_capacity__isnull=False), "starts_at")
    capacity = number(capacity_sessions.aggregate(total=Sum("enrolment_capacity"))["total"])
    report.metric("Configured training places", capacity, "Sum of current configured capacities for scheduled or completed session starts.")
    report.rate("Training capacity fill", enrolments.filter(session__in=capacity_sessions).count(), capacity,
                "Current confirmed places divided by current configured capacity on eligible sessions")
    report.breakdown("Confirmed training enrolments by sport", ctx.window(enrolments, "session__starts_at"), "session__batch__programme__sport__name")
    report.breakdown("Finalized programme participation", ctx.window(finalized_attendance(ctx).filter(status__in=["present", "late"]),
                     "enrolment__session__starts_at"), "enrolment__session__batch__programme__name")


def finalized_attendance(ctx):
    return TrainingAttendance.objects.filter(
        enrolment__session__in=training_scope(ctx).filter(status="completed", attendance_finalization__isnull=False),
        enrolment__status="confirmed")


def attendance(report, *, summary=False):
    ctx = report.ctx
    field = "enrolment__session__starts_at"
    rows = finalized_attendance(ctx)
    attended, _ = report.period("Finalized training participation", rows.filter(status__in=["present", "late"]), field,
                               "Present and late decisions on confirmed enrolments of completed, finalized sessions.", trend=True)
    if summary:
        return
    counts = {}
    for status in ("present", "late", "absent", "excused"):
        counts[status], _ = report.period(status.title(), rows.filter(status=status), field,
                                          "Current authoritative finalized attendance decision by session start.")
    report.rate("Attendance rate", attended, attended + counts["absent"], "Present and late divided by present, late and absent; excused excluded")
    report.rate("On-time share", counts["present"], attended, "Present divided by present and late")
    pending = training_scope(ctx).filter(status="completed", attendance_finalization__isnull=True)
    report.snapshot("Completed sessions awaiting finalization", pending, "Current backlog, outside finalized attendance figures.")
    report.breakdown("Finalized training participation by sport", ctx.window(rows.filter(status__in=["present", "late"]), field),
                     "enrolment__session__batch__programme__sport__name")


def equipment(report, *, summary=False):
    ctx = report.ctx
    stock = ctx.scoped(VenueEquipmentStock.objects.all(), "venue_id")
    if ctx.sport:
        stock = stock.filter(item__sports__slug=ctx.sport)
    rentals = EquipmentRental.objects.filter(stock__in=stock)
    report.period("Equipment loans initiated", rentals, "created_at", "Loan records created, including later cancellations.", trend=True)
    if summary:
        return
    report.period("Equipment loans issued", rentals, "issued_at", "Loans with physical issue recorded.")
    report.period("Equipment loans fully returned", rentals, "returned_at", "Loans with all issued units physically returned.")
    report.period("Partial-return actions", EquipmentAuditEvent.objects.filter(stock__in=stock, kind="rental_returned", new_state="issued"),
                  "recorded_at", "Recorded return actions that left the loan open.")
    report.period("Completed loans with damage", rentals.filter(damaged_returned_quantity__gt=0), "returned_at",
                  "Fully returned loans that recorded at least one damaged unit.")
    report.snapshot("Overdue equipment loans", rentals.filter(status="issued", due_at__lte=ctx.now), "Issued loans currently past due.")
    cases = EquipmentMaintenance.objects.filter(stock__in=stock)
    report.period("Maintenance opened", cases, "opened_at", "Recorded opening timestamp.")
    report.period("Maintenance cleared", cases, "cleared_at", "Recorded clearance timestamp.")
    report.snapshot("Unavailable individual assets", EquipmentAsset.objects.filter(stock__in=stock.filter(item__tracking_mode="individual",
                    is_active=True), operational_status__in=["issued", "damaged", "maintenance"]),
                    "Issued, damaged or held coded assets on active stock; retired assets excluded.")
    bulk = stock.filter(item__tracking_mode="bulk", is_active=True).annotate(held=F("maintenance_quantity") + F("damaged_quantity"))
    report.snapshot("Bulk units damaged or held", bulk, "Damaged and maintenance quantities on active bulk stock.", value_field="held")
    report.snapshot("Bulk units issued and outstanding", rentals.filter(stock__item__tracking_mode="bulk", stock__is_active=True,
                    status="issued").annotate(outstanding=F("issued_quantity") - F("returned_quantity")),
                    "Physically outstanding bulk quantity on active stock.", value_field="outstanding")
    report.breakdown("Equipment loans by category", ctx.window(rentals, "created_at"), "stock__item__category")
    report.limitations.append("Historical stock denominators are unavailable. Loan counts, individual assets and bulk units are separate measures.")


def events(report, *, summary=False):
    ctx = report.ctx
    events = event_scope(ctx)
    audit = EventAudit.objects.filter(event__in=events)
    completed = events.filter(pk__in=audit.filter(kind="complete").values("event_id"))
    rows = Registration.objects.filter(event__in=events)
    report.period("Event registrations created", rows, "created_at", "New durable event registration records; includes waitlisted and later cancelled records.")
    participation = rows.filter(checked_in_at__isnull=False, event__in=completed)
    report.period("Verified event participation", participation, "checked_in_at", "Recorded physical check-ins on explicitly completed events.", trend=True)
    if summary:
        return
    report.period("Published events", events, "published_at", "Event publication timestamp, including later cancellations.")
    report.period("Completed events", audit.filter(kind="complete"), "recorded_at", "Explicit authorized completion action.")
    report.period("Cancelled events", audit.filter(kind="cancel"), "recorded_at", "Explicit event cancellation action.")
    report.period("Event waitlist entries", audit.filter(kind="registration", current="waitlisted"), "recorded_at", "Recorded waitlist transitions, including repeat entries.")
    report.period("Event promotions", audit.filter(kind="registration", previous="waitlisted", current="confirmed"),
                  "recorded_at", "Recorded FIFO promotions.")
    confirmed = rows.filter(status="confirmed", event__in=events.filter(Q(status="scheduled") | Q(pk__in=completed.values("pk"))))
    report.period("Confirmed event registrations", confirmed, "event__starts_at", "Retained confirmed places on scheduled or completed events, by event start.")
    cohort = ctx.window(events.filter(Q(status="scheduled") | Q(pk__in=completed.values("pk"))), "starts_at")
    capacity = number(cohort.aggregate(total=Sum("capacity"))["total"])
    report.metric("Configured event places", capacity, "Current capacities for scheduled and completed events starting in the period.")
    report.rate("Event capacity fill", confirmed.filter(event__in=cohort).count(), capacity, "Retained confirmed places divided by configured capacity")
    eligible_attendance = rows.filter(event__in=ctx.window(completed, "starts_at"), status="confirmed")
    report.rate("Completed-event participation rate", eligible_attendance.filter(checked_in_at__isnull=False).count(),
                eligible_attendance.count(), "Verified check-ins among retained confirmed registrations of completed events starting in the period")
    report.breakdown("Confirmed event registrations by sport", ctx.window(confirmed, "event__starts_at"), "event__sport__name")
    report.breakdown("Verified event participation by sport", ctx.window(participation, "checked_in_at"), "event__sport__name")


def overview(report):
    for section in (memberships, financial, facilities, attendance, equipment, events):
        section(report, summary=True)


REPORTS = {name: globals()[name] for name in LABELS}
