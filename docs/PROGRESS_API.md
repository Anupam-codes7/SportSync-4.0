# Athlete progress and achievements

The progress hub at `/account/progress` and Album Rail at `/account/achievements` are private. The server uses the verified session owner and accepts no customer selector. Only verified eligible customers can read their progress. Venue staff continue to use scoped coaching rosters for operational access. The public Athlete Pass verification exposes no progress data.

| GET under `/api/v1/progress/me/` | Response |
| --- | --- |
| `/` | Participation totals, attendance decisions, sports, programmes, weekly and monthly counts, longest streak, achievements, the six most recent membership records and up to eight verified check-ins from completed events, displayed separately. |
| `timeline/` | Up to 20 finalized training decisions ordered by venue-local session date and record ID. Continue using the returned `before` cursor. |
| `achievements/` | Active definitions and own current progress, state and recorded milestone evidence. |
| `achievements/{slug}/` | Own achievement detail and up to 30 latest eligibility and evidence events with the supporting records retained at each event. |

Participation requires a confirmed enrolment, completed session, finalized roster and a current decision of present or late. Absences and excusals appear separately. Waitlists, cancelled sessions and enrolments, unmarked participation and unfinalized rosters are excluded. Facility reservations do not enter participation totals. The interface displays counts and uses no attendance percentage. Distinct sports and programmes use their database IDs. Each session contributes the venue-local date stored with that session. Dates from different venues share the same Monday-start calendar buckets. The consistency rule uses the longest sequence of consecutive participation weeks. Period charts show the latest 12 populated buckets.

The ten version-one achievements use fixed server rules. First Move, Getting Started, Momentum, Dedicated Athlete, Training Veteran and Century Club require 1, 5, 10, 25, 50 and 100 attended sessions. On the Clock requires five present decisions. Consistency Champion requires four consecutive weeks. Multi-Sport Explorer and Versatile Athlete require three and five distinct sports. Rarity is an editorial label.

An additive migration creates definitions, one award row per customer and definition, and append-only award events. The events preserve the rule version and supporting attendance revisions. Evaluation locks the customer row in a separate transaction, derives counts from operational records and appends events for new awards, invalidation, requalification and changed evidence. Requalification keeps the original earned timestamp. Completed rosters can be amended only through the existing venue-admin correction workflow with explicit amendment, fresh authentication, a reason and matching revision. The original finalization and attendance revisions are kept.

After finalized attendance is committed, the system promptly reconciles affected customers. An evaluation error cannot roll back attendance. A subsequent progress read or the idempotent `seed_achievements` command reconciles eligibility before displaying medals. Run the command through the existing isolated database helper. It uses stable definition identifiers and existing attendance, and never grants fixture awards directly. Album Rail uses authored SVG badges, scroll snapping, mouse drag, native touch scrolling and keyboard controls with reduced-motion styling.
