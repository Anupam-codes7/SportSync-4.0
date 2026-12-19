from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User, VenueRoleAssignment
from catalogue.models import Facility, Sport, Venue

from coaching.models import CoachProfile, TrainingProgramme
from coaching.records import save_coach, save_programme


FIXTURES = (
    {
        "key": "anika-raval", "name": "Anika Raval", "sport": "football", "extra": ["athletics"], "years": 11,
        "image": "football-discovery", "bio": "Anika builds small-sided practice around scanning, first touch and clear decisions under pressure.",
        "focus": "Receiving on the half-turn, supporting angles and transition play.",
        "philosophy": "Give players several ways to solve the same problem, then let the game tell them which one works.",
        "qualification": "Applied Team Coaching · demonstration record",
        "programme": "First Touch Under Pressure", "level": "intermediate", "duration": 75, "facility": "football-pitch",
        "description": "Progress from paired receiving drills to small-sided games with changing space and pressure.",
        "objectives": "Scan before receiving, choose a first touch and create a supporting angle after passing.",
        "audience": "Adult recreational footballers with basic passing and receiving experience.",
    },
    {
        "key": "farid-sequeira", "name": "Farid Sequeira", "sport": "badminton", "extra": ["tennis"], "years": 7,
        "image": "badminton-discovery", "bio": "Farid works with court-sport beginners and club players on rally construction and efficient movement.",
        "focus": "Split-step timing, recovery footwork and neutral rallies.",
        "philosophy": "Build one reliable pattern at a time and keep enough space in practice for exploration.",
        "qualification": "Racquet Movement and Coaching · demonstration record",
        "programme": "Rally Foundations", "level": "beginner", "duration": 60, "facility": "badminton-court",
        "description": "Use predictable feeds and cooperative rallies to connect racket preparation and movement.",
        "objectives": "Recover to base after each feed and play a controlled clear from both back corners.",
        "audience": "Adults learning badminton or returning after a long break.",
    },
    {
        "key": "mira-deshane", "name": "Mira Deshane", "sport": "swimming", "extra": [], "years": 15,
        "image": "swimming-catalogue", "bio": "Mira develops repeatable freestyle technique for adult swimmers preparing for longer pool efforts.",
        "focus": "Breathing rhythm, body position and stroke economy.",
        "philosophy": "Use a simple cue, make room for feedback and build pace only after the movement holds.",
        "qualification": "Adult Aquatic Coaching · demonstration record",
        "programme": "Freestyle Efficiency", "level": "advanced", "duration": 90, "facility": "swimming-pool",
        "description": "Alternate technique blocks with repeat efforts to check whether stroke changes hold as the workload rises.",
        "objectives": "Keep a consistent breathing pattern and use stroke counts to compare effort at two repeatable paces.",
        "audience": "Confident adult lap swimmers who can already sustain freestyle over multiple lengths.",
    },
    {
        "key": "elias-navar", "name": "Elias Navar", "sport": "athletics", "extra": ["football"], "years": 9,
        "image": "athletics-detail", "bio": "Elias adapts acceleration and pacing drills for adult runners and team-sport athletes with different movement needs.",
        "focus": "Acceleration cues, effort control and adaptable warm-ups.",
        "philosophy": "Set an individual starting point and adapt drills around the athlete’s goals, equipment and feedback.",
        "qualification": "Adaptive Practice Design · demonstration record",
        "programme": "Track Movement Lab", "level": "all_levels", "duration": None, "facility": "athletics-track",
        "description": "Explore pace changes and short accelerations through adaptable track drills and effort-based practice.",
        "objectives": "Identify a repeatable warm-up and select a pacing cue for easy and fast efforts.",
        "audience": "Adult track newcomers and returning athletes, including athletes using adaptive equipment.",
    },
)


def reference(kind, key):
    return uuid5(NAMESPACE_URL, f"sportsync.local/coaching/{kind}/{key}")


class Command(BaseCommand):
    help = "Add fixed synthetic coach and programme records to the local demo venue."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("Coaching fixtures require the isolated local environment.")
        self.seed_coaching()

    def seed_coaching(self):
        venue = Venue.objects.filter(slug="demo-velocity-arena", is_synthetic=True, is_published=True).first()
        if venue is None:
            raise CommandError("Create the synthetic Velocity Arena venue before adding coaching fixtures.")
        sports = {sport.slug: sport.pk for sport in Sport.objects.filter(is_published=True)}
        coach_count = programme_count = 0
        for fixture in FIXTURES:
            key = fixture["key"]
            coach_ref = reference("coach", key)
            coach = CoachProfile.objects.filter(reference=coach_ref, is_synthetic=True).first()
            sport_id = sports.get(fixture["sport"])
            extras = [sports.get(slug) for slug in fixture["extra"]]
            facility = Facility.objects.filter(venue=venue, slug=fixture["facility"], is_published=True, is_active=True).first()
            if not sport_id or not all(extras) or not facility:
                raise CommandError("Import the editorial sports and seed the demo facilities before adding coaching fixtures.")
            if coach is None:
                email = key + "@coaching.sportsync.test"
                if User.objects.filter(email=email).exists() or CoachProfile.objects.filter(reference=coach_ref).exists():
                    raise CommandError("A coaching fixture identity is already in use.")
                first, last = fixture["name"].split(maxsplit=1)
                user = User.objects.create_user(email, first_name=first, last_name=last, email_verified_at=timezone.now())
                VenueRoleAssignment.objects.create(user=user, venue=venue, role=VenueRoleAssignment.Role.COACH, granted_by=user)
                coach = CoachProfile(reference=coach_ref, user=user, is_synthetic=True)
                save_coach(coach, {
                    "displayName": fixture["name"], "portrait": "/media/editorial/" + fixture["image"] + ".webp",
                    "biography": fixture["bio"], "experienceYears": fixture["years"], "primarySport": sport_id,
                    "specializations": extras, "venues": [venue.pk], "qualifications": [{"title": fixture["qualification"]}],
                    "focus": fixture["focus"], "philosophy": fixture["philosophy"], "status": "published",
                }, {venue.pk})
                coach_count += 1
            programme_ref = reference("programme", key)
            existing = TrainingProgramme.objects.filter(reference=programme_ref).first()
            if existing is not None:
                if not existing.is_synthetic:
                    raise CommandError("A coaching programme fixture reference is already in use.")
                continue
            if coach.status != "published":
                continue
            programme = TrainingProgramme(reference=programme_ref, venue=venue, is_synthetic=True)
            save_programme(programme, {
                "name": fixture["programme"], "sport": sport_id, "description": fixture["description"],
                "objectives": fixture["objectives"], "audience": fixture["audience"], "level": fixture["level"],
                "durationMinutes": fixture["duration"], "coaches": [coach.pk], "facilities": [facility.pk],
                "status": "published",
            })
            programme_count += 1
        self.stdout.write(f"Created {coach_count} synthetic coaches and {programme_count} synthetic programmes.")
