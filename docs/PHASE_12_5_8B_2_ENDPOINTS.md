# Phase 12.5.8B.2 endpoint availability

These 162 entries come from the Django URL resolver. Each entry covers the methods implemented by its view. The Admin mount represents Django Admin and its model routes. Production identity and workflows default to closed. Published public discovery remains available. Synthetic operational records require the separate demo switch.

| Route | Access | Production status |
| --- | --- | --- |
| `/healthz/` | Public health probe | Available |
| `/api/health/` | Public health probe | Available |
| `/api/health/database/` | Public health probe | Available |
| `/api/auth/google/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/auth/google/challenge/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/auth/logout/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/auth/me/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/auth/token/refresh/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/auth/token/verify/` | Public authentication entry or session-bound credential | Identity gate |
| `/admin/` | Separate restricted ingress and verified MFA administrator | Disabled with Admin host unset |
| `/api/v1/auth/mfa/` | Privileged session with pending or enrolled MFA | Identity gate |
| `/api/v1/auth/session/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/v1/auth/register/` | Email proof | Local only |
| `/api/v1/auth/email/resend/` | Email proof | Local only |
| `/api/v1/auth/email/verify/` | Email proof | Local only |
| `/api/v1/auth/login/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/v1/auth/logout/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/v1/auth/profile/` | Authenticated with route-specific verified identity or fresh proof | Identity gate |
| `/api/v1/auth/password/forgot/` | Email proof | Local only |
| `/api/v1/auth/password/reset/` | Email proof | Local only |
| `/api/v1/auth/reauthenticate/` | Authenticated with route-specific verified identity or fresh proof | Identity gate |
| `/api/v1/auth/venues/<slug:slug>/access/` | Authenticated with route-specific verified identity or fresh proof | Identity gate |
| `/api/v1/auth/google/challenge/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/v1/auth/google/sign-in/` | Public authentication entry or session-bound credential | Identity gate |
| `/api/v1/auth/google/verify-email/` | Email proof | Local only |
| `/api/v1/auth/google/link/` | Authenticated with route-specific verified identity or fresh proof | Identity gate |
| `/api/v1/auth/google/unlink/` | Authenticated with route-specific verified identity or fresh proof | Identity gate |
| `/api/v1/auth/password/add/start/` | Email proof | Local only |
| `/api/v1/auth/password/add/complete/` | Email proof | Local only |
| `/api/v1/reservations/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/reservations/<str:reference>/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/reservations/<str:reference>/cancel/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/subscriptions/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/subscriptions/current/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/subscriptions/<str:reference>/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/passes/current/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/passes/verify/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/passes/<str:reference>/rotate/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/orders/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/<str:reference>/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/<str:reference>/cancel/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/<str:reference>/payments/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/<str:reference>/receipt/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/<str:reference>/refunds/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/refunds/<str:reference>/withdraw/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/orders/adjustments/<str:reference>/` | Verified customer; own financial records | Workflow gate for reads; writes local only |
| `/api/v1/sales/leads/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/sales/leads/<str:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/sales/customers/lookup/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/sales/orders/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/orders/<str:reference>/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/orders/<str:reference>/cancel/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/orders/<str:reference>/payments/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/orders/<str:reference>/receipt/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/payments/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/payments/<str:reference>/verify/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/payments/<str:reference>/reject/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/orders/<str:reference>/refunds/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/orders/<str:reference>/audit/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/refunds/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/refunds/<str:reference>/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/refunds/<str:reference>/<str:action>/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/reconciliations/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/reconciliations/<str:reference>/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/sales/adjustments/<str:reference>/` | Authorized commerce staff with venue scope | Workflow gate for reads; financial writes local only |
| `/api/v1/coaching/coaches/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/coaches/<uuid:reference>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/programmes/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/programmes/<uuid:reference>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/staff/options/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/coaches/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/coaches/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/programmes/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/programmes/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/me/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/me/sessions/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/coaches/<uuid:reference>/schedule/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/programmes/<uuid:reference>/schedule/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/staff/schedule/options/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/schedule/calendar/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/schedule/batches/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/schedule/batches/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/schedule/sessions/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/schedule/sessions/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/sessions/<uuid:reference>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/coaching/training/sessions/<uuid:reference>/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/coaching/training/enrolments/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/coaching/training/enrolments/<uuid:reference>/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/coaching/staff/enrolment/sessions/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/enrolment/sessions/<uuid:reference>/lookup/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/enrolment/sessions/<uuid:reference>/enrolments/<uuid:enrolment_reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/me/sessions/<uuid:reference>/roster/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/sessions/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/sessions/<uuid:reference>/lookup/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/sessions/<uuid:reference>/check-in/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/sessions/<uuid:reference>/mark/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/sessions/<uuid:reference>/corrections/<uuid:enrolment>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/staff/attendance/sessions/<uuid:reference>/finalize/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/coaching/training/attendance/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/equipment/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/equipment/<uuid:reference>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/equipment/me/rentals/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/equipment/me/rentals/<uuid:reference>/cancel/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/equipment/me/commitments/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/equipment/staff/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/items/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/items/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/items/<uuid:reference>/stocks/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/stocks/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/stocks/<uuid:reference>/maintenance/<uuid:case_reference>/clear/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/stocks/<uuid:reference>/adjust/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/stocks/<uuid:reference>/register/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/stocks/<uuid:reference>/retire/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/stocks/<uuid:reference>/maintenance/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/rentals/<uuid:reference>/issue/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/rentals/<uuid:reference>/return/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/equipment/staff/rentals/<uuid:reference>/cancel/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/progress/me/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/progress/me/timeline/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/progress/me/achievements/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/progress/me/achievements/<slug:slug>/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/events/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/events/<uuid:reference>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/events/me/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/events/me/register/<uuid:reference>/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/events/me/<uuid:reference>/cancel/` | Verified athlete; own records and eligible venue where applicable | Workflow gate |
| `/api/v1/events/staff/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/events/staff/<uuid:reference>/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/events/staff/<uuid:reference>/lifecycle/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/events/staff/<uuid:reference>/roster/<uuid:registration>/check-in/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/events/staff/<uuid:reference>/roster/<uuid:registration>/cancel/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/dashboard/` | Verified session; athlete ownership or staff venue scope | Workflow gate |
| `/api/v1/analytics/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/analytics/export/` | Authorized staff role and venue scope | Workflow gate |
| `/api/v1/clubs/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/clubs/media/<uuid:reference>/` | Published media or verified applicant/platform reviewer | Public when published; workflow gate for private media |
| `/api/v1/clubs/<slug:slug>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/club-owner/applications/` | Verified applicant; own application | Workflow gate |
| `/api/v1/club-owner/applications/<uuid:reference>/` | Verified applicant; own application | Workflow gate |
| `/api/v1/club-owner/applications/<uuid:reference>/media/<slug:slot>/` | Verified applicant; own application | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/reservations/<str:reference>/cancel/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/membership-plans/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/membership-plans/<slug:plan_slug>/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/facilities/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/facilities/<slug:facility_slug>/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/facilities/<slug:facility_slug>/closures/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-owner/workspaces/<slug:slug>/staff/` | Assigned club owner with venue scope | Workflow gate |
| `/api/v1/club-review/` | Verified platform administrator with MFA and fresh proof for approvals | Workflow gate |
| `/api/v1/club-review/<uuid:reference>/` | Verified platform administrator with MFA and fresh proof for approvals | Workflow gate |
| `/api/v1/membership-plans/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/membership-plans/<slug:slug>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/sports/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/sports/<slug:slug>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/venues/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/venues/<slug:venue_slug>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/facilities/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/venues/<slug:venue_slug>/facilities/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/venues/<slug:venue_slug>/facilities/<slug:facility_slug>/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/venues/<slug:venue_slug>/facilities/<slug:facility_slug>/availability/` | Public published catalogue and availability | Available; synthetic visibility separately gated |
| `/api/v1/venues/<slug:venue_slug>/facilities/<slug:facility_slug>/booking-availability/` | Public published catalogue and availability | Available; synthetic visibility separately gated |

Operator-only commands sit outside the HTTP router. Local seed commands, simulated payments and tax, development provisioning, local mail and development GIS retain their local guards. Hosted demo initialization requires separate approval and a verified TLS database target.
