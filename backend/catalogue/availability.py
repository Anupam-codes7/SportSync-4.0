from datetime import UTC, datetime, time, timedelta


def merge_periods(periods):
    merged = []
    for start, end in sorted(periods):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def operating_periods(facility, date):
    exception = facility.schedule_exceptions.filter(date=date).first()
    if exception:
        return [] if exception.opens_minute is None else [(exception.opens_minute, exception.closes_minute)]
    return merge_periods(facility.operating_periods.filter(weekday=date.weekday()).values_list(
        "opens_minute", "closes_minute",
    ))


def wall_instants(local_time, zone):
    """Map a wall boundary to zero, one or two real UTC instants."""
    candidates = set()
    for fold in (0, 1):
        instant = local_time.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == local_time:
            candidates.add(instant)
    return candidates


def interval_schedule_issue(facility, start, end, zone):
    """Use the same operating periods, closures and half-open boundaries as booking."""
    local_start = start.astimezone(zone).replace(tzinfo=None)
    local_end = end.astimezone(zone).replace(tzinfo=None)
    day = local_start.date()
    while day <= local_end.date():
        midnight = datetime.combine(day, time.min)
        first = max(local_start - midnight, timedelta())
        last = min(local_end - midnight, timedelta(days=1))
        if first < last and not any(
            timedelta(minutes=opens) <= first < last <= timedelta(minutes=closes)
            for opens, closes in operating_periods(facility, day)
        ):
            return "The facility is closed for part of this interval."
        if day == local_end.date():
            break
        day += timedelta(days=1)
    if facility.blocks.filter(starts_at__lt=end, ends_at__gt=start).exists():
        return "A facility closure or maintenance block overlaps this interval."
    return None


def schedule_slots(facility, date, zone, periods, now):
    midnight = datetime.combine(date, time.min)
    duration = timedelta(minutes=facility.slot_minutes)
    # Bound the query in UTC without assuming that local midnight exists.
    approximate = midnight.replace(tzinfo=UTC)
    blocks = list(facility.blocks.filter(
        starts_at__lt=approximate + timedelta(days=2), ends_at__gt=approximate - timedelta(days=1),
    ).values_list("starts_at", "ends_at"))
    slots = []
    for opens, closes in periods:
        for minute in range(opens, closes - facility.slot_minutes + 1, facility.slot_minutes):
            wall_start = midnight + timedelta(minutes=minute)
            ends = wall_instants(wall_start + duration, zone)
            for start in wall_instants(wall_start, zone):
                end = start + duration
                if start < now or end not in ends or any(start < stop and end > begin for begin, stop in blocks):
                    continue
                slots.append((start, end))
    return sorted(slots)
