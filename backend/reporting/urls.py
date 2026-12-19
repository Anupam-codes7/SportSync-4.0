import csv
from io import StringIO

from django.http import HttpResponse, JsonResponse
from django.urls import path

from accounts.security import api_error
from accounts.views import endpoint
from catalogue.models import Sport
from sports_events.models import Event
from commerce.models import MembershipLead

from .service import LABELS, MODULES, ROLE_LABELS, REPORTS, SPORT_MODULES, Report, ReportError, context

CSV_LIMIT = 3000


def safe_cell(value):
    if isinstance(value, str):
        if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")):
            return "'" + value
    return value


def csv_response(ctx, report):
    rows = [
        ["SportSync", LABELS[ctx.module], "Demonstration operational report"],
        ["Venue", ctx.venue.name if ctx.venue else "All venues", "Role", ROLE_LABELS[ctx.role]],
        ["From", str(ctx.first), "Through", str(ctx.last), "Time zone", ctx.zone.key],
        ["Previous from", str(ctx.previous_first), "Through", str(ctx.previous_last)],
        ["Generated at", ctx.now.isoformat(), "Sport", ctx.sport, "Category", ctx.category, "Status", ctx.status],
        ["Metric", "Value", "Unit", "Previous period", "Basis", "Definition"],
    ]
    rows.extend([m["label"], m["value"], m["unit"], m["previous"], m["basis"], m["definition"]] for m in report.metrics)
    for table in report.tables:
        rows.extend((["Breakdown", table["label"], table["unit"]], *table["rows"]))
    for series in report.series:
        rows.extend((["Daily series", series["label"], series["unit"]], *series["points"]))
    rows.extend(["Limitation", note] for note in report.limitations)
    if len(rows) > CSV_LIMIT:
        return api_error("export_limit", "Narrow the date range to export this report.", 400)
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerows([safe_cell(cell) for cell in row] for row in rows)
    response = HttpResponse("\ufeff" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="sportsync-{ctx.module}-{ctx.first}.csv"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


def exact_money(report):
    for metric in report.metrics:
        if metric["unit"] == "inr_minor":
            for field in ("value", "previous"):
                if metric[field] is not None:
                    metric[field] = str(metric[field])
    for table in report.tables:
        if table["unit"] == "inr_minor":
            for row in table["rows"]:
                row[1] = str(row[1])
    for series in report.series:
        if series["unit"] == "inr_minor":
            for row in series["points"]:
                row[1] = str(row[1])


@endpoint("GET", verified=True)
def analytics(request, payload, export=False):
    try:
        ctx = context(request.user, request.GET)
    except ReportError as error:
        return api_error("report_unavailable" if error.status != 400 else "invalid_report_filters", str(error), error.status)
    report = Report(ctx)
    report.limitations.append("Previous period is the immediately preceding interval with the same number of calendar dates. Current snapshots have no historical comparison.")
    if ctx.last == ctx.now.astimezone(ctx.zone).date():
        report.limitations.append("Today's activity is partial. Scheduled allocations can include future time within today.")
    REPORTS[ctx.module](report)
    if export:
        return csv_response(ctx, report)
    exact_money(report)
    return JsonResponse({
        "report": ctx.module, "title": LABELS[ctx.module], "role": ctx.role, "roleLabel": ROLE_LABELS[ctx.role],
        "venue": ctx.venue.slug if ctx.venue else "", "venueName": ctx.venue.name if ctx.venue else "All venues",
        "zone": ctx.zone.key, "from": ctx.first, "to": ctx.last, "previousFrom": ctx.previous_first,
        "previousTo": ctx.previous_last, "generatedAt": ctx.now, "sport": ctx.sport, "category": ctx.category, "status": ctx.status,
        "roles": [[role, ROLE_LABELS[role]] for role in ctx.roles],
        "reports": [[key, LABELS[key]] for key in MODULES[ctx.role]],
        "venues": [[venue.slug, venue.name] for venue in ctx.venues],
        "sports": list(Sport.objects.order_by("name").values_list("slug", "name")[:100]) if ctx.module in SPORT_MODULES else [],
        "categories": list(Event.Category.choices) if ctx.module == "events" else [],
        "statuses": list(MembershipLead.Status.choices) if ctx.module == "sales" else [],
        "metrics": report.metrics, "series": report.series, "tables": report.tables, "limitations": report.limitations,
    })


urlpatterns = [path("", analytics), path("export/", analytics, {"export": True})]
