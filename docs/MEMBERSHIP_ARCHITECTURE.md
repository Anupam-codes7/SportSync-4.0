# Membership architecture · Phase 3A–B

Membership is a separate catalogue domain. Account identity stays with Django User, operational authority stays with venue roles and platform permissions, and venue scope references the existing Venue. Customer subscriptions, orders, payments, invoices and passes are separate records with their own lifecycles. The local synthetic payment workflow links them only after independent verification. [Financial architecture](COMMERCE_ARCHITECTURE.md)

| Model | Ownership and integrity |
| --- | --- |
| `MembershipPlan` | Stable unique slug and immutable synthetic flag. A plan has multiple versions. |
| `MembershipPlanVersion` | Unique positive number per plan, name and descriptions, arbitrary tier, display order, appearance, global or single-venue scope, purchase availability and lifecycle timestamps. A generated MySQL key is unique for published rows, allowing one current published version per plan. |
| `MembershipPrice` | One amount per version and billing interval. The current currency is INR and the intervals are monthly and annual. Amounts are whole paise from zero through the largest exactly representable JavaScript integer. |
| `MembershipBenefit` | One row per version and benefit kind. A row includes its description, state and display order. Discounts require 1–10,000 integer basis points and planned status. Other kinds carry no rate. |

Prices use integers from end to end. One rupee is 100 paise and 100 basis points represent 1%. Suggested future rounding for derived amounts is decimal half-up at the approved calculation boundary. Invoice and tax rounding policies require approval before use. [Reserve Bank of India currency FAQ](https://www.rbi.org.in/scripts/faqview.aspx/Scripts/FAQView.aspx?Id=136)

The faculty designates the published synthetic amounts as provisional tax-inclusive display totals. The public catalogue has no explicit tax field. The commerce order and demonstration invoice preserve the applied tax treatment and amounts from the order snapshot. Operational tax applicability, rates, registration details, breakdowns and rounding require approval. Existing published versions retain their terms. [CBIC invoice rules](https://cbic-gst.gov.in/gst-invoice-rules.html)

## Lifecycle and administration

Drafts can be edited until publication. A publish action requires a price, a benefit and a published venue when venue-scoped. It refuses publication while another version is current. Retire that version explicitly, then publish a newer draft. Effective windows are `[publishedAt, retiredAt)` in UTC. This permits an intentional catalogue gap between the two actions. Changing contractual values always requires a new version.

The plan row is locked for draft saves, price and benefit edits and lifecycle transitions. Lifecycle state and Django audit entries commit together. Plan and version identities, published or retired terms and history are protected in the supported application write paths. Queryset bulk writes are blocked. Database constraints provide independent checks for relationships, state, uniqueness, prices and benefit configuration. Direct SQL sits outside the draft and lifecycle guard, so operational writers use the approved application path. [MySQL generated columns](https://dev.mysql.com/doc/refman/8.4/en/create-table-generated-columns.html)

Active verified platform superadmins use gated Django admin to create plans, edit drafts, publish, retire and read history. Venue staff, including venue admins, receive public catalogue access only at this checkpoint. Django logs changes and lifecycle actions. A verified operator can locate **Membership plans** and **Membership plan versions** in admin. Select one version for a lifecycle action. Published terms are read-only in the admin detail. [Identity permissions and production gate](IDENTITY_ARCHITECTURE.md)

For isolated local fixtures, run `& ./.venv/Scripts/python.exe tools/local_mysql.py manage runtime seed_demo_memberships` after seeding the published synthetic demo venue. It creates the first version for each of the three synthetic plans and preserves existing drafts, publications and retirements. Only a synthetic plan can use the fixture publication path.

## Approval boundaries for later Phase 3

| Boundary | Decisions to approve |
| --- | --- |
| Subscription and validity | Reference the customer and exact purchased version and interval. Activation requires an authorized, verified business event. Approve activation time, venue-local calendar-month and annual validity, month-end and leap-day behavior, expiry, grace periods and suspension. |
| Renewals and plan changes | Approve renewal timing and terms selection, upgrades, downgrades, proration and entitlement changes. Published version changes leave existing contractual terms intact. |
| Sales and venue scope | Approve lead and order ownership, venue-scoped sales and reception actions, overrides and approval authority. Confirm which venue, sport, facility or programme restrictions are required before creating those relationships. Membership remains separate from staff authorization and reservation policy. |
| Orders, invoices and payment | Link the order to immutable price and plan-version terms. Approve invoice numbering, issuer, applicable charges and the verification process for any enabled offline bank transfer, UPI transfer or cash method. Use uniquely reconciled verified payment records. The initial direction is manual verification with no paid gateway, automatic debits or sensitive payment credentials. Generate financial receipts only from verified payments. |
| Refunds and notifications | Approve refund authority, any partial refund and cancellation rules, verification evidence, renewal notices and other event triggers, delivery channels and audit retention. |
| Athlete pass | Resolve the authenticated customer, purchased version, verified activation, subscription status, validity and permitted venue on the server. Approve the verification audience, revocation, expiry and the information a verifier can see before issuing passes. |
