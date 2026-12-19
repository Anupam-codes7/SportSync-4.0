from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers

from .models import Facility, Sport


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict) and data.keys() - self.fields.keys():
            raise serializers.ValidationError("Send only supported fields.")
        return super().to_internal_value(data)


class WeeklyHours(StrictSerializer):
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    opens = serializers.IntegerField(min_value=0, max_value=1439)
    closes = serializers.IntegerField(min_value=1, max_value=1440)

    def validate(self, values):
        if values["opens"] >= values["closes"]:
            raise serializers.ValidationError("Closing time must be after opening time.")
        return values


class FacilityForm(StrictSerializer):
    clientKey = serializers.RegexField(r"^[0-9a-f]{32}$", required=False)
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=400, allow_blank=True, default="")
    type = serializers.ChoiceField(Facility.Type.values)
    setting = serializers.ChoiceField(["indoor", "outdoor", "mixed"])
    capacity = serializers.IntegerField(min_value=1, max_value=10000)
    slotMinutes = serializers.IntegerField(min_value=5, max_value=240)
    published = serializers.BooleanField(default=True)
    sports = serializers.ListField(child=serializers.SlugField(max_length=50), min_length=1, max_length=50)
    hours = WeeklyHours(many=True, max_length=28)

    def validate(self, values):
        days = {}
        for row in sorted(values["hours"], key=lambda item: (item["weekday"], item["opens"])):
            weekday, opens, closes = row["weekday"], row["opens"], row["closes"]
            if opens < days.get(weekday, 0):
                raise serializers.ValidationError({"hours": "Weekly periods cannot overlap."})
            days[weekday] = closes
        if values["published"] and not any(row["closes"] - row["opens"] >= values["slotMinutes"] for row in values["hours"]):
            raise serializers.ValidationError({"hours": "A published facility needs at least one full slot."})
        return values


class ClosureForm(StrictSerializer):
    date = serializers.DateField()
    kind = serializers.ChoiceField(["closure", "maintenance", "special_hours"])
    opens = serializers.IntegerField(required=False, min_value=0, max_value=1439)
    closes = serializers.IntegerField(required=False, min_value=1, max_value=1440)

    def validate(self, values):
        if values["date"] > date(2100, 1, 1):
            raise serializers.ValidationError({"date": "Choose a date on or before 1 January 2100."})
        opens, closes = values.get("opens"), values.get("closes")
        if values["kind"] == "special_hours" and (opens is None or closes is None or opens >= closes):
            raise serializers.ValidationError({"opens": "Enter opening and closing times in order."})
        return values


class ApplicationFacilityForm(FacilityForm):
    exceptions = ClosureForm(many=True, max_length=28, default=list)

    def validate(self, values):
        values = super().validate(values)
        dates = [row["date"] for row in values["exceptions"]]
        if len(set(dates)) != len(dates):
            raise serializers.ValidationError({"exceptions": "Enter at most one exception per date."})
        return values


class ClubProfileForm(StrictSerializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=1200)
    email = serializers.EmailField(max_length=254)
    phone = serializers.RegexField(r"^[+0-9() -]{7,25}$", max_length=25)
    address = serializers.CharField(max_length=240)
    city = serializers.CharField(max_length=90)
    locality = serializers.CharField(max_length=90, allow_blank=True, default="")
    state = serializers.CharField(max_length=90)
    pin = serializers.CharField(max_length=15)
    country = serializers.CharField(max_length=60)
    timeZone = serializers.CharField(max_length=64)
    sports = serializers.ListField(child=serializers.SlugField(max_length=50), min_length=1, max_length=50)

    def validate_timeZone(self, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Enter a valid IANA timezone.") from None
        return value

    def validate(self, values):
        if values.get("country", "").casefold() == "india":
            pin = values.get("pin", "")
            if len(pin) != 6 or not pin.isascii() or not pin.isdecimal():
                raise serializers.ValidationError({"pin": "Enter a six-digit Indian PIN code."})
        return values


class ApplicationForm(ClubProfileForm):
    legalName = serializers.CharField(max_length=120)
    ownerName = serializers.CharField(max_length=120)
    ownerPhone = serializers.RegexField(r"^[+0-9() -]{7,25}$", max_length=25)
    facilities = ApplicationFacilityForm(many=True, min_length=1, max_length=12)

    def validate(self, values):
        values = super().validate(values)
        keys = [row["clientKey"] for row in values["facilities"] if row.get("clientKey")]
        if len(keys) != len(set(keys)):
            raise serializers.ValidationError({"facilities": "Every facility must have a distinct draft reference."})
        return values


def validate_draft_shape(draft):
    """Allow incomplete drafts while keeping JSON safe to render on resume."""
    form = ApplicationForm()
    if not isinstance(draft, dict) or draft.keys() - form.fields.keys():
        raise serializers.ValidationError("Send only supported draft fields.")
    for key, value in draft.items():
        if key == "sports":
            if not isinstance(value, list) or len(value) > 50 or not all(isinstance(item, str) and len(item) <= 50 for item in value):
                raise serializers.ValidationError({"sports": "Choose a valid sports list."})
        elif key == "facilities":
            if not isinstance(value, list) or len(value) > 12:
                raise serializers.ValidationError({"facilities": "Save up to 12 facilities in one application."})
            for row in value:
                if not isinstance(row, dict):
                    raise serializers.ValidationError({"facilities": "Enter valid facility details."})
                defaults = {"name": "Draft facility", "published": False, "sports": ["draft"], "hours": [],
                            "type": "other", "setting": "mixed", "capacity": 1, "slotMinutes": 60}
                if "sports" in row and not isinstance(row["sports"], list):
                    raise serializers.ValidationError({"sports": "Choose a valid sports list."})
                facility = ApplicationFacilityForm(data={
                    **defaults, **row, "name": row.get("name") or "Draft facility",
                    "published": False, "sports": row.get("sports") or ["draft"],
                })
                facility.is_valid(raise_exception=True)
                if "published" in row and type(row["published"]) is not bool:
                    raise serializers.ValidationError({"published": "Choose a valid publication state."})
        elif not isinstance(value, str) or len(value) > form.fields[key].max_length:
            raise serializers.ValidationError({key: "Enter a valid draft value."})


def resolve_sports(slugs):
    rows = list(Sport.objects.filter(slug__in=slugs, is_published=True))
    if {row.slug for row in rows} != set(slugs):
        raise serializers.ValidationError({"sports": "Select only currently published sports."})
    return rows
