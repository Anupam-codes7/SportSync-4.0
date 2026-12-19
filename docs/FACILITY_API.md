# Venue and facility API · Phase 2.2A–B

The public API uses read-only JSON under `/api/v1/`. Details return 404 for records outside public scope. An eligible facility is active and published under a published venue. Sports arrays contain only published sports. The local synthetic venue and its facilities are labelled and excluded outside the isolated local environment.

| Relative route | Response |
| --- | --- |
| `GET venues/` | Paginated `venues` array |
| `GET venues/{venue}/` | Venue with slug, name, description, timeZone, isSynthetic and sports |
| `GET facilities/` | Paginated `facilities` array with optional `venue`, `sport` and `type` filters |
| `GET venues/{venue}/facilities/` | Facility list scoped to a published venue. Accepts `sport` and `type`. |
| `GET venues/{venue}/facilities/{facility}/` | Facility detail |
| `GET venues/{venue}/facilities/{facility}/availability/?date=YYYY-MM-DD` | Venue-local date, capacity, effective hours and schedule-eligible slots |
| `GET venues/{venue}/facilities/{facility}/booking-availability/?date=YYYY-MM-DD` | Schedule slots with committed occupancy, booking policy eligibility and current bookability. [Reservation API](RESERVATION_API.md) |

List responses include `count`, `next` and `previous`. The default `limit` is 24 and the maximum is 50. `offset` supports paging. Types are `pitch`, `court`, `pool`, `track` and `other`. Invalid filter and date values return HTTP 400 with field errors. Availability accepts venue-local today through 90 days ahead, inclusive. Unusable venue time-zone configuration returns 503.

The shared facility payload includes slug, name, venue, description, type, participantCapacity, bookableUnits, slotMinutes, amenities, timeZone, isSynthetic, sports, operatingHours and nullable image/imageAlt. Venue-level sports preserve the original venue association. Facility-level sports are independently selected. Image and alt must be supplied together. The synthetic fixtures have no claimed venue photography. The gallery can use an explicit placeholder until approved facility imagery exists. [Representative responses](fixtures/facility-api.json)

## Scheduling and data integrity

- The existing Venue and Sport records remain authoritative. Facility slugs are unique within a venue. Model and database rules enforce positive participant capacity, a slot duration of 5–240 minutes, supported facility and block types, and valid window bounds. Each facility represents one independently bookable resource. Model separate courts or lanes as individual facilities when they can be reserved separately.
- Weekly hours use local minutes after midnight with Monday at weekday 0 and 1440 as end of day. Split overnight schedules at midnight. Merge overlapping or adjacent windows before anchoring slot boundaries to the start of each resulting period.
- One date exception replaces the entire weekly day with a replacement window or closure. UTC maintenance and closure blocks take precedence. A block excludes any intersecting slot. Intervals are half-open `[start, end)`, so touching endpoints do not overlap. Past starts and partial slots are omitted.
- Slots include UTC `startsAt` and `endsAt` plus local `localStartsAt` and `localEndsAt` with offsets. During DST, nonexistent wall boundaries are omitted. A repeated wall time can produce distinct UTC slots when both boundaries map to the configured real duration. The interface should include the offset when presenting repeated local times.
- `effectiveHours` reflects the weekly or exception windows. `status` is `closed` for a day with no windows, `no_slots` when windows have no eligible slots, or `available` when slots exist. The original response mode is `schedule_only`. Both feeds are advisory. The booking write revalidates UTC boundaries and enforces occupancy under lock.
- Venue/facility publication and schedules are edited through the gated Django admin by platform superusers. Venue role grants and ordinary Django staff permissions confer no mutation authority on this inventory. Changes that would invalidate an outstanding reservation are rejected. Public responses omit block records and internal maintenance notes.

On the isolated local database, run `& ./.venv/Scripts/python.exe tools/local_mysql.py manage runtime seed_demo_facilities` after the catalogue migration and editorial sport import. The command creates a synthetic venue with a football pitch, badminton court, pool and track. Newly created fixtures receive weekday and Saturday hours, a holiday, reduced hours and a maintenance block relative to the seed date. Repeated runs leave existing fixture edits and schedules intact.
