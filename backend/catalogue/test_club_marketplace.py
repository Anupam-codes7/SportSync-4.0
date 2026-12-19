import time
from datetime import timedelta, timezone as utc
from io import BytesIO
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from accounts.models import User, VenueRoleAssignment
from memberships.models import MembershipPlanVersion
from reservations.models import Reservation

from .models import ClubApplication, Facility, Sport, Venue


OWNER = "/api/v1/club-owner/"
REVIEW = "/api/v1/club-review/"
PUBLIC = "/api/v1/clubs/"
PASSWORD = "phase11-fixture-A1!"
IST = ZoneInfo("Asia/Kolkata")


def facility():
    return {"name": "Centre court", "description": "", "type": "court", "setting": "indoor",
            "capacity": 6, "slotMinutes": 60, "published": True, "sports": ["badminton"],
            "hours": [{"weekday": day, "opens": 480, "closes": 1200} for day in range(7)]}


def profile(name):
    return {"name": name, "ownerName": "Demo Proprietor", "legalName": name, "ownerPhone": "+91 1234567890",
            "description": "Indoor courts and community games.", "email": "desk@example.test", "phone": "+91 1234567891",
            "address": "12 Test Road", "locality": "Fixture district", "city": "Pune", "state": "Maharashtra",
            "pin": "411001", "country": "India", "timeZone": "Asia/Kolkata", "sports": ["badminton"],
            "facilities": [facility()]}


def send(client, path, data, method="post", **headers):
    return getattr(client, method)(path, data, content_type="application/json", **headers)


def image():
    stream = BytesIO()
    Image.new("RGB", (40, 30), "lightblue").save(stream, "PNG")
    return SimpleUploadedFile("club.png", stream.getvalue(), content_type="image/png")


class ClubMarketplaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        cls.sport = Sport.objects.create(slug="badminton", name="Badminton", category="Racket", is_published=True)
        cls.owner_a = User.objects.create_user("owner-a@example.test", PASSWORD, email_verified_at=now)
        cls.owner_b = User.objects.create_user("owner-b@example.test", PASSWORD, email_verified_at=now)
        cls.staff = User.objects.create_user("staff@example.test", PASSWORD, email_verified_at=now)
        cls.athlete = User.objects.create_user("athlete@example.test", PASSWORD, email_verified_at=now)
        cls.other_athlete = User.objects.create_user("other-athlete@example.test", PASSWORD, email_verified_at=now)
        cls.reviewer = User.objects.create_superuser("reviewer@example.test", PASSWORD, email_verified_at=now)
        cls.legacy = Venue.objects.create(slug="legacy-arena", name="Legacy arena", is_published=True)

    def login(self, user):
        browser = Client()
        browser.force_login(user)
        browser.get("/api/v1/auth/session/")
        return browser

    def proof(self, browser):
        response = send(browser, "/api/v1/auth/reauthenticate/", {"password": PASSWORD})
        self.assertEqual(response.status_code, 204)

    def start(self, actor, name):
        browser = self.login(actor)
        response = send(browser, OWNER + "applications/", {})
        self.assertEqual(response.status_code, 201, response.json())
        app = response.json()
        path = OWNER + f"applications/{app['reference']}/"
        data = profile(name)
        data["facilities"][0]["clientKey"] = "1" * 32
        saved = send(browser, path, {"version": app["version"], "draft": data}, method="patch")
        self.assertEqual(saved.status_code, 200, saved.json())
        return browser, saved.json()

    def review(self, app, action, *, browser=None, reason=""):
        browser = browser or self.login(self.reviewer)
        self.proof(browser)
        return send(browser, REVIEW + f"{app['reference']}/",
                    {"action": action, "version": app["version"], "note": reason})

    def submit(self, browser, app):
        response = send(browser, OWNER + f"applications/{app['reference']}/", {"version": app["version"]})
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()

    def approve(self, actor, name):
        browser, draft = self.start(actor, name)
        app = self.submit(browser, draft)
        result = self.review(app, "approve")
        self.assertEqual(result.status_code, 200, result.json())
        return self.login(actor), result.json()

    def test_review_draft_media_and_legacy(self):
        browser, draft = self.start(self.owner_a, "Northside Club")
        reference = draft["reference"]
        endpoint = OWNER + f"applications/{reference}/"
        days = [(self.start_time() + timedelta(days=extra)).date() for extra in range(3)]
        exceptions = [
            {"date": days[0].isoformat(), "kind": "closure"},
            {"date": days[1].isoformat(), "kind": "maintenance"},
            {"date": days[2].isoformat(), "kind": "special_hours", "opens": 540, "closes": 900},
        ]
        data = draft["draft"]
        data["facilities"][0]["exceptions"] = exceptions + [exceptions[0]]
        duplicate = send(browser, endpoint, {"version": draft["version"], "draft": data}, method="patch")
        self.assertEqual(duplicate.status_code, 400)
        data["facilities"][0]["exceptions"] = exceptions
        scheduled = send(browser, endpoint, {"version": draft["version"], "draft": data}, method="patch")
        self.assertEqual(scheduled.status_code, 200, scheduled.json())
        draft = scheduled.json()
        self.assertFalse(self.owner_a.venue_roles.exists())
        self.assertEqual(Client().get(PUBLIC).json()["count"], 0)
        self.assertEqual(send(browser, endpoint, {"version": 0, "draft": {}}, method="patch").status_code, 409)
        bad = browser.post(endpoint + "media/cover/", {"image": SimpleUploadedFile("unsafe.jpg", b"not-an-image"), "alt": "Cover"})
        self.assertEqual(bad.status_code, 400)
        uploaded = browser.post(endpoint + "media/draft-" + "1" * 32 + "/", {"image": image(), "alt": "Owner-provided court photo"})
        self.assertEqual(uploaded.status_code, 200, uploaded.content)
        media = uploaded.json()["url"]
        self.assertEqual(Client().get(media).status_code, 404)
        self.assertEqual(self.login(self.owner_b).get(media).status_code, 404)
        self.assertEqual(browser.get(media).status_code, 200)
        submitted = self.submit(browser, draft)
        self.assertEqual(self.review(submitted, "approve", browser=browser).status_code, 403)
        changed = self.review(submitted, "changes", reason="Confirm public contact")
        self.assertEqual(changed.status_code, 200)
        submitted = self.submit(browser, changed.json())
        approved = self.review(submitted, "approve")
        self.assertEqual(approved.status_code, 200, approved.json())
        app = approved.json()
        slug = app["venue"]
        self.assertEqual(self.review(submitted, "approve").status_code, 409)
        metadata = Client().get(PUBLIC + "?city=Pune&sport=badminton&type=court").json()
        self.assertEqual(metadata["count"], 1)
        public = Client().get(PUBLIC + slug + "/").json()
        self.assertNotIn("legalName", public)
        self.assertEqual(public["facilities"][0]["image"], media)
        approved_facility = Facility.objects.get(venue__slug=slug)
        self.assertIsNone(approved_facility.schedule_exceptions.get(date=days[0]).opens_minute)
        self.assertEqual(approved_facility.blocks.get(kind="maintenance").starts_at.astimezone(IST).date(), days[1])
        self.assertEqual(approved_facility.schedule_exceptions.get(date=days[2]).opens_minute, 540)
        self.assertEqual(Client().get(media).headers["Content-Type"], "image/webp")
        self.legacy.refresh_from_db()
        self.assertIsNone(self.legacy.marketplace_owner_id)
        self.assertTrue(self.legacy.is_published)
        self.assertEqual(self.login(self.owner_a).get("/api/v1/auth/session/").json()["user"]["canActAsAthlete"], True)

    def test_independent_inventory_staff_financial_and_event_scope(self):
        a, club_a = self.approve(self.owner_a, "Northside Club")
        b, club_b = self.approve(self.owner_b, "Southside Club")
        a_slug, b_slug = club_a["venue"], club_b["venue"]
        b_facility = Facility.objects.get(venue__slug=b_slug)
        target = OWNER + f"workspaces/{b_slug}/"
        self.assertEqual(a.get(target).status_code, 404)
        self.assertEqual(send(a, target + f"facilities/{b_facility.slug}/", facility(), method="patch").status_code, 404)
        self.proof(a)
        self.assertEqual(send(a, target + "staff/", {"email": self.staff.email, "role": "coach", "action": "grant"}).status_code, 404)
        self.proof(b)
        self.assertEqual(send(b, target + "staff/", {"email": self.staff.email, "role": "admin", "action": "grant"}).status_code, 400)
        self.assertEqual(send(b, target + "staff/", {"email": self.staff.email, "role": "receptionist", "action": "grant"}).status_code, 200)
        self.assertFalse(self.staff.venue_roles.filter(venue__slug=a_slug).exists())
        self.assertEqual(self.login(self.staff).get(f"/api/v1/dashboard/?role=receptionist&venue={a_slug}").status_code, 404)
        self.assertEqual(a.get(f"/api/v1/dashboard/?role=admin&venue={b_slug}").status_code, 404)
        self.assertIn(a.get(f"/api/v1/analytics/?role=admin&venue={b_slug}").status_code, {403, 404})

        start = self.start_time()
        values = {"facility": b_facility.pk, "sport": self.sport.pk, "title": "Club open session", "description": "Court session",
                  "category": "community", "organizer": "Club team", "capacity": 4, "startsAt": start.isoformat(),
                  "endsAt": (start + timedelta(hours=1)).isoformat(), "opensAt": timezone.now().isoformat(timespec="seconds"),
                  "closesAt": (start - timedelta(hours=1)).isoformat()}
        self.assertIn(send(a, "/api/v1/events/staff/", values).status_code, {403, 404})
        created = send(b, "/api/v1/events/staff/", values)
        self.assertEqual(created.status_code, 201, created.json())
        event = created.json()["event"]
        lifecycle = f"/api/v1/events/staff/{event['reference']}/lifecycle/"
        self.assertEqual(send(a, lifecycle, {"action": "publish", "revision": event["revision"]}).status_code, 404)
        self.assertEqual(send(b, lifecycle, {"action": "publish", "revision": event["revision"]}).status_code, 200)
        self.assertEqual(Client().get("/api/v1/events/?venue=" + b_slug).json()["results"][0]["title"], "Club open session")
        self.assertEqual(self.review(club_b, "suspend", reason="Governance review").status_code, 200)
        self.assertEqual(Client().get(PUBLIC + b_slug + "/").status_code, 404)
        self.assertEqual(Client().get("/api/v1/events/?venue=" + b_slug).json()["results"], [])
        self.assertEqual(b.get(target).status_code, 404)
        self.assertEqual(Client().get(PUBLIC + a_slug + "/").status_code, 200)
        self.owner_a.venue_roles.filter(venue__slug=a_slug).update(revoked_at=timezone.now())
        restored_session = self.login(self.owner_a)
        self.assertFalse(restored_session.get("/api/v1/auth/session/").json()["user"]["hasClubWorkspace"])
        self.assertEqual(restored_session.get(OWNER + f"workspaces/{a_slug}/").status_code, 404)

    @staticmethod
    def start_time():
        return (timezone.now().astimezone(IST) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)

    def test_booking_conflicts_across_clubs_and_suspension_keeps_records(self):
        a, club_a = self.approve(self.owner_a, "Northside Club")
        _, club_b = self.approve(self.owner_b, "Southside Club")
        club_one = Facility.objects.get(venue__slug=club_a["venue"])
        club_two = Facility.objects.get(venue__slug=club_b["venue"])
        athlete = self.login(self.athlete)
        start = self.start_time()
        url = "/api/v1/reservations/"

        def reserve(browser, facility):
            return send(browser, url, {"venueSlug": facility.venue.slug, "facilitySlug": facility.slug, "startsAt": start.astimezone(utc.utc).isoformat()},
                        HTTP_IDEMPOTENCY_KEY=uuid4().hex)

        first = reserve(athlete, club_one)
        self.assertEqual(first.status_code, 201, first.json())
        self.assertEqual(reserve(athlete, club_two).json()["code"], "reservation_conflict")
        self.assertEqual(reserve(a, club_two).status_code, 201)
        changed = {**facility(), "published": False}
        endpoint = OWNER + f"workspaces/{club_one.venue.slug}/facilities/{club_one.slug}/"
        self.assertEqual(send(a, endpoint, changed, method="patch").status_code, 409)
        self.assertEqual(send(a, endpoint + "closures/", {"date": start.date().isoformat(), "kind": "closure"}).status_code, 409)
        self.assertEqual(self.review(club_a, "suspend", reason="Local policy exercise").status_code, 200)
        self.assertEqual(reserve(self.login(self.other_athlete), club_one).status_code, 404)
        self.assertEqual(Reservation.objects.filter(facility=club_one, status="confirmed").count(), 1)
        self.assertEqual(self.login(self.other_athlete).get(url).json()["count"], 0)

    def test_owner_cancellation_is_scoped_audited_and_releases_the_slot(self):
        owner, club = self.approve(self.owner_a, "Cancellation Club")
        other, other_club = self.approve(self.owner_b, "Separate Club")
        facility = Facility.objects.get(venue__slug=club["venue"])
        athlete = self.login(self.athlete)
        booking = {"venueSlug": club["venue"], "facilitySlug": facility.slug,
                   "startsAt": self.start_time().astimezone(utc.utc).isoformat()}
        reservations = "/api/v1/reservations/"
        confirmation = send(athlete, reservations, booking, HTTP_IDEMPOTENCY_KEY=uuid4().hex)
        self.assertEqual(confirmation.status_code, 201)
        reference = confirmation.json()["reference"]
        path = OWNER + f"workspaces/{club['venue']}/reservations/{reference}/cancel/"
        wrong_scope = OWNER + f"workspaces/{other_club['venue']}/reservations/{reference}/cancel/"
        reason = {"reason": "Fixture maintenance required."}
        self.assertEqual(send(other, path, reason).status_code, 404)
        self.assertEqual(send(other, wrong_scope, reason).status_code, 404)
        self.assertEqual(send(owner, path, {"reason": "   "}).status_code, 400)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.owner_a)
        self.assertEqual(send(csrf, path, reason).status_code, 403)
        self.assertEqual(send(owner, path, reason).status_code, 200)
        self.assertEqual(send(owner, path, {"reason": "Duplicate attempt"}).status_code, 200)
        cancelled = athlete.get(reservations + reference + "/").json()
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["cancellationReason"], reason["reason"])
        audit = facility.venue.club_application.actions.filter(action="reservation_cancelled")
        self.assertEqual(audit.count(), 1)
        self.assertEqual(audit.get().actor_id, self.owner_a.pk)
        self.assertEqual(audit.get().note, reference)
        rebooked = send(athlete, reservations, booking, HTTP_IDEMPOTENCY_KEY=uuid4().hex)
        self.assertEqual(rebooked.status_code, 201)
        row = Reservation.objects.get(reference=rebooked.json()["reference"])
        row.cancel_until = timezone.now() - timedelta(minutes=1)
        row.save(update_fields=["cancel_until"])
        after_cutoff = path.replace(reference, row.reference)
        self.assertEqual(send(owner, after_cutoff, reason).status_code, 409)
        self.assertEqual(self.review(club, "suspend", reason="Fixture exercise").status_code, 200)
        self.assertEqual(send(owner, after_cutoff, reason).status_code, 404)

    def test_owner_memberships_preserve_prices_and_reject_other_venues(self):
        owner, club = self.approve(self.owner_a, "Membership Club")
        other, other_club = self.approve(self.owner_b, "Separate Club")
        endpoint = OWNER + f"workspaces/{club['venue']}/membership-plans/"
        other_endpoint = OWNER + f"workspaces/{other_club['venue']}/membership-plans/"
        terms = {"name": "Court membership", "summary": "Monthly court membership",
                 "description": "Access to listed club member services.", "acceptsNewPurchases": True,
                 "prices": [{"interval": "monthly", "amountMinor": 45000}],
                 "benefits": [{"kind": "member_access", "status": "descriptive", "name": "Club access",
                               "description": "Access to member facilities.", "discountBps": None}]}
        request = {"creationId": str(uuid4()), "terms": terms}
        self.assertEqual(send(other, endpoint, request).status_code, 404)
        self.assertEqual(send(owner, endpoint, request).status_code, 201)
        self.assertEqual(send(owner, endpoint, request).status_code, 201)
        self.assertEqual(send(owner, endpoint, request | {"terms": terms | {"name": "Different terms"}}).status_code, 409)
        first, = owner.get(endpoint).json()["plans"]
        self.assertEqual(first["version"], 1)
        path = f"{endpoint}{first['slug']}/"
        wrong_path = f"{other_endpoint}{first['slug']}/"
        self.assertEqual(send(other, wrong_path, {"version": 1, "terms": None}, method="patch").status_code, 404)
        self.assertEqual(other.get(other_endpoint).json()["plans"], [])
        new_terms = terms | {"prices": [{"interval": "annual", "amountMinor": 420000}]}
        response = send(owner, path, {"version": 1, "terms": new_terms}, method="patch")
        self.assertEqual(response.status_code, 200, response.json())
        old = MembershipPlanVersion.objects.get(plan__slug=first["slug"], number=1)
        self.assertEqual(old.state, "retired")
        self.assertEqual(old.prices.get().amount_minor, 45000)
        self.assertEqual(old.benefits.get().name, "Club access")
        current, = owner.get(endpoint).json()["plans"]
        self.assertEqual(current["version"], 2)
        self.assertEqual(current["prices"][0]["interval"], "annual")
        self.assertEqual(send(owner, path, {"version": 1, "terms": None}, method="patch").status_code, 409)
        self.assertEqual(send(owner, path, {"version": 2, "terms": None}, method="patch").status_code, 200)
        current, = owner.get(endpoint).json()["plans"]
        self.assertEqual(current["state"], "retired")
        self.assertEqual(Client().get(f"/api/v1/membership-plans/{first['slug']}/").status_code, 404)

    def test_admin_records_use_platform_permissions_and_read_only_history(self):
        superuser = self.login(self.reviewer)
        owner, _ = self.approve(self.owner_a, "Admin Scope Club")
        self.assertEqual(Client().get("/admin/login/").status_code, 200)
        self.assertContains(superuser.get("/admin/"), "SportSync administration")
        for model in ("catalogue/clubapplication", "reservations/reservation", "equipment/equipmentitem",
                      "coaching/trainingattendance", "sports_events/event", "memberships/membershipplan",
                      "commerce/membershippayment", "commerce/refundcase", "accounts/user",
                      "accounts/venueroleassignment", "athlete_progress/achievement", "athlete_progress/award"):
            self.assertEqual(owner.get(f"/admin/{model}/").status_code, 302)
            self.assertEqual(superuser.get(f"/admin/{model}/").status_code, 200)
        self.assertEqual(superuser.get("/admin/reservations/reservation/add/").status_code, 403)
        self.assertEqual(superuser.get("/admin/commerce/membershippayment/add/").status_code, 403)
        self.assertEqual(superuser.get("/admin/accounts/apigrant/").status_code, 404)
        account = superuser.get(f"/admin/accounts/user/{self.reviewer.pk}/change/")
        self.assertNotContains(account, self.reviewer.password)
        self.owner_a.is_staff = True
        self.owner_a.save(update_fields=["is_staff"])
        staff = Client()
        staff.force_login(self.owner_a)
        self.assertEqual(staff.get("/admin/").status_code, 403)

    @override_settings(IDENTITY_LOCAL_ENABLED=False)
    def test_identity_release_gate_covers_club_writes(self):
        self.assertEqual(Client().get(OWNER + "applications/").status_code, 503)

    def test_club_changes_require_csrf_and_verified_identity(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.owner_a)
        session = browser.get("/api/v1/auth/session/").json()
        self.assertEqual(send(browser, OWNER + "applications/", {}).status_code, 403)
        self.assertEqual(send(browser, OWNER + "applications/", {}, HTTP_X_CSRFTOKEN=session["csrfToken"]).status_code, 201)
        unverified = User.objects.create_user("unverified-club@example.test", PASSWORD)
        self.assertEqual(self.login(unverified).get(OWNER + "applications/").status_code, 403)
