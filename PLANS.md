# Implementation roadmap

Development proceeds one approved subphase at a time. [PROGRESS.md](PROGRESS.md) records the current state and [PRODUCTION_AUDIT.md](PRODUCTION_AUDIT.md) records verification evidence.

The separately approved premium public experience batch follows Phase 4J. It covers discovery, identity navigation, local demonstration content and motion. Phase 5 still requires separate approval.

| Phase 1 checkpoint | Outcome |
| --- | --- |
| 1.1 | Independent Git repository and persistent project documentation |
| 1.2 | React, TypeScript, Vite, and public application routes |
| 1.3 | Track Geometry logo and semantic design tokens |
| 1.4 | Dark, light and system appearance settings |
| 1.5 | Development-only creative lab and reviewed free React Bits patterns |
| 1.6 | Responsive public navigation and cinematic homepage |
| 1.7 | Synchronized sport selection, photography and SVG track progress |
| 1.8 | Animated catalogue with URL-backed search, filtering and sorting |
| 1.9 | Public sport details and related sport navigation |
| 1.10 | Django-managed published catalogue backed by its own MySQL 8.4 instance |
| 1.11 | Visual, functional, accessibility and performance evidence |

## Phase 1R · Velocity Blue creative refinement

| Subphase | Outcome |
| --- | --- |
| 1R.1 · Visual audit | Inspect the existing implementation, record the browser baseline, document the approved direction, and specify acceptance for the token migration. |
| 1R.2 · Design system | Centralize Velocity Blue tokens, replace legacy colour uses and verify theme and contrast behavior. |
| 1R.3 · Logo and typography | Refine the track-lane mark, wordmark, favicon and type hierarchy. |
| 1R.4 · Homepage | Refine the cinematic composition, hero panels, track storytelling, navigation, calls to action and photography treatments. |
| 1R.4V · Velocity in Motion | Extend the homepage with real, appropriately licensed sport video, inclusive discovery imagery and accessible playback controls. |
| 1R.5 · Catalogue and sport surfaces | Refine cards, responsive layouts, filters, metadata and sport detail treatment while preserving public routes and API behavior. |
| 1R.6 · Motion | Complete. Pointer-reactive card lighting, navigation indicators and scroll-linked journey milestones with accessible alternatives. |
| 1R.7 · Verification | Complete. Local public frontend verification and Phase 2 handoff are recorded in the production audit. |

### 1R.2 acceptance criteria

- The approved dark and light palettes are represented by one documented set of primitives. Semantic tokens cover layers, text, interaction states, statuses, charts, photography, shadows and motion. Generic colours appear outside the central tokens only where a standalone asset, browser boot metadata or authored imagery requires them. Verify any standalone values against the canonical tokens.
- Existing shared controls, navigation, footer, hero, ticker, cards, catalogue, sport detail, lab, selection, favicon colours and browser chrome use the new semantic roles. Search tracked presentation sources for legacy colour names and hex values. Green is confined to appropriate status or authored imagery.
- Explicit dark and light choices persist after reload. System follows initial OS preference and a live OS change. Verify first paint and pre-rendered hydration without a flash of the legacy palette or a mismatched theme control.
- Document a contrast matrix for rendered foregrounds, boundaries, indicators and meaningful focus rings in default, hover, active and applicable disabled states. Enforce at least 4.5:1 for normal text, 3:1 for large text and 3:1 for meaningful non-text indicators against the relevant adjacent colours. Inspect text on the actual photos and check authored tones after alpha compositing.
- Run the production build and existing browser regressions. Confirm catalogue search, filtering, sorting and shared URLs against the existing API. Capture representative screenshots at 1440 and 390 in both themes, check the eight required widths for regressions, and record contrast, accessibility and performance evidence. Use the existing database configuration and dependencies.
- Keep the current logo geometry, page content hierarchy and motion patterns while migrating their colours in this subphase. The outstanding design changes are scheduled in 1R.3 through 1R.6.

### 1R.3 acceptance criteria

- Refine the existing forward-lane SVG and wordmark without changing the approved Velocity Blue palette. Align the header, footer and favicon mark around the same geometry. Inspect at 16 and 24 px as well as in the header.
- Establish coordinated display, section, interface and metadata type roles using Barlow Condensed and Inter. Compare a technical face with Inter's tabular figures before adopting any additional font.
- Preserve public navigation, accessible names, theme behavior and page layout. Verify legibility and absence of clipping from 320 to 1920 px. Capture representative desktop and mobile screenshots in dark and light mode.
- Run the production build and applicable browser checks, record evidence and make a local checkpoint. Keep homepage composition, photography crops, card redesign and motion changes in their scheduled subphases.

### 1R.4 acceptance criteria

- Deliver an original Velocity Arena with the approved positioning, tagline, lane mark, colours and type roles. Keep the real catalogue CTA, the athlete journey anchor and genuine published sport selections.
- Resolve the tab-panel labelling race and verify the selected tab, panel, photography, geometry, metadata and detail link during normal-motion, reduced-motion, rapid, keyboard and touch interaction. Check each sport’s focal framing and keep the ticker pause and reduced-motion paths.
- Build an asymmetric homepage discovery section, a native-scroll athlete journey, a final catalogue CTA and a compact branded footer. Use existing public routes and published data. Prepare future homepage feature patterns for later phases.
- Compare against 1R.3 in both themes at the required widths. Verify text and controls, browser regressions, accessibility, theme persistence, image loading, production build and local page stability. Capture evidence and save a local Git checkpoint.

### 1R.4V acceptance criteria

- Deliver a full-width cinematic Arena using the approved headline, logo, typography and Velocity Blue themes. The published catalogue stays the source of sport controls and destinations, and the active panel, footage, poster and trajectory stay aligned under rapid input.
- Review footage and usage rights for all four live sports. Register contributors and sources, optimize desktop and mobile assets, and use the available image fallback if a film fails. Provide a distinct lead discovery image with broader participation.
- Complete the representation correction against the approved `4f12e5c` baseline. Show men and women across the film collection, verify distinct discovery, catalogue and detail imagery, and record the permanent art-direction principle before opening 1R.5.
- Use one muted, inline native player. Give visitors play and pause, respect reduced motion and supported saving signals, and stop playback when hidden, off-screen or replaced. Use a poster-first mobile experience.
- Verify the production build, Chrome interaction, real published data, responsive themes, video loading and error paths, contrast and comparative performance. Save screenshots, a short playable demo where practical and a local checkpoint.

### 1R.5 acceptance criteria

- Bring the first results and controls closer to the top on mobile. Preserve search, discipline filtering, sorting, reset, loading, empty and error states, real counts and deep links with shareable query strings.
- Establish a clear editorial card hierarchy with sport-specific image crops and meaningful setting or format. Keep each real detail destination accessible by mouse, touch and keyboard, with essential metadata visible at rest.
- Refine sport-detail image framing, especially Football at wide widths. Keep summary, setting, format, equipment and related sports readable and anchored to the real record.
- Measure and address the loading-to-footer movement behind the 1R.3 cold detail CLS of 0.118. Verify the catalogue and detail at all eight widths in both themes, and repeat the published API, query, contrast, keyboard, reduced-motion, build and browser checks before the local commit.
- Later gates cover broader browser and assistive-technology evaluation and backend-dependent features.

| Checkpoint | Status and scope |
| --- | --- |
| 1R.5.1 | Audit reported complete in the handover. |
| 1R.5.2 | Compact catalogue heading, filters and reset recovered and verified. |
| 1R.5.3 | Catalogue card hierarchy and full-card links recovered and verified. |
| 1R.5.4 | Artwork and interaction work recovered, with illustration provenance checked in 1R.5.6. |
| 1R.5.5 | Cinematic detail hero recovered, with media layout and framing corrected in 1R.5.6. |
| 1R.5.6 | Published sport facts, equipment and related-sport rail complete and approved. |
| 1R.5.7 | Cold detail loads reserve the first viewport and use detail-only preload hints. See the production audit for the paired measurements. |
| 1R.5.8 | Catalogue and detail loading, error, retry and empty states complete and approved. |
| 1R.5.9 | Final regression verification complete. See the production audit. |
| 1R.5.10 | Phase 1R.5 documentation and local Git checkpoint complete. Phase 1R.6 awaits approval. |

## Future phases

| Future phase | Checkpoints |
| --- | --- |
| 2 · Accounts and first booking | Complete locally. Identity and role scopes → facilities, venues and availability → reservations and cancellations → concurrency verification |
| 3 · Membership and sales | Plans and comparisons → leads and reception workflows → membership, orders, invoices, verified payments, receipts and refunds → related notifications |
| 4 · Coaching and venue operations | 4A coach management, Rotating Cards and programme definitions → 4B session scheduling → 4C enrolment, capacity and waitlists → 4D attendance and check-in → 4E equipment loans, inventory, maintenance and Spin Viewer → 4F athlete progress and Album Rail → 4G venue events and participation |
| 5 · Launch | Accessibility and performance → deployment and restore rehearsal → approved production rollout |

Phases 4A–D cover coaching, scheduling, enrolment and attendance. Phases 4E–G cover equipment, private participation and achievements, and venue-scoped events. Phase 4H covers role-specific dashboards and operational rehearsal. Phase 4I adds scoped historical analytics, operational financial summaries, CSV and print reporting. Phase 4J closes local development with integration, reconciliation and regression. Phase 5 retains security and accessibility readiness, deployment and restore rehearsal, and approved production rollout. Phase 5 requires separate approval. [Dashboard API](docs/DASHBOARD_API.md) · [Analytics API](docs/ANALYTICS_API.md) · [Phase 5 gates](docs/LOCAL_RELEASE.md)

### Phase 2 implementation sequence

Phase 2 is complete for local development. Phases 2.1A–I closed local identity, Phases 2.2A–E closed local facility discovery, Phases 2.3A–D delivered the reservation journey, and Phase 2.4 verified concurrent integrity. [Phase 2.4 evidence](PRODUCTION_AUDIT.md#phase-24-reservation-concurrency-and-integrity--12-december-2026)

Phase 2R is the approved local catalogue extension between Phase 2.4 and Phase 3. It expands the published catalogue and synthetic inventory and adds the Sports Spotlight. [Phase 2R evidence](PRODUCTION_AUDIT.md#phase-2r-catalogue-and-sports-spotlight--12-december-2026)

| Checkpoint | Scope and dependencies | Architectural decisions to settle |
| --- | --- | --- |
| 2.1 · Identity and role scopes | Local checkpoint complete. Email/password, sessions, venue permissions, Google identity and the protected account UI passed the local audit. | Live UI Security flows remain an operator check. Production requires approved HTTPS origin, production Google OAuth, privileged MFA and recovery, trusted proxy, mail and deployment verification. |
| 2.2 · Facilities, venues and availability | Complete locally. Verified published venue and facility discovery, persisted schedule eligibility and platform-superuser inventory administration. | Phase 2.3 consumes the facility identity and UTC slot boundary contract. |
| 2.3 · Reservations and cancellations | Complete locally. Verified booking, owner history, cancellation, conflict and retry recovery, and printable confirmation. | Use the existing reservation rules and UI recovery paths for the 2.4 concurrency matrix. |
| 2.4 · Concurrency verification | Complete locally. Isolated MySQL verified single-winner contention, independent bookings, cancellation, admin coordination, rollback and replay. | Carry forward the committed reservation and owner boundaries. Production release gates remain open. |

### Phase 2.2 sequence

| Subphase | Scope |
| --- | --- |
| 2.2A | Complete. Additive venue, facility and scheduling model, operator administration and synthetic local fixtures. |
| 2.2B | Complete. Published discovery, schedule-only availability and isolated MySQL verification. [Integration contract](docs/FACILITY_API.md) |
| 2.2C–D | Complete. Published facility and venue routes, SportSync Arena Navigator, Cinematic Facility Gallery and schedule explorer. |
| 2.2E | Complete locally. Facility discovery, publication, scheduling and integration verified. |

### Phase 2.3 reservation entry decisions

| Subphase | Scope |
| --- | --- |
| 2.3A | Complete locally. Reservation policies, additive persistence and inventory lock coordination. |
| 2.3B | Complete locally. Customer APIs, occupancy feed, cancellation, idempotency and targeted MySQL tests. |
| 2.3C | Complete locally. `/venues/:venueSlug/facilities/:facilitySlug/book?date=YYYY-MM-DD` selects and reviews a slot. `/account?section=reservations` shows owner history and `/account/reservations/:reference` serves detail and cancellation. |
| 2.3D | Complete locally. The successful create displays the Receipt Printer confirmation. Owner detail provides the static, printable record and current status. |

The backend uses the verified customer session and existing venue and facility identifiers. It accepts one canonical UTC slot start and derives the end using current schedules. The advisory booking feed reports committed occupancy and policy eligibility alongside the existing schedule-only endpoint. The local policies allow booking through venue-local day 30 with at least 30 minutes of notice, and owner cancellation at least two hours before start. [Contract and fixtures](docs/RESERVATION_API.md)

The customer and facility locks serialize reservation mutations. Inventory edits use the facility lock and reject changes that would invalidate an outstanding confirmation. The database commits occupancy and idempotency together. Successful replays are scoped by customer, operation and canonical payload with at least seven days of retention. Phase 2.4 verified these guarantees with independent MySQL connections.

The platform serves public sports and facility discovery, Django-managed inventory, local account pages and APIs, and the local reservation journey. Membership, commerce and verified payments follow in Phase 3. Coaching, venue operations and operational analytics follow in Phase 4. Break Phases 3–5 into subphases when authorized.

### Phase 3 approval decisions

1. **Plans and comparisons.** Approve plan tiers, versioned benefits, venue scope and the entitlement model. Staff roles and customer membership remain separate.
2. **Sales and reception.** Approve lead and order ownership, venue-scoped staff actions, discounts and approval rules.
3. **Membership and commerce.** Approve subscription validity, activation, expiry, renewal, suspension and cancellation rules. The digital athlete pass should read current membership validity. Approve order and invoice snapshots, currency and tax rules, payment provider and verified event reconciliation, refund authority and renewal behavior. Generate financial receipts from verified payment records and keep booking confirmations independent.
4. **Notifications.** Approve delivery channels and when membership, order, invoice and payment events notify the customer.

Any interaction between membership benefits and reservation eligibility, pricing or priority requires separate policy approval.

| Subphase | Scope |
| --- | --- |
| 3A | Complete locally. Separate membership catalogue models, versioned terms, exact prices and approval boundaries. |
| 3B | Complete locally. Draft admin, audited publication and retirement, public read API and synthetic fixtures. [Architecture](docs/MEMBERSHIP_ARCHITECTURE.md) · [API contract](docs/MEMBERSHIP_API.md) |
| 3C–D | Complete locally. Public membership discovery at `/memberships`, plan details at `/memberships/:slug`, and a homepage preview. Card Spread drives plan selection and comparison. Scroll Stack presents published benefits. |
| 3E–G | Complete locally. Subscription validity and owner APIs, digital athlete pass lifecycle and venue verification, and the athlete dashboard Depth Card. [Subscription API](docs/SUBSCRIPTION_API.md) · [Pass API](docs/ATHLETE_PASS_API.md) |
| 3H | Complete locally. Tax profiles, venue sales leads and pending orders with terminal expiry. |
| 3I | Complete locally. Verified synthetic offline payments, atomic subscription activation and athlete pass issuance, financial audit and immutable demonstration invoice and receipt records. [Commerce API](docs/COMMERCE_API.md) |
| 3J | Complete locally. Customer checkout, payment claims, order tracking and demonstration documents. Venue-scoped lead, order, reception and independent payment review workspaces. |
| 3K | Complete locally. Financial Receipt Printer, frozen demonstration invoices and receipts, and browser-native printing from verified payment records. |
| 3L | Complete locally. Evidence-based full membership refunds, exact unallocated-funds returns, reconciliation, financial audit and printable demonstration adjustments. |

The faculty requires **Inclusive of all applicable taxes (including GST)** immediately below every membership price. The published demo amounts are provisional inclusive totals. Carry verified tax treatment through future membership, facility, coaching, training, equipment rental, event, checkout, order, invoice and payment interfaces. Approve versioned tax metadata, calculations and invoice rules in commerce before using real prices.

### Creative component roadmap

| Component | Delivery |
| --- | --- |
| 1. Luminous Type | Complete in 2.1. Authentication headline. |
| 2. Arc List | Complete in 2.2. Arena Navigator. |
| 3. Skewed Carousel | Complete in 2.2. Cinematic Facility Gallery. |
| 4. Receipt Printer | Complete in 2.3 for reservations and 3K for verified financial receipts. |
| 5. Prism Carousel | Complete in 2R. Sports Spotlight. |
| 6. Card Spread | Complete in 3C–D. Membership Arena and comparison. |
| 7. Depth Card | Complete in 3G. Digital athlete pass. |
| 8. Scroll Stack | Membership Benefits Journey complete in 3C–D. The Phase 4 training adaptation remains planned. |
| 9. Rotating Cards | Phase 4. Coach gallery. |
| 10. Spin Viewer | Complete in Phase 4E. Original procedural equipment illustrations, interactive hotspots, static details and venue availability. |
| 11. Album Rail | Phase 4F. Private evidence-backed achievement album with original badge artwork. |

Concave Carousel is excluded from the approved roadmap.

Use original implementations or verified free variants under the [design constraints](DESIGN.md#planned-identity-and-operational-interactions).
