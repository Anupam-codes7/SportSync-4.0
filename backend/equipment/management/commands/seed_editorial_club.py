from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import User, VenueRoleAssignment
from catalogue.models import Sport, Venue
from coaching.models import CoachProfile, TrainingProgramme
from equipment.models import EquipmentAsset, EquipmentItem, VenueEquipmentStock


@dataclass(frozen=True)
class Kit:
    name: str
    category: str
    use: str
    individual: bool = False


KITS = {
    "athletics": [Kit("Relay baton", "Track equipment", "Practise exchanges in the changeover zone."), Kit("Low training hurdle", "Coaching aids", "Set low step-over drills for rhythm and coordination."), Kit("Starting blocks", "Track equipment", "Rehearse sprint starts on a suitable track.", True)],
    "football": [Kit("Size 5 practice football", "Balls", "For controlled passing and first-touch drills."), Kit("Training bib set", "Team practice", "Separate sides in small-sided games."), Kit("Agility ladder", "Coaching aids", "Lay flat for warm-up footwork patterns.")],
    "badminton": [Kit("Balanced club racquet", "Racquets", "An even balance for practising clears and drives.", True), Kit("Short-court marker set", "Court accessories", "Mark service targets without fixing anything to the floor."), Kit("Multi-shuttle collection basket", "Coaching aids", "Collect shuttlecocks between feeding repetitions.")],
    "swimming": [Kit("Foam kickboard", "Pool training", "Supports kick drills under pool supervision."), Kit("Pull buoy", "Pool training", "For supervised arm-stroke practice."), Kit("Short swim-fins pair", "Pool training", "For coached kick and body-position drills.")],
    "cricket": [Kit("Tennis-ball cricket bat", "Bats and sticks", "For soft-ball timing and placement practice.", True), Kit("Spring-base practice stumps", "Field accessories", "Set a portable wicket for throw-down drills."), Kit("Soft practice cricket ball", "Balls", "For controlled catching and fielding repetitions."), Kit("Batting tee", "Coaching aids", "Set a stationary ball for controlled swing practice.")],
    "basketball": [Kit("Indoor practice basketball", "Balls", "Use for dribbling, passing and shooting on an indoor court."), Kit("Two-colour scrimmage bibs", "Team practice", "Identify teams and neutral players during a drill."), Kit("Flat shooting station markers", "Court accessories", "Set spacing for shooting and passing stations.")],
    "volleyball": [Kit("Indoor training volleyball", "Balls", "Use in supervised passing and serving practice."), Kit("Portable target mat", "Court accessories", "Mark a landing target for controlled serves."), Kit("Rotation marker set", "Coaching aids", "Identify court positions during rotation drills.")],
    "hockey": [Kit("Field hockey practice stick", "Bats and sticks", "Use on a suitable surface for controlled dribbling.", True), Kit("Soft hockey training ball", "Balls", "Set up low-speed ball-control exercises."), Kit("Slalom gate set", "Coaching aids", "Mark a closed, supervised stickwork lane.")],
    "kabaddi": [Kit("Kabaddi raid-zone markers", "Court accessories", "Set practice raid and retreat boundaries."), Kit("Raid drill bibs", "Team practice", "Identify raiders and defenders for non-contact walkthroughs."), Kit("Low footwork ladder", "Coaching aids", "Practise controlled changes of direction.")],
    "tennis": [Kit("Club tennis racquet", "Racquets", "For supervised rally and serve practice.", True), Kit("Ball collection hopper", "Coaching aids", "Collect balls between short feeding drills."), Kit("Tennis target discs", "Court accessories", "Place slim visual targets beyond the service line.")],
    "table-tennis": [Kit("All-round table tennis paddle", "Racquets", "Practise controlled push, block and drive strokes.", True), Kit("Training-ball basket", "Coaching aids", "Keeps practice balls grouped during feeding drills."), Kit("Clip-on practice net", "Court accessories", "For use with compatible tables under staff guidance.", True)],
    "squash": [Kit("Club squash racquet", "Racquets", "Use for length and placement drills on court.", True), Kit("Warm-up squash ball", "Balls", "For controlled warm-up rallies."), Kit("Squash target discs", "Coaching aids", "Mark movement stations outside the active rally area.")],
    "pickleball": [Kit("Textured practice paddle", "Racquets", "For dink, volley and serve practice.", True), Kit("Indoor pickleball", "Balls", "A perforated ball for controlled indoor rallies."), Kit("Kitchen-line markers", "Court accessories", "Mark the non-volley zone for practice.")],
    "water-polo": [Kit("Water polo practice ball", "Balls", "For supervised passing and grip drills in a suitable pool."), Kit("Poolside target discs", "Pool training", "Mark dry-land throwing stations."), Kit("Water polo ball mesh carrier", "Pool training", "Carry reusable training balls between stations.")],
    "boxing": [Kit("Boxing focus mitt pair", "Coaching aids", "Holder-led target work for controlled non-contact practice.", True), Kit("Boxing skipping rope", "Conditioning", "Use for footwork and conditioning warm-ups."), Kit("Boxing stance markers", "Coaching aids", "Mark stance and pivot positions for shadow drills.")],
    "karate": [Kit("Karate kick shield", "Coaching aids", "Holder-led controlled target practice.", True), Kit("Kata alignment markers", "Court accessories", "Mark starting position and direction changes."), Kit("Karate warm-up mat", "Conditioning", "For stretching and warm-up use.")],
    "taekwondo": [Kit("Double kick paddle", "Coaching aids", "For supervised timing and placement drills.", True), Kit("Taekwondo floor discs", "Court accessories", "Mark distance and foot placement."), Kit("Mobility band", "Conditioning", "For light coached mobility exercises.")],
    "judo": [Kit("Judo grip trainer", "Coaching aids", "Practice hand placement using a fabric grip aid."), Kit("Ukemi drill markers", "Court accessories", "Mark staging points outside the landing area."), Kit("Judo movement bibs", "Team practice", "Identify groups for coached movement stations.")],
    "wrestling": [Kit("Wrestling stance markers", "Coaching aids", "Set positions for controlled stance and motion drills."), Kit("Light conditioning band", "Conditioning", "Use for a supervised warm-up."), Kit("Wrestling drill bibs", "Team practice", "Separate groups at coached technique stations.")],
    "gym-fitness": [Kit("Four-kilogram kettlebell", "Conditioning", "For coached foundational lifting patterns.", True), Kit("Light resistance band", "Conditioning", "For controlled resistance and mobility work."), Kit("Short foam roller", "Conditioning", "For warm-up and cool-down mobility sessions.")],
    "yoga": [Kit("Textured practice mat", "Conditioning", "An individual surface for standing and floor poses.", True), Kit("Foam yoga block", "Conditioning", "Provide adjustable hand support for selected poses."), Kit("Cotton yoga strap", "Conditioning", "Use for assisted mobility within a comfortable range.")],
    "gymnastics": [Kit("Floor sequence markers", "Coaching aids", "Lay out a supervised floor progression."), Kit("Light mobility stick", "Conditioning", "For controlled shoulder warm-up and alignment exercises."), Kit("Landing-position discs", "Coaching aids", "Mark positions for coached low-impact movement patterns.")],
    "archery": [Kit("Recurve grip trainer", "Coaching aids", "Practise hand position without a bowstring or projectile."), Kit("Draw alignment band", "Conditioning", "For coached dry-land alignment, away from a shooting line."), Kit("Stance position markers", "Field accessories", "Mark the stance used in supervised dry practice.")],
    "chess": [Kit("Roll-up chess set", "Playing sets", "Includes board and pieces for practice games.", True), Kit("Digital practice chess clock", "Playing sets", "Use for time-control practice and club games.", True), Kit("Chess position cards", "Coaching aids", "Set up short endgame and tactics exercises.")],
}

COACHES = [
    ("Meera Kulkarni", "athletics", "Relay handovers and sprint rhythm"),
    ("Ayaan Sheikh", "football", "First touch and small-sided decision making"),
    ("Ishita Menon", "badminton", "Split-step recovery and clear placement"),
    ("Devika Rao", "swimming", "Breathing rhythm and freestyle alignment"),
    ("Nandini Bedi", "cricket", "Soft-ball batting timing and fielding"),
    ("Lalnunpuii Sailo", "basketball", "Passing angles and controlled layups"),
    ("Sreelakshmi Nair", "volleyball", "Platform control and court rotation"),
    ("Rohan Desai", "tennis", "Short-court rally placement"),
    ("Pooja Agarwal", "table-tennis", "Push, block and drive fundamentals"),
    ("Imran Mirza", "squash", "Length, recovery and safe court movement"),
    ("Anjali Shukla", "pickleball", "Dink placement and non-volley-zone movement"),
    ("Ritu Dahiya", "boxing", "Non-contact stance, rhythm and mitt drills"),
    ("Kavya Bhat", "karate", "Stance changes and kata alignment"),
    ("Tenzin Dolma", "taekwondo", "Balance and controlled kicking distance"),
    ("Arjun Das", "judo", "Breakfall fundamentals and grip placement"),
    ("Sakshi Pawar", "wrestling", "Stance, level changes and controlled movement"),
    ("Vikram Fernandes", "gym-fitness", "Foundational lifting and movement quality"),
    ("Leela Iyer", "yoga", "Steady breathing and comfortable mobility"),
    ("Sanjana Soren", "archery", "Dry-practice alignment and grip preparation"),
    ("Neel Chatterjee", "chess", "Endgame planning and time-control practice"),
]


def ref(kind, slug):
    return uuid5(NAMESPACE_URL, f"sportsync.local/editorial/{kind}/{slug}")


class Command(BaseCommand):
    help = "Add the local multi-sport demonstration catalogue, without altering existing operations."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.IDENTITY_LOCAL_ENABLED:
            raise CommandError("The editorial seed requires the isolated local environment.")
        venue = Venue.objects.filter(slug="demo-velocity-arena", is_synthetic=True, is_published=True).first()
        actor = User.objects.filter(email="attendance-seed@coaching.sportsync.test", venue_roles__venue=venue,
                                    venue_roles__role="admin").first()
        sports = Sport.objects.filter(is_published=True).in_bulk(field_name="slug")
        if not venue or not actor or not KITS.keys() <= sports.keys():
            raise CommandError("Seed the local sports, venue and synthetic staff actor first.")
        kit_count = coach_count = programme_count = 0
        for slug, items in KITS.items():
            for kit in items:
                key = slugify(kit.name)
                reference = ref("equipment", key)
                if EquipmentItem.objects.filter(reference=reference, is_synthetic=True).exists():
                    continue
                item = EquipmentItem.objects.create(reference=reference, slug="club-demo-" + key, name=kit.name,
                    category=kit.category, tracking_mode="individual" if kit.individual else "bulk",
                    description=kit.use, status="published", is_synthetic=True,
                    specifications=[{"label": "Discipline", "value": sports[slug].name},
                                    {"label": "Use", "value": "Supervised practice"}])
                item.sports.add(sports[slug])
                stock = VenueEquipmentStock.objects.create(item=item, venue=venue, total_quantity=2 if kit.individual else 6)
                if kit.individual:
                    EquipmentAsset.objects.bulk_create([
                        EquipmentAsset(stock=stock, asset_code=f"ED-{reference.hex[:10]}-{index}",
                                       condition="good", is_synthetic=True) for index in (1, 2)
                    ])
                kit_count += 1
        supported = set(venue.sports.values_list("slug", flat=True))
        for name, slug, focus in COACHES:
            if slug not in supported:
                continue
            key = slugify(name)
            reference = ref("coach", key)
            if CoachProfile.objects.filter(reference=reference, is_synthetic=True).exists():
                continue
            given, family = name.split(" ", 1)
            user = User.objects.create_user(f"{key}@editorial.sportsync.test", first_name=given, last_name=family,
                                            email_verified_at=timezone.now())
            VenueRoleAssignment.objects.create(user=user, venue=venue, role="coach", granted_by=actor)
            coach = CoachProfile.objects.create(reference=reference, user=user, display_name=name,
                primary_sport=sports[slug], experience_years=0, focus=focus,
                biography=f"{name} is a demonstration coach for {sports[slug].name.lower()}. The profile illustrates a session focused on {focus.lower()}.",
                philosophy="Introduce one movement at a time, practise it under control, then apply it in a short drill.",
                status="published", is_synthetic=True)
            coach.venues.add(venue)
            programme = TrainingProgramme.objects.create(reference=ref("programme", key), name=focus, sport=sports[slug],
                venue=venue, level="beginner", duration_minutes=45, description=f"A demonstration programme for {focus.lower()}.",
                objectives=f"Explore {focus.lower()} through a warm-up, guided practice and a short review.",
                audience="Beginners and returning athletes", status="published", is_synthetic=True)
            programme.coaches.add(coach)
            coach_count += 1
            programme_count += 1
        self.stdout.write(f"Added {kit_count} equipment items, {coach_count} coaches and {programme_count} programmes.")
