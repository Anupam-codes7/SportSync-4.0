# Django architecture and database reference

## Request and application architecture

React uses same-origin requests. Vite proxies /api locally to Django. Middleware checks session state, applies release gates and validates bearer access where supported. Session writes retain CSRF enforcement. The root URL configuration routes requests to domain views. Django REST Framework serializers validate payloads. Domain services apply venue scope, transactions and workflow rules. Django ORM models read and write MySQL, and views serialize the response for React.

Django HTML administration lives at /admin/. The owner workspace and club approval routes are React clients of the application APIs. Reporting is a query and endpoint package over existing records with no installed models. The config package owns settings, URLs, entry points and readiness.

| Django app | Purpose |
| --- | --- |
| [accounts](../backend/accounts/models.py) | Users, email proofs, Google identities, venue roles and JWT grants |
| [catalogue](../backend/catalogue/models.py) | Sports, facility inventory, schedules, and club onboarding and approval |
| [reservations](../backend/reservations/models.py) | Free bookings, cancellations, and idempotent requests |
| [memberships](../backend/memberships/models.py) | Versioned plans, subscriptions, and Athlete Pass |
| [commerce](../backend/commerce/models.py) | Membership leads, offline orders, settlement, documents and refunds |
| [coaching](../backend/coaching/models.py) | Coaches, programmes, scheduled training, enrolment and attendance |
| [equipment](../backend/equipment/models.py) | Catalogue, venue stock, maintenance and equipment loans |
| [athlete_progress](../backend/athlete_progress/models.py) | Evidence-backed private progress and achievements |
| [sports_events](../backend/sports_events/models.py) | Events, registrations and event audit |

## Verified MySQL inventory

Isolated sportsync4_dev, MySQL 8.4.9. The runtime has **67 application model classes** and **76 application tables**, including 9 implicit many-to-many tables. The **7 framework tables** bring the physical total to **83**. The custom user and its join tables count as application tables. Sport category is a field on catalogue.Sport. A marketplace club uses a venue with ownership and an approved application.

Connection charset is utf8mb4. SQL mode is STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION. MySQL session and server zones are SYSTEM and SYSTEM. Django uses timezone-aware instants and Python zoneinfo for venue-local scheduling. Named-zone conversion in MySQL is unavailable on this instance. There are 0 visible triggers. Physical tables use InnoDB.

Framework tables are auth_group, auth_group_permissions, auth_permission, django_admin_log, django_content_type, django_migrations, django_session.

The tables below list each model, physical table, primary key, foreign keys, data columns and declared checks and unique keys. The diagrams show declared foreign keys in the application tables. Services implement cross-row rules with transactions and locks.

### accounts

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| ApiGrant | accounts_apigrant | id | user_id → accounts_user.id | session_binding, user_state, refresh_digest, expires_at | unique(session_binding) |
| AuthRateBucket | accounts_authratebucket | key | — | count, expires_at | accounts_authratebucket_chk_1 |
| EmailProof | accounts_emailproof | digest | user_id → accounts_user.id | purpose, email, user_state, expires_at, consumed_at | — |
| ExternalIdentity | accounts_externalidentity | id | user_id → accounts_user.id | provider, subject, created_at | unique(provider, subject), unique(user_id, provider) |
| GoogleChallenge | accounts_googlechallenge | digest | — | binding, intent, expires_at | — |
| User | accounts_user | id | — | password, last_login, is_superuser, first_name, last_name, is_staff, is_active, date_joined, email, email_verified_at, session_version | accounts_user_chk_1, unique(email) |
| User_groups (implicit) | accounts_user_groups | id | group_id → auth_group.id, user_id → accounts_user.id | — | unique(user_id, group_id) |
| User_user_permissions (implicit) | accounts_user_user_permissions | id | permission_id → auth_permission.id, user_id → accounts_user.id | — | unique(user_id, permission_id) |
| VenueRoleAssignment | accounts_venueroleassignment | id | granted_by_id → accounts_user.id, revoked_by_id → accounts_user.id, user_id → accounts_user.id, venue_id → catalogue_venue.id | role, granted_at, revoked_at | unique(user_id, venue_id, role), venue_role_valid |

```mermaid
erDiagram
  accounts_apigrant
  accounts_authratebucket
  accounts_emailproof
  accounts_externalidentity
  accounts_googlechallenge
  accounts_user
  accounts_user_groups
  accounts_user_user_permissions
  accounts_venueroleassignment
  accounts_user ||..o{ accounts_apigrant : "user_id"
  accounts_user |o..o{ accounts_emailproof : "user_id"
  accounts_user ||..o{ accounts_externalidentity : "user_id"
  auth_group ||..o{ accounts_user_groups : "group_id"
  accounts_user ||..o{ accounts_user_groups : "user_id"
  auth_permission ||..o{ accounts_user_user_permissions : "permission_id"
  accounts_user ||..o{ accounts_user_user_permissions : "user_id"
  accounts_user ||..o{ accounts_venueroleassignment : "granted_by_id"
  accounts_user |o..o{ accounts_venueroleassignment : "revoked_by_id"
  accounts_user ||..o{ accounts_venueroleassignment : "user_id"
  catalogue_venue ||..o{ accounts_venueroleassignment : "venue_id"
```

### catalogue

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| ClubAction | catalogue_clubaction | id | actor_id → accounts_user.id, application_id → catalogue_clubapplication.id | action, previous_status, resulting_status, note, recorded_at | — |
| ClubApplication | catalogue_clubapplication | id | applicant_id → accounts_user.id, venue_id → catalogue_venue.id | reference, status, draft, version, updated_at | catalogue_clubapplication_chk_1, club_application_status_venue, unique(reference), unique(venue_id) |
| ClubImage | catalogue_clubimage | id | application_id → catalogue_clubapplication.id, uploader_id → accounts_user.id | reference, slot, alt, webp | unique(application_id, slot), unique(reference) |
| Facility | catalogue_facility | id | venue_id → catalogue_venue.id | slug, name, description, facility_type, playing_environment, participant_capacity, slot_minutes, amenities, image, image_alt, is_published, is_active | catalogue_facility_chk_1, catalogue_facility_chk_2, facility_capacity_positive, facility_image_alt_pair, facility_slot_minutes_range, facility_type_valid, unique(venue_id, slug) |
| Facility_sports (implicit) | catalogue_facility_sports | id | facility_id → catalogue_facility.id, sport_id → catalogue_sport.id | — | unique(facility_id, sport_id) |
| FacilityBlock | catalogue_facilityblock | id | facility_id → catalogue_facility.id | kind, starts_at, ends_at, internal_note | facility_block_bounds, facility_block_kind_valid |
| OperatingPeriod | catalogue_operatingperiod | id | facility_id → catalogue_facility.id | weekday, opens_minute, closes_minute | catalogue_operatingperiod_chk_1, catalogue_operatingperiod_chk_2, catalogue_operatingperiod_chk_3, operating_period_bounds, unique(facility_id, weekday, opens_minute, closes_minute) |
| ScheduleException | catalogue_scheduleexception | id | facility_id → catalogue_facility.id | date, opens_minute, closes_minute | catalogue_scheduleexception_chk_1, catalogue_scheduleexception_chk_2, schedule_exception_bounds, unique(facility_id, date) |
| Sport | catalogue_sport | id | — | slug, name, category, setting, format, image, image_alt, line, summary, description, equipment, featured_order, is_published, updated_at | catalogue_sport_chk_1, unique(slug) |
| Venue | catalogue_venue | id | marketplace_owner_id → accounts_user.id | slug, name, time_zone, description, is_published, is_synthetic, city, locality, club_details | unique(slug) |
| Venue_sports (implicit) | catalogue_venue_sports | id | sport_id → catalogue_sport.id, venue_id → catalogue_venue.id | — | unique(venue_id, sport_id) |

```mermaid
erDiagram
  catalogue_clubaction
  catalogue_clubapplication
  catalogue_clubimage
  catalogue_facility
  catalogue_facility_sports
  catalogue_facilityblock
  catalogue_operatingperiod
  catalogue_scheduleexception
  catalogue_sport
  catalogue_venue
  catalogue_venue_sports
  accounts_user ||..o{ catalogue_clubaction : "actor_id"
  catalogue_clubapplication ||..o{ catalogue_clubaction : "application_id"
  accounts_user ||..o{ catalogue_clubapplication : "applicant_id"
  catalogue_venue |o..o| catalogue_clubapplication : "venue_id"
  catalogue_clubapplication ||..o{ catalogue_clubimage : "application_id"
  accounts_user ||..o{ catalogue_clubimage : "uploader_id"
  catalogue_venue ||..o{ catalogue_facility : "venue_id"
  catalogue_facility ||..o{ catalogue_facility_sports : "facility_id"
  catalogue_sport ||..o{ catalogue_facility_sports : "sport_id"
  catalogue_facility ||..o{ catalogue_facilityblock : "facility_id"
  catalogue_facility ||..o{ catalogue_operatingperiod : "facility_id"
  catalogue_facility ||..o{ catalogue_scheduleexception : "facility_id"
  accounts_user |o..o{ catalogue_venue : "marketplace_owner_id"
  catalogue_sport ||..o{ catalogue_venue_sports : "sport_id"
  catalogue_venue ||..o{ catalogue_venue_sports : "venue_id"
```

### reservations

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| Reservation | reservations_reservation | id | customer_id → accounts_user.id, facility_id → catalogue_facility.id | reference, starts_at, ends_at, created_at, cancel_until, status, cancelled_at, cancellation_reason, confirmation | reservation_state_valid, reservation_time_bounds, unique(reference) |
| ReservationRequest | reservations_reservationrequest | id | customer_id → accounts_user.id, reservation_id → reservations_reservation.id | operation, key_digest, payload_digest, created_at | unique(customer_id, operation, key_digest) |

```mermaid
erDiagram
  reservations_reservation
  reservations_reservationrequest
  accounts_user ||..o{ reservations_reservation : "customer_id"
  catalogue_facility ||..o{ reservations_reservation : "facility_id"
  accounts_user ||..o{ reservations_reservationrequest : "customer_id"
  reservations_reservation ||..o{ reservations_reservationrequest : "reservation_id"
```

### memberships

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| AthletePass | memberships_athletepass | id | customer_id → accounts_user.id, last_verified_venue_id → catalogue_venue.id, revoked_by_id → accounts_user.id, rotated_from_id → memberships_athletepass.id, subscription_id → memberships_subscription.id, venue_id → catalogue_venue.id | reference, token_digest, token_preview, status, issued_at, revoked_at, revocation_reason, last_verified_at, verification_count, created_at, updated_at | athlete_pass_revocation_state_valid, athlete_pass_status_valid, memberships_athletepass_chk_1, unique(reference), unique(rotated_from_id), unique(token_digest) |
| MembershipBenefit | memberships_membershipbenefit | id | version_id → memberships_membershipplanversion.id | kind, status, name, description, discount_bps, display_order | membership_benefit_discount_valid, membership_benefit_type_status_valid, memberships_membershipbenefit_chk_1, memberships_membershipbenefit_chk_2, unique(version_id, kind) |
| MembershipPlan | memberships_membershipplan | id | — | slug, is_synthetic, created_at | unique(slug) |
| MembershipPlanVersion | memberships_membershipplanversion | id | plan_id → memberships_membershipplan.id, venue_id → catalogue_venue.id | number, name, tier, summary, description, appearance, display_order, accepts_new_purchases, state, published_at, retired_at, created_at, published_plan_key | membership_appearance_valid, membership_version_positive, membership_version_timeline_valid, memberships_membershipplanversion_chk_1, memberships_membershipplanversion_chk_2, unique(plan_id, number), unique(published_plan_key) |
| MembershipPrice | memberships_membershipprice | id | version_id → memberships_membershipplanversion.id | interval, currency, amount_minor | membership_price_valid, unique(version_id, interval) |
| Subscription | memberships_subscription | id | customer_id → accounts_user.id, plan_id → memberships_membershipplan.id, plan_version_id → memberships_membershipplanversion.id, renewed_from_id → memberships_subscription.id, venue_id → catalogue_venue.id | reference, interval, currency, agreed_amount_minor, terms_snapshot, starts_at, ends_at, status, provenance, order_reference, verified_order_key, suspended_at, suspension_reason, cancelled_at, cancellation_reason, created_at, updated_at | subscription_cancellation_state_valid, subscription_commercial_terms_valid, subscription_status_provenance_valid, subscription_suspension_state_valid, subscription_validity_bounds, subscription_verified_order_reference, unique(reference), unique(renewed_from_id), unique(verified_order_key) |
| SubscriptionRequest | memberships_subscriptionrequest | id | customer_id → accounts_user.id, subscription_id → memberships_subscription.id | operation, key_digest, payload_digest, created_at | unique(customer_id, operation, key_digest) |

```mermaid
erDiagram
  memberships_athletepass
  memberships_membershipbenefit
  memberships_membershipplan
  memberships_membershipplanversion
  memberships_membershipprice
  memberships_subscription
  memberships_subscriptionrequest
  accounts_user ||..o{ memberships_athletepass : "customer_id"
  catalogue_venue |o..o{ memberships_athletepass : "last_verified_venue_id"
  accounts_user |o..o{ memberships_athletepass : "revoked_by_id"
  memberships_athletepass |o..o| memberships_athletepass : "rotated_from_id"
  memberships_subscription ||..o{ memberships_athletepass : "subscription_id"
  catalogue_venue |o..o{ memberships_athletepass : "venue_id"
  memberships_membershipplanversion ||..o{ memberships_membershipbenefit : "version_id"
  memberships_membershipplan ||..o{ memberships_membershipplanversion : "plan_id"
  catalogue_venue |o..o{ memberships_membershipplanversion : "venue_id"
  memberships_membershipplanversion ||..o{ memberships_membershipprice : "version_id"
  accounts_user ||..o{ memberships_subscription : "customer_id"
  memberships_membershipplan ||..o{ memberships_subscription : "plan_id"
  memberships_membershipplanversion ||..o{ memberships_subscription : "plan_version_id"
  memberships_subscription |o..o| memberships_subscription : "renewed_from_id"
  catalogue_venue |o..o{ memberships_subscription : "venue_id"
  accounts_user ||..o{ memberships_subscriptionrequest : "customer_id"
  memberships_subscription ||..o{ memberships_subscriptionrequest : "subscription_id"
```

### commerce

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| AdjustmentDocument | commerce_adjustmentdocument | id | evidence_id → commerce_refundevidence.id, original_invoice_id → commerce_membershipinvoice.id, refund_id → commerce_refundcase.id | reference, issued_at, snapshot | unique(evidence_id), unique(reference), unique(refund_id) |
| FinancialAuditEvent | commerce_financialauditevent | id | actor_id → accounts_user.id, payment_id → commerce_membershippayment.id | timestamp, action, previous_state, resulting_state, reason | financial_audit_transition_valid, unique(payment_id, action) |
| FinancialCaseEvent | commerce_financialcaseevent | id | actor_id → accounts_user.id, reconciliation_id → commerce_reconciliationcase.id, refund_id → commerce_refundcase.id | action, detail, recorded_at, key_digest, payload_digest | financial_case_audit_one_subject, unique(actor_id, action, key_digest) |
| MembershipInvoice | commerce_membershipinvoice | id | order_id → commerce_membershiporder.id, payment_id → commerce_membershippayment.id, subscription_id → memberships_subscription.id | reference, issued_at, snapshot | unique(order_id), unique(payment_id), unique(reference), unique(subscription_id) |
| MembershipLead | commerce_membershiplead | id | assigned_to_id → accounts_user.id, created_by_id → accounts_user.id, customer_id → accounts_user.id, interested_plan_id → memberships_membershipplan.id, venue_id → catalogue_venue.id | reference, prospect_name, prospect_email, prospect_phone, preferred_interval, status, follow_up_at, notes, created_at, updated_at | commerce_lead_contact_present, commerce_lead_interval_valid, commerce_lead_status_valid, unique(reference) |
| MembershipOrder | commerce_membershiporder | id | cancelled_by_id → accounts_user.id, created_by_id → accounts_user.id, customer_id → accounts_user.id, lead_id → commerce_membershiplead.id, originating_venue_id → catalogue_venue.id, plan_id → memberships_membershipplan.id, plan_venue_id → catalogue_venue.id, plan_version_id → memberships_membershipplanversion.id, price_id → memberships_membershipprice.id, tax_profile_id → commerce_taxprofile.id | reference, provenance, status, interval, currency, gross_amount_minor, base_amount_minor, tax_amount_minor, total_amount_minor, terms_snapshot, tax_snapshot, expires_at, paid_at, cancelled_at, cancellation_reason, created_at, updated_at | commerce_order_amounts_valid, commerce_order_cancellation_state_valid, commerce_order_currency_valid, commerce_order_expiry_after_creation, commerce_order_interval_valid, commerce_order_lifecycle_status, commerce_order_paid_state_valid, commerce_order_provenance_valid, commerce_order_staff_venue_required, unique(reference) |
| MembershipPayment | commerce_membershippayment | id | order_id → commerce_membershiporder.id, recorded_by_id → accounts_user.id, reviewed_by_id → accounts_user.id | reference, method, currency, amount_minor, claimed_paid_at, external_digest, external_mask, reserved_reference, verified_order_key, status, created_at, reviewed_at, received_at, received_amount_minor, evidence_digest, evidence_mask, outcome_reason | commerce_membershippayment_chk_1, commerce_membershippayment_chk_2, financial_payment_evidence_valid, financial_payment_reference_valid, financial_payment_review_valid, financial_payment_terms_valid, unique(evidence_digest), unique(reference), unique(reserved_reference), unique(verified_order_key) |
| OrderRequest | commerce_orderrequest | id | actor_id → accounts_user.id, customer_id → accounts_user.id, order_id → commerce_membershiporder.id | operation, key_digest, payload_digest, created_at | unique(customer_id, actor_id, operation, key_digest) |
| PaymentReceipt | commerce_paymentreceipt | id | invoice_id → commerce_membershipinvoice.id | reference, issued_at | unique(invoice_id), unique(reference) |
| PaymentRequest | commerce_paymentrequest | id | actor_id → accounts_user.id, payment_id → commerce_membershippayment.id | operation, key_digest, payload_digest, created_at | financial_request_operation, unique(actor_id, operation, key_digest) |
| ReconciliationCase | commerce_reconciliationcase | id | evidence_id → commerce_refundevidence.id, opened_by_id → accounts_user.id, order_id → commerce_membershiporder.id, payment_id → commerce_membershippayment.id | reference, kind, status, dedupe_digest, evidence_mask, opened_at, outcome, resolved_at | reconciliation_state_check, reconciliation_subject_check, unique(dedupe_digest), unique(evidence_id), unique(reference) |
| RefundCase | commerce_refundcase | id | decided_by_id → accounts_user.id, payment_id → commerce_membershippayment.id, requested_by_id → accounts_user.id | reference, reason, support_digest, support_mask, requested_at, status, approved_amount_minor, decided_at, finalized_at, active_source | commerce_refundcase_chk_1, refund_decision_check, refund_reason_amount_check, unique(active_source), unique(reference) |
| RefundEvidence | commerce_refundevidence | id | recorded_by_id → accounts_user.id, refund_id → commerce_refundcase.id, reviewed_by_id → accounts_user.id | reference, recorded_at, method, amount_minor, returned_at, movement_digest, movement_mask, reserved_movement, destination_digest, destination_mask, destination_kind, status, reviewed_at, confirmation_digest, verified_case | commerce_refundevidence_chk_1, refund_evidence_review_check, refund_evidence_terms_check, refund_verified_proof_check, unique(confirmation_digest), unique(reference), unique(reserved_movement), unique(verified_case) |
| TaxProfile | commerce_taxprofile | id | published_by_id → accounts_user.id, venue_id → catalogue_venue.id | reference, name, state, tax_treatment, currency, tax_label, total_tax_bps, components_spec, tax_code, issuer_registration, is_synthetic, is_verified_for_production, published_at, retired_at, published_scope_key, created_at, updated_at | commerce_tax_profile_bps_currency_valid, commerce_tax_profile_state_valid, commerce_tax_profile_timeline_valid, commerce_tax_profile_treatment_valid, commerce_tax_profile_zero_bps_when_non_taxable, commerce_taxprofile_chk_1, unique(published_scope_key), unique(reference) |

```mermaid
erDiagram
  commerce_adjustmentdocument
  commerce_financialauditevent
  commerce_financialcaseevent
  commerce_membershipinvoice
  commerce_membershiplead
  commerce_membershiporder
  commerce_membershippayment
  commerce_orderrequest
  commerce_paymentreceipt
  commerce_paymentrequest
  commerce_reconciliationcase
  commerce_refundcase
  commerce_refundevidence
  commerce_taxprofile
  commerce_refundevidence ||..o| commerce_adjustmentdocument : "evidence_id"
  commerce_membershipinvoice |o..o{ commerce_adjustmentdocument : "original_invoice_id"
  commerce_refundcase ||..o| commerce_adjustmentdocument : "refund_id"
  accounts_user ||..o{ commerce_financialauditevent : "actor_id"
  commerce_membershippayment ||..o{ commerce_financialauditevent : "payment_id"
  accounts_user ||..o{ commerce_financialcaseevent : "actor_id"
  commerce_reconciliationcase |o..o{ commerce_financialcaseevent : "reconciliation_id"
  commerce_refundcase |o..o{ commerce_financialcaseevent : "refund_id"
  commerce_membershiporder ||..o| commerce_membershipinvoice : "order_id"
  commerce_membershippayment ||..o| commerce_membershipinvoice : "payment_id"
  memberships_subscription ||..o| commerce_membershipinvoice : "subscription_id"
  accounts_user |o..o{ commerce_membershiplead : "assigned_to_id"
  accounts_user ||..o{ commerce_membershiplead : "created_by_id"
  accounts_user |o..o{ commerce_membershiplead : "customer_id"
  memberships_membershipplan |o..o{ commerce_membershiplead : "interested_plan_id"
  catalogue_venue ||..o{ commerce_membershiplead : "venue_id"
  accounts_user |o..o{ commerce_membershiporder : "cancelled_by_id"
  accounts_user ||..o{ commerce_membershiporder : "created_by_id"
  accounts_user ||..o{ commerce_membershiporder : "customer_id"
  commerce_membershiplead |o..o{ commerce_membershiporder : "lead_id"
  catalogue_venue |o..o{ commerce_membershiporder : "originating_venue_id"
  memberships_membershipplan ||..o{ commerce_membershiporder : "plan_id"
  catalogue_venue |o..o{ commerce_membershiporder : "plan_venue_id"
  memberships_membershipplanversion ||..o{ commerce_membershiporder : "plan_version_id"
  memberships_membershipprice ||..o{ commerce_membershiporder : "price_id"
  commerce_taxprofile ||..o{ commerce_membershiporder : "tax_profile_id"
  commerce_membershiporder ||..o{ commerce_membershippayment : "order_id"
  accounts_user ||..o{ commerce_membershippayment : "recorded_by_id"
  accounts_user |o..o{ commerce_membershippayment : "reviewed_by_id"
  accounts_user ||..o{ commerce_orderrequest : "actor_id"
  accounts_user ||..o{ commerce_orderrequest : "customer_id"
  commerce_membershiporder ||..o{ commerce_orderrequest : "order_id"
  commerce_membershipinvoice ||..o| commerce_paymentreceipt : "invoice_id"
  accounts_user ||..o{ commerce_paymentrequest : "actor_id"
  commerce_membershippayment ||..o{ commerce_paymentrequest : "payment_id"
  commerce_refundevidence |o..o| commerce_reconciliationcase : "evidence_id"
  accounts_user ||..o{ commerce_reconciliationcase : "opened_by_id"
  commerce_membershiporder ||..o{ commerce_reconciliationcase : "order_id"
  commerce_membershippayment |o..o{ commerce_reconciliationcase : "payment_id"
  accounts_user |o..o{ commerce_refundcase : "decided_by_id"
  commerce_membershippayment ||..o{ commerce_refundcase : "payment_id"
  accounts_user ||..o{ commerce_refundcase : "requested_by_id"
  accounts_user ||..o{ commerce_refundevidence : "recorded_by_id"
  commerce_refundcase ||..o{ commerce_refundevidence : "refund_id"
  accounts_user |o..o{ commerce_refundevidence : "reviewed_by_id"
  accounts_user |o..o{ commerce_taxprofile : "published_by_id"
  catalogue_venue |o..o{ commerce_taxprofile : "venue_id"
```

### coaching

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| AttendanceEvent | coaching_attendanceevent | id | actor_id → accounts_user.id, attendance_id → coaching_trainingattendance.id | revision, previous_status, status, method, checked_in_at, reason, recorded_at | attendance_correction_reason, attendance_event_prior_state, attendance_event_status_valid, coaching_attendanceevent_chk_1, unique(attendance_id, revision) |
| AttendanceFinalization | coaching_attendancefinalization | id | actor_id → accounts_user.id, session_id → coaching_trainingsession.id | reason, disposition, finalized_at | attendance_disposition_reason, unique(session_id) |
| CoachProfile | coaching_coachprofile | id | primary_sport_id → catalogue_sport.id, user_id → accounts_user.id | reference, display_name, portrait, biography, experience_years, philosophy, focus, status, is_synthetic, created_at, updated_at | coach_experience_valid, coach_status_valid, coaching_coachprofile_chk_1, unique(reference), unique(user_id) |
| CoachProfile_specializations (implicit) | coaching_coachprofile_specializations | id | coachprofile_id → coaching_coachprofile.id, sport_id → catalogue_sport.id | — | unique(coachprofile_id, sport_id) |
| CoachProfile_venues (implicit) | coaching_coachprofile_venues | id | coachprofile_id → coaching_coachprofile.id, venue_id → catalogue_venue.id | — | unique(coachprofile_id, venue_id) |
| EnrolmentEvent | coaching_enrolmentevent | id | actor_id → accounts_user.id, enrolment_id → coaching_trainingenrolment.id | from_status, to_status, reason, recorded_at | — |
| EnrolmentRequest | coaching_enrolmentrequest | id | actor_id → accounts_user.id, enrolment_id → coaching_trainingenrolment.id | key_digest, payload_digest, created_at | unique(actor_id, key_digest) |
| Qualification | coaching_qualification | id | coach_id → coaching_coachprofile.id | title, issuer | unique(coach_id, title, issuer) |
| SessionChange | coaching_sessionchange | id | actor_id → accounts_user.id, session_id → coaching_trainingsession.id | revision, recorded_at, snapshot | coaching_sessionchange_chk_1, unique(session_id, revision) |
| SessionCoach | coaching_sessioncoach | id | coach_id → coaching_coachprofile.id, session_id → coaching_trainingsession.id | — | unique(session_id, coach_id) |
| TrainingAttendance | coaching_trainingattendance | id | enrolment_id → coaching_trainingenrolment.id, recorded_by_id → accounts_user.id | status, method, checked_in_at, revision, created_at, updated_at | attendance_checkin_evidence, attendance_method_valid, attendance_positive_revision, attendance_status_valid, coaching_trainingattendance_chk_1, unique(enrolment_id) |
| TrainingBatch | coaching_trainingbatch | id | created_by_id → accounts_user.id, programme_id → coaching_trainingprogramme.id, updated_by_id → accounts_user.id | reference, name, created_at, updated_at, is_synthetic | unique(programme_id, name), unique(reference) |
| TrainingEnrolment | coaching_trainingenrolment | id | customer_id → accounts_user.id, session_id → coaching_trainingsession.id | reference, status, active, created_at, updated_at, confirmed_at, waitlisted_at, closed_at, is_synthetic | training_enrolment_active, training_enrolment_lifecycle, training_enrolment_status, unique(reference), unique(session_id, customer_id, active) |
| TrainingProgramme | coaching_trainingprogramme | id | sport_id → catalogue_sport.id, venue_id → catalogue_venue.id | reference, name, description, objectives, audience, level, duration_minutes, status, is_synthetic, created_at, updated_at | coaching_trainingprogramme_chk_1, training_duration_positive, training_level_valid, training_status_valid, unique(reference) |
| TrainingProgramme_coaches (implicit) | coaching_trainingprogramme_coaches | id | coachprofile_id → coaching_coachprofile.id, trainingprogramme_id → coaching_trainingprogramme.id | — | unique(trainingprogramme_id, coachprofile_id) |
| TrainingProgramme_facilities (implicit) | coaching_trainingprogramme_facilities | id | facility_id → catalogue_facility.id, trainingprogramme_id → coaching_trainingprogramme.id | — | unique(trainingprogramme_id, facility_id) |
| TrainingSession | coaching_trainingsession | id | batch_id → coaching_trainingbatch.id, created_by_id → accounts_user.id, facility_id → catalogue_facility.id, updated_by_id → accounts_user.id | reference, starts_at, ends_at, local_date, time_zone, enrolment_capacity, status, cancellation_reason, cancelled_at, completed_at, allocation_key, revision, created_at, updated_at | coaching_trainingsession_chk_1, coaching_trainingsession_chk_2, session_lifecycle_valid, session_positive_interval, session_positive_revision, training_enrolment_capacity, unique(allocation_key), unique(reference) |

```mermaid
erDiagram
  coaching_attendanceevent
  coaching_attendancefinalization
  coaching_coachprofile
  coaching_coachprofile_specializations
  coaching_coachprofile_venues
  coaching_enrolmentevent
  coaching_enrolmentrequest
  coaching_qualification
  coaching_sessionchange
  coaching_sessioncoach
  coaching_trainingattendance
  coaching_trainingbatch
  coaching_trainingenrolment
  coaching_trainingprogramme
  coaching_trainingprogramme_coaches
  coaching_trainingprogramme_facilities
  coaching_trainingsession
  accounts_user ||..o{ coaching_attendanceevent : "actor_id"
  coaching_trainingattendance ||..o{ coaching_attendanceevent : "attendance_id"
  accounts_user ||..o{ coaching_attendancefinalization : "actor_id"
  coaching_trainingsession ||..o| coaching_attendancefinalization : "session_id"
  catalogue_sport ||..o{ coaching_coachprofile : "primary_sport_id"
  accounts_user ||..o| coaching_coachprofile : "user_id"
  coaching_coachprofile ||..o{ coaching_coachprofile_specializations : "coachprofile_id"
  catalogue_sport ||..o{ coaching_coachprofile_specializations : "sport_id"
  coaching_coachprofile ||..o{ coaching_coachprofile_venues : "coachprofile_id"
  catalogue_venue ||..o{ coaching_coachprofile_venues : "venue_id"
  accounts_user |o..o{ coaching_enrolmentevent : "actor_id"
  coaching_trainingenrolment ||..o{ coaching_enrolmentevent : "enrolment_id"
  accounts_user ||..o{ coaching_enrolmentrequest : "actor_id"
  coaching_trainingenrolment ||..o{ coaching_enrolmentrequest : "enrolment_id"
  coaching_coachprofile ||..o{ coaching_qualification : "coach_id"
  accounts_user ||..o{ coaching_sessionchange : "actor_id"
  coaching_trainingsession ||..o{ coaching_sessionchange : "session_id"
  coaching_coachprofile ||..o{ coaching_sessioncoach : "coach_id"
  coaching_trainingsession ||..o{ coaching_sessioncoach : "session_id"
  coaching_trainingenrolment ||..o| coaching_trainingattendance : "enrolment_id"
  accounts_user ||..o{ coaching_trainingattendance : "recorded_by_id"
  accounts_user ||..o{ coaching_trainingbatch : "created_by_id"
  coaching_trainingprogramme ||..o{ coaching_trainingbatch : "programme_id"
  accounts_user ||..o{ coaching_trainingbatch : "updated_by_id"
  accounts_user ||..o{ coaching_trainingenrolment : "customer_id"
  coaching_trainingsession ||..o{ coaching_trainingenrolment : "session_id"
  catalogue_sport ||..o{ coaching_trainingprogramme : "sport_id"
  catalogue_venue ||..o{ coaching_trainingprogramme : "venue_id"
  coaching_coachprofile ||..o{ coaching_trainingprogramme_coaches : "coachprofile_id"
  coaching_trainingprogramme ||..o{ coaching_trainingprogramme_coaches : "trainingprogramme_id"
  catalogue_facility ||..o{ coaching_trainingprogramme_facilities : "facility_id"
  coaching_trainingprogramme ||..o{ coaching_trainingprogramme_facilities : "trainingprogramme_id"
  coaching_trainingbatch ||..o{ coaching_trainingsession : "batch_id"
  accounts_user ||..o{ coaching_trainingsession : "created_by_id"
  catalogue_facility ||..o{ coaching_trainingsession : "facility_id"
  accounts_user ||..o{ coaching_trainingsession : "updated_by_id"
```

### equipment

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| EquipmentAsset | equipment_equipmentasset | id | stock_id → equipment_venueequipmentstock.id | reference, asset_code, condition, operational_status, notes, is_synthetic, created_at, updated_at | equipment_asset_cond_valid, equipment_asset_op_valid, unique(asset_code), unique(reference) |
| EquipmentAuditEvent | equipment_equipmentauditevent | id | actor_id → accounts_user.id, asset_id → equipment_equipmentasset.id, maintenance_id → equipment_equipmentmaintenance.id, rental_id → equipment_equipmentrental.id, stock_id → equipment_venueequipmentstock.id | kind, previous_state, new_state, quantity_delta, reason, recorded_at | — |
| EquipmentItem | equipment_equipmentitem | id | — | reference, slug, name, category, tracking_mode, description, brand_model, specifications, hotspots, image, image_alt, status, is_synthetic, created_at, updated_at | equipment_image_alt_pair, equipment_item_status_valid, equipment_tracking_mode_valid, unique(reference), unique(slug) |
| EquipmentItem_sports (implicit) | equipment_equipmentitem_sports | id | equipmentitem_id → equipment_equipmentitem.id, sport_id → catalogue_sport.id | — | unique(equipmentitem_id, sport_id) |
| EquipmentMaintenance | equipment_equipmentmaintenance | id | asset_id → equipment_equipmentasset.id, cleared_by_id → accounts_user.id, opened_by_id → accounts_user.id, stock_id → equipment_venueequipmentstock.id | reference, quantity, status, reason, reported_condition, clearance_condition, clearance_notes, opened_at, cleared_at, is_synthetic | equipment_equipmentmaintenance_chk_1, equipment_maint_cleared_pair, equipment_maint_qty_positive, equipment_maint_status_valid, unique(reference) |
| EquipmentRental | equipment_equipmentrental | id | customer_id → accounts_user.id, enrolment_id → coaching_trainingenrolment.id, issued_by_id → accounts_user.id, reservation_id → reservations_reservation.id, returned_by_id → accounts_user.id, stock_id → equipment_venueequipmentstock.id | reference, quantity, issued_quantity, returned_quantity, damaged_returned_quantity, starts_at, due_at, status, issued_at, returned_at, return_condition, inspection_notes, cancelled_at, cancellation_reason, is_synthetic, created_at, updated_at | equipment_dmg_lte_returned, equipment_equipmentrental_chk_1, equipment_equipmentrental_chk_2, equipment_equipmentrental_chk_3, equipment_equipmentrental_chk_4, equipment_issued_lte_qty, equipment_one_commitment, equipment_rental_bounds, equipment_rental_qty_positive, equipment_rental_status_valid, equipment_returned_lte_issued, unique(reference) |
| EquipmentRentalAsset | equipment_equipmentrentalasset | id | asset_id → equipment_equipmentasset.id, rental_id → equipment_equipmentrental.id | issued_at, returned_at, return_condition, inspection_notes, outstanding | equipment_asset_handover_state, unique(asset_id, outstanding), unique(rental_id, asset_id) |
| EquipmentRequest | equipment_equipmentrequest | id | actor_id → accounts_user.id, rental_id → equipment_equipmentrental.id | operation, key_digest, payload_digest, created_at | unique(actor_id, operation, key_digest) |
| VenueEquipmentStock | equipment_venueequipmentstock | id | item_id → equipment_equipmentitem.id, venue_id → catalogue_venue.id | reference, total_quantity, maintenance_quantity, damaged_quantity, is_active, created_at, updated_at | equipment_damaged_lte_total, equipment_maint_lte_total, equipment_unavailable_lte_total, equipment_venueequipmentstock_chk_1, equipment_venueequipmentstock_chk_2, equipment_venueequipmentstock_chk_3, unique(reference), unique(venue_id, item_id) |

```mermaid
erDiagram
  equipment_equipmentasset
  equipment_equipmentauditevent
  equipment_equipmentitem
  equipment_equipmentitem_sports
  equipment_equipmentmaintenance
  equipment_equipmentrental
  equipment_equipmentrentalasset
  equipment_equipmentrequest
  equipment_venueequipmentstock
  equipment_venueequipmentstock ||..o{ equipment_equipmentasset : "stock_id"
  accounts_user ||..o{ equipment_equipmentauditevent : "actor_id"
  equipment_equipmentasset |o..o{ equipment_equipmentauditevent : "asset_id"
  equipment_equipmentmaintenance |o..o{ equipment_equipmentauditevent : "maintenance_id"
  equipment_equipmentrental |o..o{ equipment_equipmentauditevent : "rental_id"
  equipment_venueequipmentstock ||..o{ equipment_equipmentauditevent : "stock_id"
  equipment_equipmentitem ||..o{ equipment_equipmentitem_sports : "equipmentitem_id"
  catalogue_sport ||..o{ equipment_equipmentitem_sports : "sport_id"
  equipment_equipmentasset |o..o{ equipment_equipmentmaintenance : "asset_id"
  accounts_user |o..o{ equipment_equipmentmaintenance : "cleared_by_id"
  accounts_user ||..o{ equipment_equipmentmaintenance : "opened_by_id"
  equipment_venueequipmentstock ||..o{ equipment_equipmentmaintenance : "stock_id"
  accounts_user ||..o{ equipment_equipmentrental : "customer_id"
  coaching_trainingenrolment |o..o{ equipment_equipmentrental : "enrolment_id"
  accounts_user |o..o{ equipment_equipmentrental : "issued_by_id"
  reservations_reservation |o..o{ equipment_equipmentrental : "reservation_id"
  accounts_user |o..o{ equipment_equipmentrental : "returned_by_id"
  equipment_venueequipmentstock ||..o{ equipment_equipmentrental : "stock_id"
  equipment_equipmentasset ||..o{ equipment_equipmentrentalasset : "asset_id"
  equipment_equipmentrental ||..o{ equipment_equipmentrentalasset : "rental_id"
  accounts_user ||..o{ equipment_equipmentrequest : "actor_id"
  equipment_equipmentrental ||..o{ equipment_equipmentrequest : "rental_id"
  equipment_equipmentitem ||..o{ equipment_venueequipmentstock : "item_id"
  catalogue_venue ||..o{ equipment_venueequipmentstock : "venue_id"
```

### athlete_progress

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| Achievement | athlete_progress_achievement | id | — | slug, name, description, category, rarity, rule, threshold, version, active | achievement_positive_rule, achievement_rule_supported, athlete_progress_achievement_chk_1, athlete_progress_achievement_chk_2, unique(slug) |
| Award | athlete_progress_award | id | achievement_id → athlete_progress_achievement.id, customer_id → accounts_user.id | earned_at, eligible | unique(customer_id, achievement_id) |
| AwardEvent | athlete_progress_awardevent | id | award_id → athlete_progress_award.id | kind, evidence, recorded_at | — |

```mermaid
erDiagram
  athlete_progress_achievement
  athlete_progress_award
  athlete_progress_awardevent
  athlete_progress_achievement ||..o{ athlete_progress_award : "achievement_id"
  accounts_user ||..o{ athlete_progress_award : "customer_id"
  athlete_progress_award ||..o{ athlete_progress_awardevent : "award_id"
```

### sports_events

| Model | MySQL table | PK | Foreign keys | Data columns | Checks and uniqueness |
| --- | --- | --- | --- | --- | --- |
| Event | sports_events_event | id | facility_id → catalogue_facility.id, sport_id → catalogue_sport.id | reference, title, category, description, organizer, eligibility, starts_at, ends_at, opens_at, closes_at, time_zone, capacity, status, featured, is_synthetic, revision, published_at | event_positive_capacity_revision, event_publication_state, event_valid_category, event_valid_status, event_valid_windows, sports_events_event_chk_1, sports_events_event_chk_2, unique(reference) |
| EventAudit | sports_events_eventaudit | id | actor_id → accounts_user.id, event_id → sports_events_event.id, registration_id → sports_events_registration.id | kind, previous, current, reason, revision, snapshot, recorded_at | sports_events_eventaudit_chk_1 |
| Registration | sports_events_registration | id | checked_in_by_id → accounts_user.id, customer_id → accounts_user.id, event_id → sports_events_event.id | reference, status, queued_at, promoted_at, checked_in_at, created_at | event_checkin_requires_confirmed, event_queue_has_time, event_registration_valid_status, unique(event_id, customer_id), unique(reference) |
| RegistrationRequest | sports_events_registrationrequest | id | customer_id → accounts_user.id, registration_id → sports_events_registration.id | key, signature | unique(customer_id, key) |

```mermaid
erDiagram
  sports_events_event
  sports_events_eventaudit
  sports_events_registration
  sports_events_registrationrequest
  catalogue_facility ||..o{ sports_events_event : "facility_id"
  catalogue_sport ||..o{ sports_events_event : "sport_id"
  accounts_user ||..o{ sports_events_eventaudit : "actor_id"
  sports_events_event ||..o{ sports_events_eventaudit : "event_id"
  sports_events_registration |o..o{ sports_events_eventaudit : "registration_id"
  accounts_user |o..o{ sports_events_registration : "checked_in_by_id"
  accounts_user ||..o{ sports_events_registration : "customer_id"
  sports_events_event ||..o{ sports_events_registration : "event_id"
  accounts_user ||..o{ sports_events_registrationrequest : "customer_id"
  sports_events_registration ||..o{ sports_events_registrationrequest : "registration_id"
```
