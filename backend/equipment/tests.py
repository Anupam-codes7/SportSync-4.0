from datetime import timedelta
from time import time
from unittest.mock import patch
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from coaching import test_enrolment, test_scheduling
from coaching.enrolment_service import cancel as cancel_enrolment
from coaching.enrolment_state import Seat, transition
from coaching.models import TrainingEnrolment
from reservations.service import cancel_reservation, create_reservation

from .models import EquipmentAsset, EquipmentAuditEvent, EquipmentItem, EquipmentRental, EquipmentRentalAsset, EquipmentRequest, VenueEquipmentStock
from .service import EquipmentError, adjust_bulk_stock, cancel_rental, clear_maintenance, compute_stock_metrics, issue_equipment, open_maintenance, register_individual_asset, reserve_equipment, return_equipment

BASE = "/api/v1/equipment/"


def setup_equipment(case):
    test_enrolment.setup_enrolment(case)
    case.bulk_item = EquipmentItem.objects.create(name="Markers", slug="markers", category="Training", tracking_mode="bulk", status="published")
    case.asset_item = EquipmentItem.objects.create(name="Racquet", slug="racquet", category="Racquets", tracking_mode="individual", status="published")
    case.bulk_item.sports.add(case.sport)
    case.asset_item.sports.add(case.sport)
    case.bulk = VenueEquipmentStock.objects.create(item=case.bulk_item, venue=case.first, total_quantity=3)
    case.individual = VenueEquipmentStock.objects.create(item=case.asset_item, venue=case.first, total_quantity=1)
    case.other_stock = VenueEquipmentStock.objects.create(item=case.bulk_item, venue=case.second, total_quantity=8)
    case.asset = EquipmentAsset.objects.create(stock=case.individual, asset_code="ONE-ASSET")
    case.now = timezone.now()
    case.start_soon = case.now - timedelta(minutes=1)
    case.end_soon = case.now + timedelta(hours=1)


def reserve(case, *, user=None, stock=None, quantity=1, key=None, start=None, end=None, **links):
    return reserve_equipment(user or case.customer, stock_id=(stock or case.bulk).pk, quantity=quantity, starts_at=start or case.start_soon,
                             due_at=end or case.end_soon, raw_key=key or uuid4().hex, **links)


def client_for(user, fresh=False):
    client = Client()
    client.force_login(user)
    if fresh:
        session = client.session
        session["identity_fresh_until"] = time() + 90
        session.save()
    return client


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class EquipmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_equipment(cls)

    def assert_code(self, code, fn):
        with self.assertRaises(EquipmentError) as error:
            fn()
        self.assertEqual(error.exception.code, code)

    def test_public_and_private_scope_and_model_constraints(self):
        catalogue = Client().get(BASE + "?sport=football&q=Marker").json()
        self.assertEqual([item["name"] for item in catalogue["results"]], ["Markers"])
        metadata = Client().get(BASE + f"{self.asset_item.reference}/").json()
        self.assertNotIn("ONE-ASSET", str(metadata))
        self.assertNotIn("maintenanceQuantity", str(metadata))
        staff = client_for(self.reception).get(BASE + "staff/").json()
        self.assertEqual({item["venue"]["slug"] for item in staff["results"]}, {"first"})
        self.assertEqual(client_for(self.second_admin).get(BASE + f"staff/stocks/{self.bulk.reference}/").status_code, 404)
        self.assertEqual(client_for(self.reception).post(
            BASE + f"staff/stocks/{self.bulk.reference}/adjust/", {"quantity": 2, "reason": "Denied"},
            content_type="application/json",
        ).status_code, 404)
        for invalid in (
            lambda: EquipmentAsset.objects.create(stock=self.individual, asset_code=self.asset.asset_code),
            lambda: VenueEquipmentStock.objects.filter(pk=self.bulk.pk).update(damaged_quantity=2, maintenance_quantity=2),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                invalid()

    def test_venue_admin_catalogue_and_archive_with_workflow_authorization(self):
        admin = client_for(self.admin)
        request = {"name": "Practice mat", "slug": "practice-mat", "category": "Mats", "trackingMode": "bulk",
                   "venue": self.first.slug, "sports": [self.sport.slug], "status": "published"}
        response = admin.post(BASE + "staff/items/", request, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        reference = response.json()["item"]["reference"]
        self.assertEqual(Client().get(BASE + f"{reference}/").status_code, 200)
        revoked = client_for(self.second_admin).patch(BASE + f"staff/items/{reference}/", {"status": "archived"}, content_type="application/json")
        self.assertEqual(revoked.status_code, 403)
        response = admin.patch(BASE + f"staff/items/{reference}/", {"status": "archived"}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Client().get(BASE + f"{reference}/").status_code, 404)

    def test_customer_idempotency_expiry_and_owner_scope(self):
        self.assert_code("customer_ineligible", lambda: reserve(self, user=self.trainer))
        self.assert_code("window_too_long", lambda: reserve(self, end=self.start_soon + timedelta(days=15)))
        rental, created = reserve(self, key="first-claim")
        self.assertTrue(created)
        self.assertEqual(reserve(self, key="first-claim"), (rental, False))
        self.assert_code("idempotency_conflict", lambda: reserve(self, key="first-claim", quantity=2))
        wrong = client_for(self.second_customer).patch(BASE + f"me/rentals/{rental.reference}/cancel/", {}, content_type="application/json")
        self.assertEqual(wrong.status_code, 404)
        self.assertTrue(cancel_rental(self.customer, rental_id=rental.pk)[1])
        self.assertFalse(cancel_rental(self.customer, rental_id=rental.pk)[1])
        expired, _ = reserve(self)
        with patch("equipment.service.timezone.now", return_value=expired.due_at):
            self.assert_code("rental_expired", lambda: cancel_rental(self.customer, rental_id=expired.pk))
            rows = client_for(self.customer).get(BASE + "me/rentals/").json()["results"]
        self.assertEqual({row["status"] for row in rows}, {"expired", "cancelled"})

    def test_nonoverlapping_reservations_use_peak_and_outstanding_loans_hold_future_stock(self):
        start = self.now + timedelta(hours=2)
        reserve(self, quantity=2, start=start, end=start + timedelta(hours=1))
        reserve(self, quantity=2, start=start + timedelta(hours=1), end=start + timedelta(hours=2))
        value = compute_stock_metrics(self.bulk, starts_at=start, due_at=start + timedelta(hours=2))["availableQuantity"]
        self.assertEqual(value, 1)
        rental, _ = reserve(self, stock=self.individual)
        issue_equipment(self.reception, rental_id=rental.pk, asset_codes=[self.asset.asset_code], raw_key="first-issue")
        with patch("equipment.service.timezone.now", return_value=self.end_soon + timedelta(hours=1)):
            self.assert_code("insufficient_stock", lambda: reserve(
                self, stock=self.individual, start=self.end_soon + timedelta(days=1), end=self.end_soon + timedelta(days=2),
            ))
            self.assertEqual(compute_stock_metrics(self.individual)["overdueUnits"], 1)
        self.assert_code("invalid_rental_state", lambda: issue_equipment(self.reception, rental_id=rental.pk, asset_codes=[self.asset.asset_code]))
        future, _ = reserve(self, start=start + timedelta(days=1), end=start + timedelta(days=1, hours=1))
        self.assert_code("issue_too_early", lambda: issue_equipment(self.reception, rental_id=future.pk))

    def test_linked_ownership_overlap_and_cancellation_of_unissued_loans(self):
        start = self.start + timedelta(hours=3)
        booking, _ = create_reservation(self.customer, self.first.slug, self.backup.slug, start, "linked-booking")
        req = {"start": start, "end": start + timedelta(hours=1), "reservation_ref": booking["reference"]}
        self.assert_code("invalid_reservation", lambda: reserve(self, user=self.second_customer, **req))
        self.assert_code("invalid_reservation", lambda: reserve(self, **{**req, "start": start - timedelta(hours=2), "end": start}))
        linked, _ = reserve(self, **req)
        cancel_reservation(self.customer, booking["reference"], "", "cancel-linked-booking")
        linked.refresh_from_db()
        self.assertEqual(linked.status, "cancelled")
        enrolment = transition(TrainingEnrolment(session=self.session, customer=self.customer), Seat.CONFIRMED, self.customer)
        self.assert_code("invalid_enrolment", lambda: reserve(self, stock=self.other_stock, start=self.start,
                         end=self.start + timedelta(hours=1), enrolment_ref=enrolment.reference))
        linked, _ = reserve(self, start=self.start, end=self.start + timedelta(hours=1), enrolment_ref=enrolment.reference)
        cancel_enrolment(self.customer, enrolment, "Changed plans", "enrolment-cancel")
        linked.refresh_from_db()
        self.assertEqual(linked.status, "cancelled")

    def test_individual_return_damage_and_maintenance_clearance(self):
        rental, _ = reserve(self, stock=self.individual)
        issue_equipment(self.reception, rental_id=rental.pk, asset_codes=[self.asset.asset_code])
        with self.assertRaises(IntegrityError), transaction.atomic():
            duplicate, _ = reserve(self, start=self.now + timedelta(days=1), end=self.now + timedelta(days=2))
            EquipmentRentalAsset.objects.create(rental=duplicate, asset=self.asset, issued_at=self.now, outstanding=True)
        record, _ = return_equipment(self.reception, rental_id=rental.pk, expected_returned=0,
                                     asset_returns=[{"assetCode": self.asset.asset_code, "condition": "damaged"}], raw_key="return-damaged")
        self.assertEqual(record.status, "returned")
        self.assertEqual(compute_stock_metrics(self.individual)["availableNow"], 0)
        case, _ = open_maintenance(self.reception, stock_id=self.individual.pk, asset_code=self.asset.asset_code, reason="Check", reported_condition="damaged")
        self.assert_code("equipment_forbidden", lambda: clear_maintenance(self.reception, case_id=case.pk))
        clear_maintenance(self.admin, case_id=case.pk, clearance_notes="Inspected")
        self.assertEqual(compute_stock_metrics(self.individual)["availableNow"], 1)
        self.assertTrue(EquipmentAuditEvent.objects.filter(maintenance=case, kind="maintenance_cleared").exists())

    def test_bulk_partial_returns_and_damage_moves_between_counters_once(self):
        rental, _ = reserve(self, quantity=3)
        issue_equipment(self.reception, rental_id=rental.pk)
        returned, _ = return_equipment(self.reception, rental_id=rental.pk, expected_returned=0, returned_quantity=2,
                                       damaged_quantity=1, raw_key="partial-bulk")
        self.assertEqual((returned.returned_quantity, returned.status), (2, "issued"))
        self.assertFalse(return_equipment(self.reception, rental_id=rental.pk, expected_returned=0, returned_quantity=2,
                                         damaged_quantity=1, raw_key="partial-bulk")[1])
        self.assert_code("stale_return", lambda: return_equipment(self.reception, rental_id=rental.pk, expected_returned=0, returned_quantity=1))
        case, _ = open_maintenance(self.reception, stock_id=self.bulk.pk, reason="Repair", reported_condition="damaged", from_damaged=True)
        self.bulk.refresh_from_db()
        self.assertEqual((self.bulk.damaged_quantity, self.bulk.maintenance_quantity), (0, 1))
        clear_maintenance(self.admin, case_id=case.pk)
        self.assertFalse(clear_maintenance(self.admin, case_id=case.pk)[1])
        return_equipment(self.reception, rental_id=rental.pk, expected_returned=2, returned_quantity=1)
        self.bulk.refresh_from_db()
        self.assertEqual(compute_stock_metrics(self.bulk)["availableNow"], 3)

    def test_fresh_inventory_adjustment_and_rollback(self):
        self.assert_code("fresh_authentication_required", lambda: register_individual_asset(self.admin, stock_id=self.individual.pk, asset_code="NEW"))
        with patch("equipment.service.EquipmentAuditEvent.objects.create", side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                reserve(self, key="rollback-reservation")
        self.assertFalse(EquipmentRental.objects.exists())
        self.assertFalse(EquipmentRequest.objects.exists())
        reserve(self, quantity=2)
        self.assert_code("stock_below_allocations", lambda: adjust_bulk_stock(self.admin, stock_id=self.bulk.pk, new_total=1,
                         reason="Counted", fresh_until=time() + 30))
        adjust_bulk_stock(self.admin, stock_id=self.bulk.pk, new_total=4, reason="Recount", fresh_until=time() + 30)
        self.assertTrue(EquipmentAuditEvent.objects.filter(stock=self.bulk, reason="Recount").exists())


@override_settings(IDENTITY_LOCAL_ENABLED=True)
class EquipmentConcurrencyTests(TransactionTestCase):
    compete = test_scheduling.SchedulingConcurrencyTests.compete

    def setUp(self):
        setup_equipment(self)

    @staticmethod
    def outcome(operation):
        try:
            operation()
            return 201
        except EquipmentError as error:
            return error.status

    def compete_on(self, row, *operations):
        return self.compete([lambda op=operation: self.outcome(op) for operation in operations], type(row)._meta.db_table, row)

    def test_final_individual_asset(self):
        statuses = self.compete_on(self.individual, lambda: reserve(self, stock=self.individual),
                                   lambda: reserve(self, user=self.second_customer, stock=self.individual))
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(self.individual.rentals.count(), 1)

    def test_competing_bulk_requests(self):
        statuses = self.compete_on(self.bulk, lambda: reserve(self, quantity=2), lambda: reserve(self, user=self.second_customer, quantity=2))
        self.assertEqual(statuses, [201, 409])
        self.assertEqual(sum(self.bulk.rentals.values_list("quantity", flat=True)), 2)

    def test_duplicate_issue(self):
        rental, _ = reserve(self, stock=self.individual)
        def issue(actor):
            return issue_equipment(actor, rental_id=rental.pk, asset_codes=[self.asset.asset_code])
        self.assertEqual(self.compete_on(self.customer, lambda: issue(self.reception), lambda: issue(self.admin)), [201, 409])
        self.assertEqual(EquipmentRentalAsset.objects.filter(outstanding=True).count(), 1)

    def test_duplicate_partial_return(self):
        rental, _ = reserve(self, quantity=2)
        issue_equipment(self.reception, rental_id=rental.pk)
        def partial(actor):
            return return_equipment(actor, rental_id=rental.pk, returned_quantity=1, expected_returned=0, raw_key=uuid4().hex)
        self.assertEqual(self.compete_on(self.customer, lambda: partial(self.reception), lambda: partial(self.admin)), [201, 409])
        rental.refresh_from_db()
        self.assertEqual(rental.returned_quantity, 1)

    def test_maintenance_and_allocation(self):
        self.assertEqual(self.compete_on(self.individual, lambda: reserve(self, stock=self.individual), lambda: open_maintenance(
            self.reception, stock_id=self.individual.pk, reason="Planned", asset_code=self.asset.asset_code,
        )), [201, 409])
        self.assertEqual(self.individual.maintenance_cases.count() + self.individual.rentals.count(), 1)

    def test_stock_adjustment_and_allocation(self):
        self.assertEqual(self.compete_on(self.bulk, lambda: reserve(self, quantity=3), lambda: adjust_bulk_stock(
            self.admin, stock_id=self.bulk.pk, new_total=2, reason="Recount", fresh_until=time() + 20,
        )), [201, 409])
        self.bulk.refresh_from_db()
        self.assertLessEqual(sum(self.bulk.rentals.values_list("quantity", flat=True)), self.bulk.total_quantity)
