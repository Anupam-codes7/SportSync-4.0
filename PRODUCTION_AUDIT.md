# Production audit

## Phase 12.2 — Production security and blocker resolution

The [security report](docs/PHASE_12_2_SECURITY.md) records MFA, account recovery, provider setup, Git hygiene and infrastructure-dependent release gates. The phase preserves the local development database and approved UI.

## Phase 12.1 — Academic and production readiness

The [Phase 12.1 readiness report](docs/PHASE_12_1_READINESS.md) records new validation, the owner’s manually verified local Google sign-in, deployment gates and the proposed Git checkpoints. The changes remain local at ₹0 additional cost.

## Phase 11.4 — Professor-requested homepage refinements

The local production preview is `http://127.0.0.1:4174/`, backed by Django on 8004 and the existing isolated MySQL service on 33084. The Phase 11.3 comparison was captured from the incoming working tree, which already contained separately documented Phase 12 work. Phase 11.4 changes cover the presentation layer and regression tests.

- **Spacing.** The journey and Discovery each contributed bottom or top padding to the same gap. The visible gap now measures 96 px at 1280–1920, 64 px at 768–1024 and 48 px at 320–430. Other homepage transitions were audited. Existing section breaks retain their spacing across changes in background and content density.
- **Discovery.** A wider stage, shorter height, revised perspective, card proportions and depth shading bring the active sport forward while retaining the cylinder. At 1440 px the active card grew from 104 × 104 to 170 × 166 px, while the stage dropped from 461 to 389 px tall. Published filters, navigation, the selector and the selected sport link continue to use the same 24 sports and seven disciplines.
- **Manifesto.** A 16.875-second, eight-sport film sits alongside the four lines on larger screens and beneath them on mobile. Muted playback begins when the film enters view and the page is ready. Playback pauses outside the viewport or in a hidden tab. Reduced motion and data saving start on the responsive poster with manual play available. Media failure restores the poster and offers retry. [Exact asset sizes, clip sources and license](MEDIA_REGISTER.md#phase-114--manifesto-montage-and-demo-coach-imagery)
- **Coaches.** All 24 seeded profiles have distinct, sport-matched imagery. Four retain their published image, four reuse alternate images from the existing editorial or Velocity sets, four reuse credited sports photographs and twelve reuse Phase 08 training illustrations. Arjun Das uses the Phase 08 Judo grip-exchange artwork in the carousel, directory and profile. All 24 referenced images returned an image response on the local preview. Demo and imagery disclosures appear alongside the artwork. [Per-coach coverage and asset paths](.runtime/phase11-4/coach-coverage.json)

### Phase 11.4 screenshots

| Refinement | Desktop, 1440 px | Mobile, 390 px |
| --- | --- | --- |
| Discovery transition | [Before](.runtime/phase11-4/before-1440-spacing.png) · [After](.runtime/phase11-4/after-1440-spacing.png) | [Before](.runtime/phase11-4/before-390-spacing.png) · [After](.runtime/phase11-4/after-390-spacing.png) |
| 3D sports carousel | [Before](.runtime/phase11-4/before-1440-spiral.png) · [After](.runtime/phase11-4/after-1440-spiral.png) | [Before](.runtime/phase11-4/before-390-spiral.png) · [After](.runtime/phase11-4/after-390-spiral.png) |
| Manifesto | [Before](.runtime/phase11-4/before-1440-manifesto.png) · [After](.runtime/phase11-4/after-1440-manifesto.png) | [Before](.runtime/phase11-4/before-390-manifesto.png) · [After](.runtime/phase11-4/after-390-manifesto.png) |
| Arjun Das profile | [Before](.runtime/phase11-4/before-1440-judo.png) · [After](.runtime/phase11-4/after-1440-judo.png) | [Before](.runtime/phase11-4/before-390-judo.png) · [After](.runtime/phase11-4/after-390-judo.png) |

The mobile baseline carousel capture includes its entry animation. The after captures show the settled carousel. Screenshots and measurement exports are local, ignored evidence.

### Phase 11.4 performance

Three cold Chrome contexts per viewport on the local production preview, with the same live API and without network throttling. Times are medians in milliseconds. These samples measure local variation and first-render cost.

| Metric | Phase 11.3 baseline | Phase 11.4 |
| --- | ---: | ---: |
| 1440 px LCP / load event | 228 / 230 ms | 244 / 235 ms |
| 390 px LCP / load event | 208 / 218 ms | 252 / 277 ms |
| 1440 px CLS | 0.066 | 0.066 |
| 390 px CLS | 0.049 | 0.049 |
| Initial JavaScript transfer | 117,757 B | 118,896 B |
| Uncompressed entry JS / CSS | 374,209 / 84,593 B | 377,961 / 86,574 B |
| Initial requests / montage video requests | 18 / 0 | 18 / 0 |

[Baseline samples](.runtime/phase11-4/before.json) · [Phase 11.4 samples](.runtime/phase11-4/final-cold.json)

### Phase 11.4 validation

Chrome and Edge verified nine widths (1920, 1440, 1280, 1024, 768, 430, 390, 360 and 320 px) in both themes. The carousel controls and manifesto text fit every measured viewport. The scans found no horizontal overflow or failed media responses in the visited sections. [Chrome layout results](.runtime/phase11-4/after.json) · [Edge layout results](.runtime/phase11-4/edge.json)

TypeScript and the production frontend build passed. Playwright finished with 41 passed, zero failed and two skipped. The skips were the existing staff and coach write tests that require provisioned browser accounts. The suite covered homepage and coach accessibility scans, authentication entry points, catalogue links and carousel controls, off-screen and hidden-tab pause, reduced motion, data saving, playback fallback and Judo image consistency. The additional desktop gap and active card dimension assertions passed on their focused rerun. The published coach API response matched the intake snapshot and both Git diff checks passed. [Build](.runtime/phase11-4/build.log) · [Playwright](.runtime/phase11-4/playwright-final.log) · [Geometry rerun](.runtime/phase11-4/geometry.log)

### Phase 11.4 changed files

- Layout and media playback in `frontend/src/pages/home.css` and `frontend/src/pages/home/{Discovery.tsx,Tagline.tsx,ManifestoFilm.tsx,CinematicMedia.tsx,editorial.css}`.
- Coach imagery in `frontend/src/coaching/{Public.tsx,coachArtwork.ts}`, `frontend/src/pages/home/TrainingCarousel.tsx` and the home `react-bits/{CircularCarousel.d.ts,DepthCarousel.d.ts,DepthCarousel.jsx}` files.
- Four `manifesto*` assets in `frontend/public/media/landing` and seven targeted tests in `frontend/tests/phase-11-4-home.spec.ts`.
- Evidence and cost records in `MEDIA_REGISTER.md`, `PROGRESS.md`, `PRODUCTION_AUDIT.md` and `COST_REGISTER.md`.

The `main` checkout remains at `c1d56bc`. The inherited modified and deleted entries are still present. New Phase 11.4 files are unstaged alongside the inherited work. The next checkpoint is professor review.

## Phase 12 — Functional completion and launch preparation

The local frontend is at `http://127.0.0.1:4174`, Django and Django Admin are at `http://127.0.0.1:8004` and `http://127.0.0.1:8004/admin/`, and the isolated MySQL 8.4 listener is at `127.0.0.1:33084`. The approved presentation and homepage remain in place. Checks and temporary browser runs stored evidence under the ignored [.runtime/phase12](.runtime/phase12) directory.

### 12A · Django architecture, administration and academic evidence

- Revalidated all 16 requirements recorded in the repository’s historical matrix. The original professor’s brief and reference schema remain unavailable. The [academic matrix](ACADEMIC_COMPLIANCE.md#phase-12-revalidation) gives test, database and pending configuration evidence for each requirement. The [architecture reference](docs/DJANGO_ARCHITECTURE.md) identifies nine model apps, 67 application models and 76 application tables, including nine implicit join tables. Seven framework tables bring the actual total to 83. Live MySQL metadata identified 172 foreign keys.
- Added restricted, read-only business views for reservations, club applications and actions, coaching and attendance, events, payments and refunds. Configured filters, ordering, searches, pagination and the SportSync admin title where appropriate. Payment display uses masked references. Authentication grants, password proofs and raw tokens have no admin views. The existing catalogue controls and validated inventory operations remain available to authorized administrators. The new date hierarchies were removed after a live fixture exposed this MySQL instance’s missing named-zone data. Tests verify actual admin route access, owner exclusion and write denial.
- Verified password/session and controlled Google checks, local verification/recovery, JWT rotation/replay, expiry, revocation, CSRF and same-session privileged bearer access. The session endpoint advertised no Google Web client ID for either tested loopback hostname. Genuine provider sign-in, linking and external email delivery remain unverified. [Local provisioning](DATABASE_SETUP.md#local-django-admin) · [Provider setup](AUTH.md)

### 12B · Owner workflows

- Approved owners can cancel an eligible reservation from their workspace with confirmation and a non-blank reason. Account, venue and facility locking protects the existing cutoff and booking inventory. The mutation retains the cancellation for the athlete and records the responsible actor in the existing club audit. Repeated requests retain the original reason and event. Linked equipment reservations use the established release flow. Rebooking remains free.
- Owners can publish monthly or annual membership terms in INR, edit by publishing another immutable version and deactivate future offers. The service scopes the entire plan lineage, rejects stale writes and deduplicates first publication. Existing purchases remain attached to their original terms. Price/benefit validation and offline checkout and approval gates remain in force.
- Django tests cover cross-club reads and writes, the reservation cutoff, suspension, slot release, retry, historical versions and denied admin mutations. Backend suites also cover the existing coach, reception, training, attendance, equipment, events, payments, refunds and authorization workflows. [Owner guide](CLUB_OWNER_GUIDE.md) · [API routes](API_DOCUMENTATION.md)

### 12C · Database, security and performance

- The recovery checkpoint contains 419 verified pre-edit source and documentation copies and an SHA-256 inventory. MySQL runtime, migration and test profiles verified. Migration drift and the migration plan were empty. The 716,558-byte development backup restored into a separate MySQL instance with networking disabled. The test matched every table’s DDL and row count, applied migrations and sampled reservation and club joins. The primary database was never a restoration target. [Checkpoint](.runtime/phase12/recovery-sha256.txt) · [Restore result](.runtime/phase12/restore.log)
- Django system checks passed. The production-mode deployment check over the isolated runtime profile reported W005 and W021 for domain-wide HSTS inheritance and preload. The development check reported the expected settings warnings for DEBUG, local HTTP, local cookies and HSTS. Secure cookies and HTTPS redirects are active in production settings. The private release gate remains enabled as a block. Provider TLS, cookie/proxy behavior, privileged MFA, monitoring and production mail require an approved environment. [Production-mode check](.runtime/phase12/deploy-production-isolated.log)
- Package manifests and the lockfile match the checkpoint. `pip check` passed. npm audit and OSV queries could not reach their advisory endpoints. The local secret-pattern scan found no matches for its selected patterns and the workspace ignores credentials, dumps and runtime files. This scan does not establish the absence of secrets. [Git inventory](.runtime/phase12/git-inventory.json)
- The investigation reused the earlier preview scripts and launch conditions. Phase 12 sampled the sports, onboarding and mobile-navigation fixtures three times per theme. The median LCP samples were 374, 158 and 194 ms, compared with the single-pass Phase 11.3 medians of 462, 218 and 232 ms. Sports still ranged from 196 to 588 ms locally. The homepage tour measured 13.9 ms desktop and 7.6 ms mobile median scroll-frame p95, compared with 20.8 ms and 13.9 ms in Phase 11.2. Scripted cumulative layout shift was 0.066 desktop and 0.049 mobile. Hardware, scheduling and historical sample variation limit the comparison. These results supported leaving homepage motion and shared discovery media alone. [Homepage samples](.runtime/phase12/home-local.json) · [Route samples](.runtime/phase12/route-1-chrome/results.json)

### 12D · Release handoff

The production build, TypeScript and Git diff checks passed. [Deployment](DEPLOYMENT.md) documents the Vercel configuration, same-origin integration, Git checkpoint sequence and the realistic constraints on a ₹0 hosting plan. Ten local route-rule assertions passed for deep links, an existing asset and missing API, admin and media paths. No upstream hosting domain or Git remote was configured. Public production readiness remains blocked by the production identity gate, provider credentials, mail, authorized hosting, TLS, privileged MFA and recovery, monitoring, and unresolved advisory verification.

Application changes are in the Django admin modules, catalogue workspace routes/services, membership publication service and owner catalogue, and shared reservation cancellation. Frontend changes are limited to the owner workflow forms, request refresh, reservation status and Vercel routing. Tests and academic, API, setup and deployment documentation were updated. The verified checkpoint and working tree remain uncommitted on `main`. No push, deployment or additional expenditure occurred.

## Phase 11.3 — Premium Platform-Wide UI/UX Refinement

The P0 presentation pass is implemented. The existing production preview runs at `http://127.0.0.1:4174` with the isolated Django/MySQL backend. The phase uses the landing-page design skill’s hierarchy, balanced headings, spacing, nested corners, action priority and full control states. It applies the existing weighted easing to discovery imagery and keeps operational panels still during routine navigation.

- Sports catalogue and facility discovery use quieter editorial headers with existing track lines and established search and result controls. Coaching, equipment, events and analytics inherit the shared interior framing where they use it. Reports retain their existing sourced data, labelled presentation and table alternatives.
- The marketplace adds a search landmark, a clear-filter recovery action, singular counts, explicit facility previews, supported-sport labels and a compact visual profile action. Club profiles give published facilities a direct jump link and preserve contact, hours, service links and illustrative media labels.
- Booking displays a visible selected marker alongside the slot’s availability label. Screen readers continue to receive the pressed state. The existing calendar, conflict recovery, explicit review, confirmation and signed-out return path remain in use.
- The athlete and staff account overview puts operational panels ahead of aggregate counts and shows quick actions beside them on wider screens. The owner workspace gives upcoming reservations priority and makes the existing section selector a sidebar on desktop. Onboarding displays progress through the eight existing steps. Login, registration and recovery inherit readable input sizing, and interior mobile navigation gains larger nested link targets.
- The source review covered sport detail, member plans and Athlete Pass, equipment, events, coaching, reporting and club application review. Their specialized layouts, media and business workflows are retained. Dedicated redesigns and end-to-end checks for those secondary workflows are deferred. The media review used the current collection and provenance register, including women and men across individual and team sports, domestic and international settings and existing adaptive imagery. No media files were added. The approved homepage layout and motion were protected. [Media register](MEDIA_REGISTER.md)

### Verification and evidence

Chrome and Edge each checked ten route scenarios in both themes. All settled layouts fit at 320, 360, 390, 768, 1024, 1280, 1440 and 1920 CSS pixels, with the open mobile menu sampled at the mobile widths. Twenty focused Chrome axe scans returned zero findings under WCAG 2.0/2.1 A and AA tags. Keyboard checks covered menu escape and focus restoration, auth, booking selection and review, and cancellation dialog focus. Browser checks included reduced motion and touch emulation. These are sampled checks. Manual assistive technology, real devices, production OAuth, email delivery and live private workflows still require verification.

| Production preview measurement | Before | After |
| --- | ---: | ---: |
| Median route LCP across 20 Chrome samples | 230 ms | 210 ms |
| Highest cumulative layout shift observed in the sample window | 0.137 | 0.053 |
| Initial JS, gzip | 118.46 kB | 118.47 kB |
| Initial CSS, gzip | 17.89 kB | 17.87 kB |

The same API responses, browser conditions and route/viewport pairs were used for both visual passes. Each pair has one local sample per theme. Timings are directional, with concurrent local checks contributing noise. Two-theme median LCP increased for sports (406 → 462 ms), onboarding (190 → 218 ms) and mobile navigation (216 → 232 ms). Marketplace and mobile-menu fixture routes each transferred about 16 kB more with the first club image loaded eagerly. These measurements represent the local production build and test data.

- The production build, independent TypeScript check and Git diff check passed. The final fixture-backed suite passed 18 tests, with three private fixture tests skipped. It covered authentication, JWT refresh, booking conflicts and retries, confirmation and receipts, dashboard entry and navigation. Two slot-label regressions found during development were corrected in the final run. The public suite against the live preview passed all 13 tests, including the homepage, catalogue, facility gallery, sport details and navigation.
- The existing MySQL 8.4 runtime, migration and test profiles verified. The live API returned 24 sports, 27 facilities and two clubs. A read-only mobile browser journey cleared an empty club search, opened a published profile and reached booking sign-in.
- SHA-256 comparison matched 183 backend source and requirements files against the recovery inventory. Both frontend package files matched their checkpoint. No database schema, business rules, dependencies or deployment changes were introduced. Additional spend was ₹0.

Application files changed in this phase are `frontend/src/styles/interior.css`, `frontend/src/components/site-header.css`, `frontend/src/clubs/PublicClubs.tsx`, `frontend/src/clubs/ClubManagement.tsx`, `frontend/src/clubs/clubs.css`, `frontend/src/pages/Booking.tsx`, `frontend/src/pages/OperationalDashboard.tsx`, `frontend/src/pages/operational-dashboard.css` and `frontend/src/pages/auth.css`. The phase was left in the working tree. Phase 12 requires separate approval, and production readiness remains open.

The verified file copies and SHA-256 inventory are in [recovery](.runtime/phase11-3/recovery) and [recovery-sha256.csv](.runtime/phase11-3/recovery-sha256.csv). Evidence includes [20 before screenshots](.runtime/phase11-3/before-chrome), [20 after screenshots](.runtime/phase11-3/after-chrome), [Edge results](.runtime/phase11-3/after-msedge/results.json), [the fixture regression log](.runtime/phase11-3/final-regression.log) and [the public regression log](.runtime/phase11-3/live-public.log). Screenshots cover sports, clubs, a club profile, facilities, booking, athlete and owner dashboards, authentication, mobile navigation and onboarding. No walkthrough recording was needed.

## Phase 11.2 · Hero depth and motion

- Phase 11.1 moved the looping foreground dash to a hero-exit timeline. Its blue lanes had no independent timed motion. Phase 11.2 moves the blue lanes and nearer Volt graphics at different speeds as complete SVG layers. The technical grid and distant paths hold steady. PLAY uses separate dark and light fills, a fine outline and a short text shadow. The athlete artwork, Logo 14, headlines, buttons and API-backed counts retain their existing sources.
- Desktop has an entrance under one second and reversible scroll movement. Mobile retains a smaller scroll transform on the blue lanes. The mobile variants simplify the facility and carousel entrances and use opacity and translation for the Track highlight. The mobile trace around sports, facilities and The Track contained the largest baseline paint totals. Section windows include work from neighbouring content and cannot assign cost to one component. The post-change hero window reported 0 ms of Paint events in this trace, versus 17.2 ms in the baseline trace. [Baseline mobile trace summary](.runtime/phase11-2/before-profile.json) · [Final mobile trace summary](.runtime/phase11-2/after-profile.json)
- Balanced line breaks, responsive framing, clear first-screen actions, weighted easing and reduced-motion guidance came from the landing-page design skill. SportSync’s uppercase display, typeface, colours and cinematic lighting took precedence over the skill’s general defaults. This phase reuses the existing 2,314-byte sports geometry asset.

### Local measurements

Three fresh Chrome contexts per width ran the same production tour in each build. The timed scroll tour uses CSS viewports on a local browser. Field results and real-device motion remain unmeasured. The new baseline did not reproduce Phase 11.1’s historical 20.8 ms mobile median.

| Measure | 1440px before → after | 390px before → after |
| --- | --- | --- |
| Scroll-frame p95, median | 20.8 → 20.8 ms | 14.0 → 13.9 ms |
| Scroll-frame p95, range | 13.9–48.6 → 14.0–48.7 ms | 14.0–14.2 → 13.9–20.8 ms |
| Scripted layout shift, median | 0.060 → 0.070 | 0.316 → 0.049 |
| Scripted layout shift, range | 0.059–0.074 → 0.066–0.107 | 0.049–0.316 → 0.049–0.316 |
| Initial decoded JavaScript | 374,300 → 374,172 B | 374,300 → 374,172 B |

Desktop timing was stable at the median, while desktop layout shift rose slightly. The mobile median was within the 16.7 ms frame budget and its slowest run exceeded it. Raw samples are available [before](.runtime/phase11-2/before.json) and [after](.runtime/phase11-2/after.json).

### Verification and evidence

Production build, TypeScript and Git diff checks passed. All 19 focused Chrome tests passed, including native motion, reduced motion, hero links, authentication navigation and JWT session restoration. Chrome and Edge passed 32 layout checks spanning both themes and eight widths from 320 to 1920 CSS pixels. The public axe checks passed in both themes. The backend diff fingerprint matched the checkpoint. The scope required no schema changes or Django regression run.

Source changes are in `Arena.tsx`, `AthleteComposition.tsx`, `KineticArenaBackground.tsx`, `arena.css`, `editorial.css` and `cinematic.css` under `frontend/src/pages/home/`. The new browser regression is `frontend/tests/hero-depth.spec.ts`. Checkpoint documentation is in `DESIGN.md`, `PROGRESS.md`, `PRODUCTION_AUDIT.md` and `COST_REGISTER.md`.

- [Desktop before](.runtime/phase11-2/before-desktop.png) and [after](.runtime/phase11-2/after-desktop.png)
- [Mobile before](.runtime/phase11-2/before-mobile.png) and [after](.runtime/phase11-2/after-mobile.png), plus [mobile light](.runtime/phase11-2/after-mobile-light.png)
- [Light hero](.runtime/phase11-2/after-light.png), [PLAY detail](.runtime/phase11-2/after-play-depth.png), [Hero to Volt](.runtime/phase11-2/after-hero-to-volt.png) and [reduced motion](.runtime/phase11-2/after-reduced-motion.png)
- [Live browser recording](.runtime/phase11-2/hero-motion.webm)
- [Recovery checkpoint](.runtime/phase11-2/recovery/) and [verified SHA-256 manifest](.runtime/phase11-2/recovery-sha256.txt)

The local preview was verified at `http://127.0.0.1:4192/`. Changes remain local and uncommitted. Additional expenditure was ₹0.

## Phase 11.1 · Kinetic editorial homepage

- Before editing, copied the affected source, existing landing assets and documentation to the ignored [recovery directory](.runtime/phase11-1/recovery/) and verified each copy against its [SHA-256 manifest](.runtime/phase11-1/recovery-sha256.txt). Git status was recorded separately. There was no commit, push, deployment or database operation.
- The homepage keeps the existing brand, approved athlete media and role-aware links. The new 2,314-byte SVG library provides track lanes, court, pitch, basketball, pool and orbital linework. The tagline uses eight word ranges on a native view timeline, with full text colour in reduced-motion and unsupported browsers. The hero remains a layered still composition. Constant hero lighting motion was removed and the sports gallery now uses a light opacity entrance. Its internal carousel transforms are still controlled by the existing component.
- The marketplace pairs a live profile from the public directory with a labelled owner workspace preview. Facility details and availability use existing published APIs. The public Athlete Pass treatment contains no credential or member data. The approved typefaces, typography, palette, native scroll and reusable components took precedence over the skill’s single-audience, flat-background, typography and one-shot animation defaults.
- TypeScript, the production build and Git diff validation passed. Chrome passed 27 focused tests, including the tagline, marketplace destinations, booking walkthrough, Athlete Pass, keyboard navigation, JWT session restoration and public axe checks in both themes. The live signup test requiring writable local mailbox fixtures was skipped. Chrome and Edge passed 32 responsive combinations across both themes and all eight widths from 320 to 1920 CSS pixels. The final reruns passed after correcting a narrow-screen footer overflow. No backend regression run was required for the presentation-only changes.

### Local performance

Three fresh Chrome contexts per width ran the same loopback production tour and sampled animation frames after native section jumps. The layout shift values are cumulative measurements for that scripted tour.

| Measure | 1440px before → after | 390px before → after |
| --- | --- | --- |
| Scroll-frame p95, median | 14.6 → 14.4 ms | 13.9 → 20.8 ms |
| Scroll-frame p95, trial range | 13.9–48.6 → 13.9–62.5 ms | 13.8–20.2 → 13.9–27.6 ms |
| Tour layout shift, median | 0.175 → 0.060 | 0.979 → 0.246 |
| Tour layout shift, trial range | 0.136–0.340 → 0.059–0.097 | 0.421–0.979 → 0.049–0.403 |
| Initial decoded JavaScript | 369,731 → 374,300 B | 369,731 → 374,300 B |

Desktop median frame time was stable and desktop outliers increased. The mobile frame-time median increased despite lower tour layout shift. The initial JavaScript grew by 4,569 bytes. Local sampling varied between runs and did not establish real-device, Safari or field performance. Raw [before](.runtime/phase11-1/before.json) and [after](.runtime/phase11-1/after.json) samples are available.

### Browser captures

| Section | Before | After |
| --- | --- | --- |
| Desktop and mobile hero | [Desktop](.runtime/phase11-1/before/hero.png), [mobile](.runtime/phase11-1/before/mobile-hero.png) | [Desktop](.runtime/phase11-1/after/hero.png), [mobile](.runtime/phase11-1/after/mobile-hero.png), [Hero to Volt](.runtime/phase11-1/after/hero-to-volt.png) |
| Discovery and booking | [Sports](.runtime/phase11-1/before/circular-carousel.png), [facility](.runtime/phase11-1/before/facility.png) | [Journey](.runtime/phase11-1/after/journey.png), [sports](.runtime/phase11-1/after/circular-carousel.png), [facility](.runtime/phase11-1/after/facility.png), [booking preview](.runtime/phase11-1/after/booking.png) |
| Editorial and product | [Athlete Pass](.runtime/phase11-1/before/athlete-pass.png) | [Tagline](.runtime/phase11-1/after/tagline.png), [coaching](.runtime/phase11-1/after/coaching.png), [Athlete Pass](.runtime/phase11-1/after/athlete-pass.png), [equipment and events](.runtime/phase11-1/after/equipment-and-events.png), [The Track](.runtime/phase11-1/after/track.png) |
| Marketplace and closing | [Operations](.runtime/phase11-1/before/operations.png), [closing](.runtime/phase11-1/before/closing.png) | [Marketplace](.runtime/phase11-1/after/operations.png), [light marketplace](.runtime/phase11-1/after/marketplace-light.png), [mobile light](.runtime/phase11-1/after/mobile-membership-light.png), [closing](.runtime/phase11-1/after/closing.png) |

Watch the [native homepage scroll recording](.runtime/phase11-1/homepage-scroll.webm). The local preview is `http://127.0.0.1:4192/`.

## Phase 11 · Multi-club marketplace

- One approved application provisions one `Venue` transactionally. The venue scopes existing facilities, sports, booking, staff and reporting. Applicant and reviewer are separate verified accounts. Review decisions and sensitive owner changes record actor, timestamp and action. Suspended listings and venue grants are suppressed while existing records remain available to their rightful users.
- MySQL 8.4.9 was verified on the isolated local service with development runtime, migration and test profiles. The additive `catalogue.0003_club_marketplace` was applied to development and the schema drift check passed. Existing records required no backfill. The old MySQL service and its database were outside this operation.
- The isolated MySQL regression run passed 258 Django tests, including existing JWT and concurrent booking suites. The focused rerun passed six tests after the availability change. The marketplace tests cover cross-club workspace and inventory access, staff grants and revocation, scoped dashboards and analytics, event creation and publication, athlete booking conflicts, CSRF, image visibility, schedule exceptions, and publication and access changes during suspension.
- The frontend production build and 38 Chrome regression tests passed. Four browser tests requiring separately provisioned writable fixtures were skipped. Phase 11 Chrome layout checks covered registration, business, directory, profile, booking, onboarding review and availability, owner workspace and platform review at 1920, 1440, 1280, 1024, 768, 390, 360 and 320 CSS pixels in both themes. Chrome axe found no WCAG 2.0 and 2.1 A/AA violations on these screens at 1440 and 390 CSS pixels. Captures are in the ignored `.runtime/phase11/` directory. Screenshots of booking and events show the live Playwright read flows. Reservation creation and event publication are separately exercised in the isolated test database.
- The marketplace uses existing free reservations and venue-scoped event, coaching, training, equipment, commerce and analytics workflows. The owner screen provides a reservation view. Date-specific availability can be configured in the application and maintained after approval. Staff grants require existing verified accounts. Invitation delivery, ownership transfers, multi-branch grouping, plan authoring, operator-side booking cancellations and payment integration were deferred.
- The preview is local at `http://127.0.0.1:4192/`. Production identity release, real Google provider sign-in, notification delivery, production media storage capacity and a production deployment remain unverified. No commit, push or deployment was made. Expenditure was ₹0.

| Live browser capture | Evidence |
| --- | --- |
| Registration and business | [Signup paths](.runtime/phase11/01-registration.png), [For clubs](.runtime/phase11/02-for-business.png) |
| Onboarding | [Profile](.runtime/phase11/03-onboarding-profile.png), [Sports](.runtime/phase11/04-onboarding-sports.png), [Facilities](.runtime/phase11/05-onboarding-facilities.png), [Availability](.runtime/phase11/15-onboarding-availability.png), [Review](.runtime/phase11/06-onboarding-review.png) |
| Administration and owner | [Platform review](.runtime/phase11/07-platform-review.png), [Owner workspace](.runtime/phase11/08-owner-workspace.png), [Event management](.runtime/phase11/12-event-management.png) |
| Athlete | [Directory](.runtime/phase11/09-directory.png), [Club profile](.runtime/phase11/10-club-profile.png), [Booking](.runtime/phase11/11-athlete-booking.png) |
| Mobile and themes | [Dark](.runtime/phase11/13-mobile-dark.png), [Light](.runtime/phase11/14-mobile-light.png) |

## Phase 10 · Cinematic scrolling

- Extended the homepage with native scroll timelines and a sticky Volt progress line. Added section-specific masks, heading and selector entrances, route and booking traces, facility and coaching image reveals, a perspective-and-reflection Athlete Pass, and staged closing graphics. The six intentions update immediately while their previous cards exit as a decorative layer. CircularCarousel, DepthCarousel and FlowingMenu retain their existing controls and motion. The hero still uses the approved layered sprinter artwork. A matching articulated running sequence was unavailable.
- Public anchor navigation uses native scrolling, with browser history restoration for back and forward. Compatible public headers receive a short entrance. Reduced motion and engines without scroll timelines receive stable content. The Track now draws its path and milestones through CSS. This removes its separate ScrollTrigger chunk and adds no dependency.
- Production build and 30 focused Chrome tests passed. Chrome and Edge completed 32 homepage checks across both themes and the eight supported widths with no overflow or page errors. Browser checks included keyboard, touch, reduced motion, automated accessibility, carousel controls, booking handoff and JWT restoration. A separate live local password/JWT and logout smoke passed against the existing Phase 09 backend.
- In three local cold Chrome runs at each width, decoded JavaScript loaded during the full page tour fell from 510,053 to 467,203 bytes. Initial decoded JavaScript rose from 367,205 to 367,680 bytes. Median scroll-frame p95 moved from 13.9 to 16.0 ms. Median accumulated layout shift in the scripted rapid jumps fell from 0.332 to 0.060 at 1440 px and from 0.587 to 0.316 at 390 px. Mobile shifts remain measurable in that stress test. These are lab observations, not field metrics.
- Actual screenshots, responsive results and a 19.6-second Chrome scroll recording are in ignored `.runtime/phase10/`. Local preview uses port 4190. Changes remain uncommitted. [Cost](COST_REGISTER.md#phase-10)

## Phase 09 · Local authentication and academic verification

**Local implementation verified. Production verdict: NOT READY.** The Phase 09 preview uses Vite on port 4190 and the isolated Django listener on port 8020. Django advertised a configured development client ID on the approved local host. The browser did not load the external Google widget during the verification attempt. Signed provider fixtures covered the Google service. Genuine account login, registration and linking remain pending manual activation. [Google activation](AUTH.md)

- **Implementation.** DRF exposes the academic Google and JWT routes while the existing browser routes retain their contracts. Rotation uses a locked MySQL grant, and logout deletes the grant and expires the refresh cookie. Cookie sessions, CSRF, runtime-only identity, venue and role checks, and fresh proof continue to govern privileged workflows. Public database health reports status only. The browser keeps its access token in memory and requests a fresh token after reload. [API reference](API_DOCUMENTATION.md)
- **MySQL.** On 8.4.9, verified separate runtime, migration and test credentials. Reviewed and applied `accounts.0004_api_grant` only on the isolated development database and through test migration. It adds `accounts_apigrant`; no existing table or business record was changed by the migration. No schema drift was detected. The external professor schema was unavailable. [Schema and rollback](DATABASE_SETUP.md)
- **Verification.** Django system checks, the production frontend build and the 253-test isolated backend suite passed. The combined Chrome suite ran 110 cases with 98 passes, 12 fixture skips and zero failures. The twelve fixture-dependent cases passed in separate isolated runs. The browser JWT regression and actual local password login, reload, bearer dashboard and logout smoke passed. The early focused failures exposed an older test that allowed unverified email for a linked Google account and a missing profile stub in the new browser test. Both were corrected before the final runs. Logs are ignored under `.runtime/phase09/`.
- **Security and launch gates.** `pip check` passed. OSV returned no advisories for the five pinned direct backend packages queried, and a targeted secret-pattern scan found no matches. Django’s deploy check reported the existing HSTS subdomain and preload warnings. Production OAuth, external email, staff MFA and recovery, approved TLS, monitoring and backup/rollback rehearsal remain open. [Deployment](DEPLOYMENT.md)
- **Changed areas.** Django settings, health and URL configuration, account identity and JWT services, one additive migration and focused auth tests. React identity/session, Google exchange status, centralized JWT client, private workflow client calls and browser regression. Root configuration example and the linked guides document the actual workflow. [All 16 academic requirements](ACADEMIC_COMPLIANCE.md)

The Phase 09 changes remain in the working tree on `main` at `c1d56bc`. No commit, push or public deployment occurred. [Cost](COST_REGISTER.md#phase-09)

## Phase 08.1 · Logo 14 replacement

Reconstructed the approved runner, arc, speed trails and italic wordmark from the supplied reference. The shared brand component now supplies the public header, footer, authentication and account shells, Athlete Pass, memberships and printable documents. The sticky mobile navbar carries one brand above the open drawer. The logo stroke and wordmark colours adapt to the background, and print uses one ink colour. The hover treatment respects reduced motion.

Versioned SVG, ICO and touch icon links replace the previous browser references. The account emails are plain text. The application has no web manifest or social share image tags. Historical design entries and screenshots retain their original marks. [Assets and file sizes](MEDIA_REGISTER.md#phase-081--logo-14)

Before-and-after captures, the favicon response and public and synthetic account evidence are stored in the ignored `.runtime/phase08-1/` folder. The production build and 27 Chrome regression tests passed. Chrome and Edge passed 96 homepage and authentication layout combinations across dark and light themes and the eight supported widths from 320 to 1920 pixels. Account and print tests also checked responsive layouts, keyboard navigation, reduced motion and automated accessibility. Chrome requested the versioned favicon during navigation. Phase 09 remains approval-gated. [Cost](COST_REGISTER.md#phase-081)

- Shared artwork and UI: `frontend/src/components/{Brand.tsx,brand.css,brandGeometry.ts}`, `frontend/src/pages/{BrandSpecimen.tsx,auth.css,memberships.css}`, `frontend/src/commerce/financial-documents.css` and `frontend/src/reservations/reservation.css`.
- Exports and verification: `frontend/index.html`, `frontend/scripts/render-brand-icon.mjs`, the SVGs under `frontend/public/media/brand/`, `frontend/public/{favicon.svg,favicon.ico,apple-touch-icon.png,icon-192.png,icon-512.png}` and `frontend/tests/brand.spec.ts`.
- Documentation: `MEDIA_REGISTER.md`, `COST_REGISTER.md`, `PROGRESS.md` and this audit.

## Phase 08 · Cinematic media and release readiness

**Verdict: NOT READY for public production.** The local preview runs against the isolated MySQL 8.4.9 development profile. Production identity and administration remain gated. The final TLS and proxy configuration, privileged MFA and recovery, production OAuth and mail, monitoring, and a backup, restore and rollback rehearsal still require an approved release environment. Production payments and finance remain subject to the existing release gates.

- **Visual delivery.** The hero uses scroll-linked layered depth with the existing two-athlete art, reversible track motion and a static reduced-motion mode. Articulated running requires compatible source footage or frames. No Logo 14 image arrived with the brief, so the current shared mark is in the preview. The Volt strip offers keyboard pause and pauses when out of view. The two carousels and the live catalogue cover all 24 published sports. Fourteen new sport subjects plus the equipment composition use 30 WebPs totalling 2,015,920 bytes. Ten labelled synthetic city events entered the isolated development catalogue. The fixture test checks the local visibility gate and idempotence. [Media provenance](MEDIA_REGISTER.md#phase-08--sports-and-equipment-illustrations)
- **Security.** Updated React Router to 7.18.7 after npm reported two high-severity advisories. The repeated npm audit found zero advisories, and OSV returned zero for the four pinned backend packages checked. A targeted secret-pattern scan of source/configuration and built browser JS and HTML returned no hits. The production settings require explicit hosts, exact HTTPS trusted origins when configured and a separate database profile. Django's deploy check leaves two warnings for including subdomains in HSTS and applying for browser preload. Both depend on the chosen domain and its subdomains. The health endpoint covers a healthy database, an unavailable database with generic error details and the read-only request contract. [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)
- **Integrity.** Isolated MySQL covered concurrent booking and schedule mutations, duplicate commands and lost-response replays, scope checks and commerce state transitions. The full 243-test Django run passed. Four focused added cases for readiness and synthetic event seeding passed. The Django system check passed and the migration check found no schema changes.
- **Performance.** The local cold Chrome traces cut initial gzip JavaScript from 147–152 kB to 113–149 kB across home, sports, coaching and sign-in. Request counts held at one or two per route. Coaching CLS dropped from approximately 0.23–0.25 to below 0.001. Home CLS moved from 0.034 to 0.056 on desktop and from 0.113 to 0.053 on mobile. Lab LCP varied across repeated local runs. These results do not establish a production LCP improvement or field INP. Direct MySQL-backed view probes recorded 2 queries for sports, 4 for facilities, 3 for the event catalogue, 34 for the venue dashboard and 14–18 for analytics. The dashboard median was 67 ms under the local fixture. [Local launch configuration](docs/LOCAL_RELEASE.md#phase-08-readiness)
- **Evidence.** Captures, browser logs, query profiles and traces are ignored under `.runtime/phase08/`. The Athlete Pass and dashboard screenshots use an isolated synthetic member. The pass token is masked. Edge Chromium checked 112 route, width and theme combinations with no page overflow after fonts loaded and decoded all 30 new image files. Firefox, Safari and field device performance were outside the local run.
- **Browser regression.** All 109 distinct Chrome tests passed across the full run and targeted reruns, including all 22 previously opt-in cases with isolated fixtures. The main 108-test run recorded 94 passes, two failures and 12 skips. Targeted fixture runs exercised the skipped cases, and targeted runs passed the two failed dashboard and coaching checks. The closing 14-case pass also covered the new Volt pause regression and public dark/light accessibility. The dashboard assertions now scope repeated destinations to the operational actions panel, facility navigation tests select their intended venue, and contrast scans wait for the selected theme to paint. Google integration tests used controlled provider responses. Email was exercised through the local file mailbox.

**Git and cost.** Phase 08 remains in the working tree on `main` at `c1d56bc`. No commit or public deployment was made. [Cost register](COST_REGISTER.md#phase-08)

## Phase 07 · Business workflows and product usability

- **Functional.** Isolated MySQL tests covered registration and verification, reservation creation and cancellation, membership activation, coach scheduling and attendance, event registration and waitlists, equipment issue and return, independent payment and refund decisions, and athlete, coach, reception, sales, venue-admin and platform dashboards.
- **Defects corrected.** Cross-facility reservation overlap is now rejected under the existing customer lock. The booking screen releases rejected selections after reservation, training or event conflicts. Editing an email after submitting registration now sends a new registration request for that address. Scheduled subscriptions no longer make the Athlete Pass workspace fail, and the pass uses its supported verification code.
- **Usability.** Booking history filters before pagination and offers rebooking. Sport details open filtered coaching, programme, event and equipment catalogues. The athlete overview directs users to upcoming bookings and pending membership orders. Coach and desk empty states link to their existing workspaces. Admins can see expiring active venue terms and open scoped finance, membership and facilities reports. [Reservations](docs/RESERVATION_API.md) · [Dashboards](docs/DASHBOARD_API.md)
- **Verification.** The production build and Django system check passed. All 243 Django tests passed on isolated MySQL. The full production-preview browser run reported 84 passing and 22 opt-in skips. The two failures, a retired carousel selector and an equipment filter losing its selected value, passed on the affected rerun. The updated dashboard browser test passed at all eight supported widths.
- **Business limits.** Facility reservations are free. Commercial settlement remains an offline demonstration with independent verification, and production messaging and live settlement were outside this phase. Historical utilization lacks a reliable available-capacity denominator. Existing reports show reservations and allocated time. Automatic renewals, paid gateways and additional production readiness work are deferred. ₹0 additional expenditure.

## Kinetic experience refinement · 15 December 2026

- CircularCarousel uses the published sports and all seven disciplines. DepthCarousel uses published coach records and lets users enable and pause auto-advance. FlowingMenu links to the existing sport, facility, coach, membership and event routes. Typed adapters, static reduced-motion alternatives and the [vendor license](frontend/src/pages/home/react-bits/LICENSE.md) accompany the copied JS-CSS source.
- The booking walkthrough reads published availability by venue-local date and sends that date to the existing booking route. Illustrations accompany missing facility photos where suitable and carry visible labels. [Media provenance](MEDIA_REGISTER.md#kinetic-experience-refinement--facility-illustrations)
- The production build passed. The targeted Chrome run recorded 26 passed and two opt-in cases skipped. The public regression rerun recorded six passed and one opt-in case skipped. Chrome checked eight widths from 1920 to 320 CSS pixels, catalogue filtering, journey, live booking and coaching interactions, touch swipe and menu navigation. Axe found zero violations in both themes with the carousels and FlowingMenu mounted. Desktop and mobile screenshots are under the ignored `.runtime/kinetic-refinement` directory. Additional expenditure ₹0.

## Kinetic Athletic Experience · 14 December 2026

- The shared design system supplies both themes, including Volt actions, blue brand lighting and distinct status colours. The compact header keeps booking reachable on touch. The layered athletics hero reads published sports and category counts. The homepage gallery and six intention paths use existing catalogue records and routes. [Design](DESIGN.md#approved-kinetic-blue-and-volt-palette) · [Gallery artwork](MEDIA_REGISTER.md#kinetic-athletic-experience--sports-gallery)
- The booking preview reads availability for a venue-local date, clears the selected time when the date changes and carries the date into the reservation flow. The reservation calendar exposes the visible weekday and day along with month and year. The Athlete Pass artwork is illustrative. [Booking preview](frontend/src/pages/home/ArenaShowcase.tsx) · [Reservation route](frontend/src/pages/Booking.tsx)
- The production build and prerender passed. Chrome production-preview results were 83 passed and 22 opt-in cases skipped. Following the final calendar and contrast adjustments, the affected production subset returned 20 passed and 2 skipped. Separate axe scans found zero violations on seven sampled routes in both themes, including sign-in and live booking.
- Chrome reflow passed at 1920, 1440, 1280, 1024, 768, 390, 360 and 320 CSS pixels. The desktop header measured 68 px. Reflow at effective widths of 1024, 853 and 640 CSS pixels covered the space available at 125%, 150% and 200% zoom from a 1280 px starting viewport. Reviewed the dark desktop and light mobile hero and confirmed both new gallery assets decoded. Scroll-linked pass motion depends on browser view-timeline support and resolves to a static composition with reduced motion. Additional expenditure ₹0.

## Redesign Phase 04 · Application consistency and final validation · 14 December 2026

- Shared editorial headers, focus and filter treatment, table surfaces, dialog bounds and chart/table readability extend the homepage identity to the existing routes. Sports exposes a direct search shortcut. Facility and booking views prioritize availability and use a compact booking header and a sticky review below the site header. The mobile selected-time shortcut focuses the review in view. Authentication uses the registered Indian football artwork and retains its accessible field validation and password controls. [Interior styles](frontend/src/styles/interior.css) · [Booking](frontend/src/pages/Booking.tsx) · [Authentication](frontend/src/pages/AuthExperience.tsx)
- The account sidebar uses a three-column mobile layout. Role-scoped overview, metrics, links and records take precedence over account settings. Grouped metrics and quick-action rows reuse actual account and dashboard responses. Sign-out background and foreground colors now update together on appearance changes. There were no changes to routes, API contracts, authorization or business rules. [Account layout](frontend/src/pages/Account.tsx) · [Operational dashboard](frontend/src/pages/OperationalDashboard.tsx)
- Verified isolated MySQL 8.4.9 runtime, migration and test connections. Django system check and 241 tests passed on the dedicated test profile across identity and roles, catalogue, reservations, memberships, athlete progress, coaching, equipment, events, reporting and commerce. The production build and homepage prerender passed.
- Across browser runs, 54 focused cases passed, including public discovery and navigation, auth with intercepted responses, booking and cancellation with intercepted writes, membership and Athlete Pass, and reduced motion. Chrome checked 16 representative routes or role views at 1920, 1440, 1280, 1024, 768, 390, 360 and 320. No overflow or out-of-viewport headings remained in the stable captures. Both dashboard roles and the sampled public and booking states passed dark/light axe checks. The booking shortcut focused the summary below the header. Public screenshot and booking probes reported no console errors.
- Representative screenshots are ignored under `.runtime/phase04/`. The athlete and admin captures replayed actual Django responses produced in rolled-back transactions on the isolated test schema, with synthetic identities and no active credentials in the images. Live browser write workflows, external Google and email, and production deployment were outside this validation. Existing Phase 5 launch gates remain distinct from this completed redesign. [Release gates](docs/LOCAL_RELEASE.md)

## Redesign Phase 03 · Public landing page · 14 December 2026

- Kept the Phase 02 Arena and consolidated sports discovery into one live gallery. The homepage now connects the ecosystem explorer, published facility showcase, read-only booking walkthrough, coaching and training, memberships and illustrative Athlete Pass, equipment and events, six-step Track, venue operations, community and footer destinations. [Home](frontend/src/pages/Home.tsx) · [Facility and booking preview](frontend/src/pages/home/ArenaShowcase.tsx) · [Business and membership presentations](frontend/src/pages/home/ClubGuide.tsx)
- The booking preview uses the existing public availability GET, and a selected preview time carries into its review step. The real booking CTA opens the original facility route with the preview date. The operations panels explain role-scoped workflows through labelled interface examples. No booking, payment or staff writes are available in the demonstrations. The pass has no valid code. No backend or database change was needed.
- CSS masks, pointer parallax and pass perspective reuse the existing motion system. Track progress uses the existing lazy GSAP timeline and the full story remains accessible with reduced motion. The new generated foregrounds live in the gallery. The original Arena film selections retain their registered media. [Media provenance and prompts](MEDIA_REGISTER.md#phase-03--public-landing-page)
- Production build and prerender passed. Twenty-three focused Chrome cases passed across validation runs, including slot and workflow navigation, no-write verification, facility and membership destinations, catalogue and equipment, reduced motion and the retained hero interactions. Actual Chrome layout measurements covered 1920, 1440, 1280, 1024, 768, 390, 360 and 320 CSS pixels with no page overflow or clipped tested headings or controls. Dark and light axe checks passed. Full-page captures are ignored under `.runtime/phase03/`. Additional spend ₹0. Phase 04 remains approval-gated.

## Redesign Phase 02 · Cinematic hero and motion · 14 December 2026

- Arena separates the headline, verified catalogue counts and calls to action from the masked sports plate. It uses the registered Athletics, Football, Badminton and Swimming posters and films with an illustrative caption. The portrait poster is selected on mobile. The published featured endpoint supplies seven categories and four featured sports in the local catalogue. [Arena](frontend/src/pages/home/Arena.tsx) · [Composition](frontend/src/pages/home/AthleteComposition.tsx) · [Media credits](MEDIA_REGISTER.md#phase-1r4v--final-representation-correction)
- KineticHeading provides a masked, staggered entrance. CSS and Motion handle the image reveal, SVG trajectory and optional scroll-linked artwork exit. PublicMotion shares one demand-driven frame loop between parallax, CTA magnetism and the established cursor and spotlight. The ticker pauses offscreen and presents its full word sequence under reduced motion. [Arena CSS](frontend/src/pages/home/arena.css) · [Pointer motion](frontend/src/components/PublicMotion.tsx) · [Ticker](frontend/src/pages/home/SportTicker.tsx)
- The production build and prerender passed. All 21 focused Chrome tests passed across the Arena, video playback and fallback, keyboard and touch, theme, accessibility, catalogue, equipment and navigation. Chrome measured zero horizontal overflow and no clipped headline lines at 1920, 1440, 1280, 1024, 768, 390, 360 and 320 CSS pixels. Width and theme probes reported zero console errors. Direct pointer probes confirmed parallax, magnetic offset and cleanup when reduced motion is enabled. One local desktop development trace registered about 0.06 cumulative layout shift. The desktop dark and mobile light captures are ignored under `.runtime/phase02/`.
- Verification used the existing public APIs and browser routes. Backend and protected workflows were outside the change. Shared opacity and transform effects apply to the public art and existing section entrances. Phase 03 remains approval-gated.

### Final foreground artwork

Each optional foreground is a **1280 × 1600 transparent WebP (4:5)** with clean edges and no text or logos. Compose the complete action in the center-right, allow clear space on the left for the orbit, and preserve a small transparent margin above the head and around equipment. Use soft front fill and a cool upper-right rim. These files go into the optional foreground layer in [AthleteComposition](frontend/src/pages/home/AthleteComposition.tsx) through [arenaMedia](frontend/src/pages/home/arenaMedia.ts).

| Exact destination | Subject and action |
| --- | --- |
| `frontend/public/media/velocity/athletics-foreground.webp` | Delivered by the [visual correction](#phase-02-visual-correction), with a separate mobile derivative. |
| `frontend/public/media/velocity/football-foreground.webp` | Two recreational adult teammates in a grounded passing exchange, with the receiver and ball grouped slightly right of center. |
| `frontend/public/media/velocity/badminton-foreground.webp` | Adult South Asian man lunging for a controlled net return, racquet and shuttle visible inside the right-side framing. |
| `frontend/public/media/velocity/swimming-foreground.webp` | Adult woman performing a freestyle recovery stroke, arm and goggles visible with a restrained transparent splash edge. |

### Phase 02 visual correction

The default Athletics scene uses a generated transparent cutout of two Indian sprinters across the oversized lettering, local blue light and live SVG trajectory. The original Athletics film starts on request and the cutout returns when it pauses. Other featured scenes retain their existing published media. [Media files and generation prompt](MEDIA_REGISTER.md#phase-02--athletics-campaign-foreground) · [Art direction](DESIGN.md#illustrative-sports-imagery)

The production build and prerender passed. All 13 affected Arena, video and public Chrome tests passed. Checked both themes and the 1920, 1440, 1280, 1024, 768, 390, 360 and 320 widths. Chrome reported zero page or console errors and measured zero horizontal overflow or clipped CTA bounds. Captures are ignored under `.runtime/phase02-correction/`. Additional spend ₹0. Phase 03 remains approval-gated.

## Redesign Phase 01 · Stabilization and public design foundation · 14 December 2026

- Port 8000 belonged to Python Django runserver PID 28880. Process metadata showed a working directory outside this checkout. Its envelope differed from the SportSync 4.0 contract. Vite now forwards to this checkout at 127.0.0.1:8004, with an explicit upstream override. The existing 8000 listener stayed running. [Vite config](frontend/vite.config.ts) · [Startup](README.md#local-mysql-and-django)
- Started the existing MySQL 8.4.9 instance on 33084 and verified the runtime and migration profiles against the development schema and the separate test profile against its test schema. Direct and proxied reads returned 24 sports, 7 categories, 4 featured sports, 15 facilities and 75 equipment entries. The session endpoint also returned its expected shape. Django system check passed. No migrations or seed operations were run.
- Added an accessible shared SiteHeader, refined the single source S mark and its 180 px derivative, fixed heading spacing, and validated equipment public payloads with the existing retry state. Chrome measured 15 px catalogue and 9 px featured text clearance at 1440 in each theme. Checked layout at 1920, 1440, 1280, 1024, 768, 390, 360 and 320. Two critical visual captures are ignored under .runtime/phase01. [Shared header](frontend/src/components/SiteHeader.tsx) · [Equipment API](frontend/src/equipment/api.ts)
- The production build and homepage prerender passed. All 14 selected Playwright tests passed, including sports, public coaching, events, memberships, facilities, equipment error recovery, brand, keyboard and touch navigation, themes and reduced motion. The additional open mobile menu axe scan reported zero violations and zero incomplete checks within the header. Authenticated writes and launch gates remain outside this checkpoint. Phase 02 requires explicit approval.

## Redesign Phase 00 · Discovery · 14 December 2026

The installed toolchain completed the typecheck, client build, SSR build and homepage prerender. Read-only requests reproduced the sports catalogue envelope mismatch directly on 8000 and via Vite on 5173. Chrome measured all eight requested widths and ran two axe home scans. Manual contrast and ARIA checks remain open. The isolated database service was unavailable for fresh DB-backed verification, and the targeted browser test failed at the missing Athletics tab. No application source or infrastructure changes were made during discovery. [API evidence](docs/redesign/phase-00/01_PROJECT_INTELLIGENCE.md#api-incident) · [Browser evidence](docs/redesign/phase-00/03_UI_UX_AUDIT.md#chrome-evidence) · [Build and risk baseline](docs/redesign/phase-00/08_TECHNICAL_RISKS_AND_IMPLEMENTATION_ROADMAP.md#performance-baseline-and-proposed-budgets)

## Premium public experience and Indian multi-sport catalogue

Started from clean Phase 4J commit `cb94cbf1ddd9021f2f85feb33ede4d944358a229`. The homepage adds a MySQL-backed 24-sport rail and club guide alongside the original arena films, featured sports, athlete story and membership preview. Public navigation exposes independent account actions. The coaching and equipment directories use labelled sport artwork where approved photographs are unavailable. [Design](DESIGN.md#premium-public-experience) · [Media](MEDIA_REGISTER.md#premium-public-experience)

- **Catalogue and data.** Eight sports already had distinct artwork and sixteen shared a valid generic image. The homepage now presents distinct imagery for all 24. Run `.venv/Scripts/python.exe tools/local_mysql.py manage runtime seed_editorial_club` against the already seeded local demonstration. The command added 73 equipment items across 24 sports and 20 coach and programme records across the 20 venue-supported sports. The second run added zero. The original rows matched 61 of 61 table fingerprints after excluding the additions. New coaches have unusable passwords and no claimed credentials. No new sessions, bookings or financial activity were seeded. The isolated MySQL 8.4.9 runtime, migration and test connections were verified on port 33084.
- **Identity.** Local Django mail uses a file backend, so local verification messages are written to the operator mailbox. Registration, recovery and third-party mailbox proof now explain that delivery path. The backend still requires valid email syntax and single-use mailbox proof. Production mail delivery and live external Google verification remain separate approval and release checks. [Identity contract](docs/IDENTITY_API.md)
- **Verification.** All 241 Django tests passed on isolated MySQL. The first run exposed an attendance test whose fixture crossed local midnight. The repaired test fixes the clock for its board lookup. The TypeScript, Vite and prerender production build passed. Chrome passed 30 checks with three provisioned-staff scenarios skipped. It exercised all eight supported widths, dark, light and system appearance, reduced motion, touch and keyboard interactions. The tested homepage, sport, coach and equipment surfaces returned zero axe violations under the tested configurations. A fresh synthetic member registered, obtained the link from the local file mailbox, verified, signed in and signed out through the live application.
- **Local performance.** The 24 authored SVGs total 19,518 bytes before compression. Compared with the recorded Phase 4J build, the main gzip bundle changed from 129.95 to 132.28 kB for JavaScript and 9.06 to 10.11 kB for CSS. The full catalogue is requested near the viewport and artwork loads lazily. One warm loopback sample returned the sports, equipment and coaches responses in 208, 97 and 79ms respectively. Production network and field Web Vitals remain unmeasured.
- **Release.** The batch uses the existing dependencies, models and operational entry points. Media remains illustrative and inventory remains synthetic at the demonstration venue. Phase 5, deployment and production service adoption require separate approval. Additional expenditure was ₹0.

## Phase 4J integration, reconciliation and stabilization

Started from `683a8bffe3db8ab77d64b2838e9e85fc7763f620`. Phase 4J closes the approved local development sequence. Fixed account sign-in return paths to preserve supported sections and validated dashboard selections. Added distinct CSV section headers so a trend heading cannot be confused with its corresponding aggregate metric. Existing model, transaction, creative and asset code was preserved. The isolated development, migration and test profiles used MySQL 8.4.9 on port 33084. No migration or dependency changes were needed.

All 241 Django/MySQL regression tests passed, including three new integration tests. Phase 4I's 238 passes were the prior baseline. The new cases reconciled sales conversion, membership activation, Athlete Pass state, the original receipt and invoice, verified refunds, adjustment uniqueness and exact financial CSV totals. They also checked customer commitments, venue desk counters, partial damaged-equipment returns, maintenance clearance, coaching finalization and award invalidation/requalification, event participation and reporting denominators across the existing APIs. The added independent-connection race let two reviewers compete to resolve an existing duplicate-payment case. One resolution committed, the other returned `reconciliation_already_resolved`, and a single claim remained without a new subscription. The full suite re-exercised the earlier refund, reservation, training and events race cases.

The initial Chrome sweep used the development server and recorded 81 passes, 10 failures and 11 disabled fixture-dependent tests. The 10 affected cases passed on the production preview after adjusting obsolete fixture assumptions and matching the built runtime. All 11 opt-in cases subsequently passed with scoped coaching, scheduling, attendance and enrolment fixtures. The attendance assertion was updated to exercise the authorized amendment after finalization, alongside fresh proof, preserved timestamps and audit history. The added live member case passed after correcting its matrix locator. Targeted production-preview runs recorded 25 passing attempts and one superseded attendance assertion failure. In total, 103 distinct browser cases passed across the recorded runs, with no remaining failures or skips among those cases.

The live reservation case that was skipped in the Phase 3K browser run now passed. It booked isolated inventory, confirmed the issued reference and occupied slot, denied a different owner, cancelled and verified that availability returned. Other live runs used existing synthetic fixtures for equipment, events, dashboards, reporting, progress and membership. The browser printed a genuine synthetic invoice and an aggregate analytics report to in-memory PDFs. Accessibility checks, responsive assertions at all eight supported widths, dark/light/system themes, mouse, keyboard, touch and reduced motion were exercised on representative routes. Catalogue, facility gallery, membership, pass, coaching, equipment, progress and receipt cases exercised the eleven creative components and the Financial Receipt Printer. The checks are sampled local evidence.

The production build passed. The built entry script was 392.54 kB (129.95 kB gzip), the analytics chunk was 8.44 kB (3.03 kB gzip), and the motion journey remained a separate 113.83 kB chunk (44.73 kB gzip). Media regression covered deferred mobile video, format fallback and off-screen pausing. A three-run direct local sample measured a 2-query sport catalogue at 2–3 ms, a 33-query venue dashboard at 35–51 ms, an 18-query executive report at 43–55 ms and a 14-query financial report at 25–27 ms, excluding network and browser time. Fingerprints matched across 61 model tables before and after the read-only sample. Browser write runs retained synthetic booking, enrolment, event and equipment history, and disabled temporary accounts or restored prior synthetic login state after verification.

Production identity, operational, financial, infrastructure and release quality gates remain open. Phase 5 requires approval. Additional expenditure was ₹0. [Academic demonstration and consolidated Phase 5 gates](docs/LOCAL_RELEASE.md) · [Costs](COST_REGISTER.md#phase-4j)

## Phase 4I historical analytics and reporting · 13 December 2026

Started from `2709fc882f4ea142b6bfd62f5fd294a9a4b91662`. Added a shared read-only aggregation layer for nine report sections and the matching CSV and print workspace. Existing venue roles and assigned coaching scope gate each report and export. Financial metrics separate verified allocated receipts and finalized verified returns from claims and unallocated funds. No new schema, dependency or production service was required.

Verified the isolated MySQL 8.4.9 profiles. The read-only sweep left full-row fingerprints unchanged across 47 business tables. On the demo venue's default 30-day range, direct report execution took 11–19 queries per report and 15–53 ms elapsed in the sampled local run. The executive overview used 18 queries. These measurements exclude browser and network time. Day buckets use venue calendar boundaries calculated in Django, keeping local grouping independent of MySQL named time zone tables.

The full Django/MySQL suite passed all 238 tests, including eight new reporting tests. Phase 4H's 230 passes were the prior baseline. Django reported no migration drift. The production TypeScript, client and prerender builds passed. Both live Chrome tests passed against isolated Django/MySQL. They covered dashboard navigation, venue and date filters, server-backed financial values, accessible daily values, CSV download, print-media layout, empty ranges, and customer, coach and sales restrictions. The financial report passed horizontal overflow checks at all eight widths. Sampled axe checks reported zero WCAG 2 and 2.1 A and AA violations under dark, light and system appearance with reduced motion enabled. Browser verification used temporary synthetic staff accounts that were disabled afterward.

Facility utilization remains unavailable because past opening conditions cannot be reliably reconstructed. Allocation durations, booking demand and verified participation are separate metrics. Current-state dimensions and historical limitations are labelled. Reports carry a demonstration disclosure and remain outside statutory accounting or tax reporting. Phase 4J remains the final integration and regression checkpoint. The existing identity, operational finance, production data, deployment and restore gates remain open. Additional expenditure was ₹0. [Analytics API](docs/ANALYTICS_API.md) · [Costs](COST_REGISTER.md#phase-4i)

## Phase 4H operational dashboards and rehearsal · 13 December 2026

Started from `cc32ed8c3412bd667dba1bed6bab056530bfeb1b`. The six role views use the existing account shell and verified sessions. Venue context is chosen per role. The platform staff directory is read-only, and the original operator role provisioning remains in place. No migration or new dependency was needed. The local runtime, migration and test profiles were verified on isolated MySQL 8.4.9. Read-only dashboard checks left fingerprints identical across 47 operational tables. Chrome used temporary synthetic accounts and an unpublished venue for scope testing, then disabled the temporary accounts. Transactional rehearsal writes ran in the isolated test database.

The new backend rehearsal used existing services to create a reservation, confirm training and event places, place customers on both waitlists, reserve equipment, record desk check-in and coach attendance, complete and finalize a session, observe updated progress, and issue and return equipment. The synthetic membership rehearsal recorded a claim, rejected unauthorized and same-recorder review, then independently verified it and observed the summary change. Tests checked owner, role and venue isolation, mixed-role switching, venue-local day boundaries, bounded result sets and empty states.

The full suite passed all 230 Django/MySQL tests, including six new dashboard tests. The prior Phase 4G baseline was 224. The production TypeScript, client and prerender build passed. Two live Chrome cases passed across all six roles, covering existing links, empty states, venue selection, mixed-role navigation, touch and keyboard. Customer and venue-admin layouts passed overflow checks at all eight supported widths. Axe reported zero violations on sampled customer views in dark, light and system appearance and on the sampled venue-admin view. Reduced motion was exercised on the customer dashboard.

| Release area | Remaining gate |
| --- | --- |
| Security and identity | Approve privileged MFA, step-up and recovery policy. Complete production identity configuration and verify it on the release origin. |
| Data and operations | Replace or label synthetic data and confirm venue inventory, operating hours, check-in and correction policies with operators. |
| Financial operations | Obtain approval for actual reconciliation, settlement evidence and the existing tax and receipt configuration. Local tests use synthetic commerce. |
| Deployment and resilience | Approve TLS, secrets and deployment configuration. Rehearse backups, restore, rollback and operational monitoring with the deployed stack. |
| Performance and accessibility | Measure deployed latency and run the release-wide keyboard, screen reader and accessibility review. Phase 4H samples cover representative local dashboard views. |

Phase 4I analytics and reporting, Phase 4J final operational integration and regression, and Phase 5 production readiness retain separate approval gates. Additional expenditure was ₹0. [Dashboard API](docs/DASHBOARD_API.md) · [Costs](COST_REGISTER.md#phase-4h)

## Phase 4G sports events and participation · 13 December 2026

Started from `005ab1be7fdb4e47bdf434d888409495c9d71b9f`. The additive `sports_events.0001_initial` migration creates events, registrations, audit and idempotency records. The isolated MySQL 8.4.9 development and test profiles were verified. The seed added four synthetic Velocity Arena events, including an open event, a full event with a queue, a cancelled registration and a completed event with a recorded check-in. The second run added zero. Full-row fingerprints across 56 existing operational tables matched from before migration through seed replay, including equipment, training, attendance and achievement data. Browser fixtures were archived and their temporary logins disabled.

All 224 Django/MySQL tests passed, including 13 focused event tests. Django detected no pending model changes. The independent MySQL scenarios confirmed one final-place allocation, two-way shared-facility exclusion against bookings and training, two-way customer conflict exclusion against bookings and training, duplicate request replay with one registration, FIFO promotion during concurrent cancellation and entry, and consistent check-in during both event and individual cancellation races.

The TypeScript, production client and prerender builds passed. Two live Chrome cases passed against isolated Django/MySQL, along with two shared brand and theme regressions. The event cases covered discovery, filtering, availability, keyboard navigation, draft creation, publication, conflict feedback, customer registration and FIFO promotion, venue roster lookup and check-in, fresh-authenticated cancellation, completion and separate participation in the Progress Hub. Catalogue, detail, staff and customer layouts passed horizontal overflow checks at all eight supported widths. The event detail axe scans reported zero violations with WCAG 2 and 2.1 A and AA tags in dark, light and system settings. Phase 4F's 211 backend tests were the prior baseline.

This local workflow allocates one facility per event and uses manual staff check-in. It does not alter training achievement criteria. Production remains gated by approved venue event schedules, operating and check-in policies, identity readiness, deployment and restore checks. No paid services or media were added. [Events API](docs/EVENTS_API.md) · [Media](MEDIA_REGISTER.md#phase-4g-event-illustrations) · [Costs](COST_REGISTER.md#phase-4g)

## Phase 4F athlete progress and Album Rail · 13 December 2026

Started from `8bf2ad804e05a8d2036cda3777a674139bfbf350`. The additive `athlete_progress.0001_initial` migration creates definitions, awards and award events on the isolated SportSync MySQL 8.4.9 profiles. Seed runs created ten definitions and then zero. A further replay produced matching full-row fingerprints for 53 operational tables across identity relations, catalogue, reservations, memberships, commerce, coaching and equipment. Synthetic awards derive from existing finalized attendance. Browser login temporarily enabled a seeded athlete and created an empty synthetic customer. Both test passwords were disabled after use.

New checks passed. Django reported no pending model changes and all 211 Django/MySQL tests passed, including five new progress tests. The independent award race returned successful earned results from two distinct MySQL connections while persisting one award and one event. The production TypeScript, client and prerender builds passed. Both live Chrome tests passed against isolated Django/MySQL. They covered the navigation, private data, earned, in-progress and locked states, empty onboarding, mouse drag, touch swipe, keyboard navigation and reduced motion. Hub and Album Rail passed horizontal overflow checks at the eight supported widths. The album axe scan reported zero violations under the tested dark, light and system appearances with WCAG 2.0 and 2.1 A and AA tags. Phase 4E's 206 backend tests were the historical baseline.

The initial album has ten editorial definitions and depends on finalized coaching records. Period views and history responses are bounded, and participation does not measure athletic ability. Before production, venue operators need verified attendance data and a correction policy. The existing identity, deployment and restore gates still apply. Added expenditure was ₹0. [Progress API](docs/PROGRESS_API.md) · [Media provenance](MEDIA_REGISTER.md#phase-4f-achievement-badges) · [Costs](COST_REGISTER.md#phase-4f)

## Phase 4E equipment management and Spin Viewer · 13 December 2026

Started from `1e794a48fccc71f714f1c66aad1fd6749411c7fb`. The uncommitted handover contained the eight equipment models, service, admin registration, private API prefixes and the already applied `equipment.0001_initial`. The checkpoint preserves them and adds `0002`, the API, fixtures and frontend. The service now revalidates permissions inside the transaction, measures peak overlapping demand, gates issue to the collection window, releases only physically returned units, and records linked cancellation and damage transfers atomically.

Verified the separate isolated development and test profiles on MySQL 8.4.9 at `127.0.0.1:33084`. Model row counts matched immediately before and after the additive migration, including 71 accounts, 4 reservations, 2 subscriptions, 3 payments, 30 training sessions, 31 enrolments and 11 attendance rows. The eight equipment tables were empty at migration time. The seed created two catalogue entries and their fixtures on the first run and zero on the second. Chrome wrote only synthetic fixture operations, then archived the fixture item and disabled the temporary accounts. The original academic database and Django project were outside the work.

New verification passed. Django discovered no pending model changes. All 14 focused equipment tests and all 206 tests in the full Django/MySQL regression suite passed. The six independent-connection races each produced one successful mutation and one conflict, with consistent final state.

| MySQL race | Verified outcome |
| --- | --- |
| Final individually tracked unit | Only one reservation commits. |
| Competing bulk requests | Committed demand stays within usable quantity. |
| Duplicate physical issue | Only one outstanding allocation exists. |
| Duplicate partial return | Only one unit is released. |
| Planned maintenance versus reservation | Stock cannot be both held and promised. |
| Stock reduction versus reservation | Existing commitments remain satisfiable. |

The TypeScript, client and prerender production build passed. Existing bundle warnings concern library `use client` directives. All three new live Chrome cases passed against isolated Django/MySQL, covering catalogue navigation, filters, availability, mouse and touch rotation, keyboard and hotspots, reduced motion, three appearance settings, and the customer and staff loan workflows. Two shared Chrome regressions for brand navigation and first-paint theme also passed. Catalogue, detail, customer history and staff layouts passed horizontal overflow checks at 1920, 1440, 1280, 1024, 768, 390, 360 and 320 CSS pixels. The equipment detail axe scans reported zero violations under the tested themes with WCAG 2 and 2.1 A and AA tags. Phase 4D's 192 Django tests and six targeted browser cases were the historical baseline.

The current release uses synthetic stock at one venue. The two seeded items have procedural 3D views, and other items use approved photography or HTML specifications. The staff queue, maintenance history and audit results have bounded result sets. Production still requires verified venue inventory and operating policies together with the existing identity, deployment and restore gates. Equipment payments and production rollout are outside the approved phase. Additional expenditure was ₹0. [Equipment API](docs/EQUIPMENT_API.md) · [Media](MEDIA_REGISTER.md#phase-4e-equipment-illustrations) · [Costs](COST_REGISTER.md#phase-4e)

## Phase 4D attendance and smart check-in · 13 December 2026

Verified clean checkpoint `c596f79` and separate runtime, migration and test profiles on isolated MySQL 8.4.9. Applied the additive `coaching.0004` attendance migration. Existing operational model row counts matched before and after. The historical fixture reused five synthetic participants and created five attendance records, a correction and one finalization. A repeat added zero attendance decisions. Django checks and migration drift checks passed.

The full Django/MySQL suite passed 192 tests, including 12 attendance cases. Four independent-connection races covered duplicate check-in, check-in against individual enrolment cancellation, check-in against session cancellation, and simultaneous finalization. Duplicate check-in produced one 201 and one 409 with one record and one audit event. Each cancellation race serialized the outcome and retained attendance when check-in won. Simultaneous finalization returned one 201 and one 200 replay with one finalization. The test suite also verified the timing boundaries, venue-local timestamps, cancelled and waitlisted rejection, role and owner isolation, fresh proof for corrections, and existing Athlete Pass verification and rotation.

Six targeted Playwright cases passed. Four used live Django/MySQL for receptionist lookup and check-in, assigned coach marking, password-confirmed correction and finalization, and private customer attendance history. Two public scheduling and enrolment regressions passed on the normal preview port. Chrome exercised the eight supported widths, keyboard and touch, dark, light and system themes, reduced motion, sampled WCAG AA Axe checks and dialog focus. The production build passed. The default preview on port 4174 served the protected attendance route after Django restarted on port 8000. Temporary browser accounts were disabled and their recorded attendance was retained when verification sessions were closed.

The local timing defaults are configurable. Athlete Pass verification is an optional desk lookup, and manual lookup remains available independently of paid membership. Camera scanning remains outside this checkpoint. Existing production identity, deployment, operational payment and real coaching data gates remain open. Additional expenditure was ₹0. [Attendance API](docs/COACHING_API.md#attendance-and-smart-check-in)

## Phase 4C training enrolment and waitlists · 13 December 2026

Verified clean checkpoint `93af93e` and the separate runtime, migration and test profiles on isolated MySQL 8.4.9. Applied additive migration `coaching.0003`. Existing operational model row counts matched before and after. The seed configured four synthetic capacities and created seven enrolment records, including cancellation and promotion. It created zero records on repeat. Django checks, migration drift checks and the production frontend build passed.

The full Django/MySQL suite passed 180 tests, including 15 enrolment tests. Five independent-connection races verified the final seat, same-customer duplicate replay, replacement booking versus enrolment, concurrent cancellations with distinct promotions, and a new entrant competing with an eligible waitlist customer. The final seat and overlapping commitment races each produced one 201 and one 409. A duplicate request produced one 201 and one 200 replay with one active seat. Two concurrent cancellations promoted exactly two waiting customers. In the newcomer race, the existing waitlist customer received the released seat and the newcomer received 409. Targeted tests also exercised rollback, account and schedule revalidation, venue scope, private coach rosters and session cancellation safeguards.

Fifteen distinct Playwright cases passed across targeted runs. Four Phase 4C cases exercised live customer, staff and coach workflows against isolated Django/MySQL, including stale availability, explicit waitlist entry, cancellation, promotion, capacity configuration, customer lookup and coach roster privacy. Ten reservation regressions and one public scheduling regression passed. Chrome covered all eight supported widths, keyboard and touch controls, all three themes, reduced motion and sampled WCAG AA Axe checks. The production preview on port 4174 served live capacity after the Django restart on port 8000. Temporary browser accounts were disabled, the demo coach password was restored to unusable and verification sessions were cancelled.

Existing release gates for identity, deployment, operational payments and approved real facility and coaching data remain open. The staff scheduler blocks material changes while confirmed enrolments exist. Session expiry is visible to customers when the session starts and can be persisted by the expiry command or session completion. Attendance and check-in remain Phase 4D. Additional expenditure was ₹0. [Coaching API](docs/COACHING_API.md#session-enrolment-and-waitlists)

## Phase 4B training scheduling and calendar · 13 December 2026

Verified clean checkpoint `2663e8b` and the isolated runtime, migration and test profiles on MySQL 8.4.9. Applied scheduling migration `coaching.0002`. Existing operational, identity, booking, coaching, membership and financial model row counts matched immediately before and after. Django checks and migration drift checks passed. The seed created four batches and twelve weekday, weekend and historical demonstration sessions. Its repeat run added zero records.

The full Django/MySQL regression run passed all 165 tests, including 14 scheduling cases. Independent MySQL connections verified five races. A customer reservation and training publication reached the same held facility row and only one committed. The other races exercised a shared coach across venues, simultaneous draft publication, competing reschedules, and cancellation with replacement booking. Tests also covered UTC conversion, DST gaps and folds, operating hours, overnight sessions, maintenance, adjacency, atomic recurring validation, venue permissions, private history and explicit completion.

Eighteen targeted Playwright cases passed across the regression run and focused rerun. These included three Phase 4B cases, ten reservation regressions and five public coaching regressions. Live Chrome exercised public schedule discovery, staff draft creation from a recurrence preview, publication, rescheduling, cancellation and booking availability changes, plus the coach's upcoming and historical lists. The checks used eight supported widths, keyboard input, dark, light and system themes, reduced motion and sampled WCAG AA Axe checks. The production frontend build passed. The default preview on port 4174 returned published sessions after the Django restart on port 8000. Temporary browser credentials were disabled or restored after verification.

Elapsed sessions require staff confirmation to become completed. The scheduler uses existing hours, closures and assignment roles, with no approved cross-venue travel buffer. The supported inventory edit path protects scheduled training as well as confirmed reservations. Existing identity, deployment, operational payments and approved real coaching data gates remain open. Additional expenditure was ₹0. [Coaching API](docs/COACHING_API.md#training-batches-and-sessions)

## Phase 4A coaching and training catalogue · 13 December 2026

Verified a clean start at `9d994a8` and connected the runtime, migration and separately provisioned test profiles to MySQL 8.4.9 on port 33084. Reviewed and applied additive migration `coaching.0001_initial`. Existing identity, catalogue, reservation, membership and commerce model row counts matched immediately before and after the migration. Migration drift and Django system checks passed. The local seed created four coaches and four programmes, then created zero records on a second run.

All 151 Django/MySQL tests passed, including seven Phase 4A cases covering database constraints, existing coach roles, venue relationships, shared-profile rules, CSRF, public visibility, revocation, permitted self-service, programme publication and historical relationships. The production frontend build passed.

Nine targeted Playwright tests passed, including seven Phase 4A cases and existing brand and system-theme regressions. Live Chrome used Django sessions and isolated MySQL for public searches and filtering, profile navigation, staff draft creation, publication, unpublication and archival, and a coach self-service edit and reload. Public and key workspace layouts fit all eight supported widths. Chrome also checked portrait loading, focus, touch, the reduced-motion fallback, all three themes and sampled WCAG AA Axe checks. Default preview port 4174 served four live coaches and four programmes after the Django restart on port 8000. Temporary browser credentials were disabled or restored after testing.

The development fixture uses the one existing demo venue. Multi-venue behavior was verified with two venues in the isolated test database. Synthetic programme definitions carry no scheduling or enrolment data. Existing privileged MFA and recovery, mail, OAuth, HTTPS, deployment and operational payment gates remain open. Public launch also requires approved real coach profiles, portraits, permissions and qualifications. Additional expenditure was ₹0. [Coaching API](docs/COACHING_API.md) · [Media provenance](MEDIA_REGISTER.md#phase-4a--coaching)

## Phase 3L refunds and reconciliation · 13 December 2026

Reviewed the additive migration and applied `commerce.0004_refund_reconciliation` to isolated MySQL 8.4.9. Seven existing financial and entitlement table fingerprints matched before and after. Migration drift checks and the production build passed.

All 144 Django/MySQL backend tests passed, including 14 new refund tests. Independent connections produced one approval, one verified return and one adjustment under contention, and serialized finalization against concurrent subscription cancellation. Tests also verified exact source amounts, reservation release, cross-method duplicate handling, separate evidence persistence after injected rollback, frozen invoice totals, scoped access and the absence of an authorization bypass for superadmins.

All 14 targeted Playwright tests passed, including four refund and reconciliation cases with A4 printing, all eight widths, themes and sampled accessibility checks. Live Chrome on isolated Django/MySQL completed an owner request, independent approval, reception recording, independent verification, combined audit, owner printing and cross-owner denial. MySQL retained the original paid order, a verified return and one adjustment, and the linked subscription resolved as cancelled. Synthetic test accounts were disabled after verification. No external money moved.

Disputed movements that cannot be matched to an approved exact return remain in reconciliation. Operational settlement policy, tax and statutory credit notes, evidence retention, privileged MFA and recovery, OAuth, email and deployment gates remain open. Additional expenditure was ₹0. [Commerce API](docs/COMMERCE_API.md) · [Architecture](docs/COMMERCE_ARCHITECTURE.md)

## Phase 3K Financial Receipt Printer · 13 December 2026

Verified the clean starting checkpoint `08b28bb`. Reused the reservation printer housing and the existing commerce document GETs. Paid orders present issued records only. Document selection, replay and browser printing do not write financial state. Both document types produced a single A4 page from the test fixture in Chromium, with controls hidden and the demonstration disclosure visible. The production frontend build passed. Backend services and schema were unchanged.

Live Chrome reopened an existing synthetic paid order, replayed the receipt and refreshed the invoice as the owner. A venue reviewer could read the receipt and a different customer could not. The temporarily re-enabled synthetic accounts were restored to inactive status and the order, payments, invoice, receipt, audit, subscription and pass fingerprints matched before and after. Two focused Django/MySQL tests independently checked document issuance, frozen totals, ownership and venue authorization.

Playwright passed 20 targeted cases, including four new financial document cases and the existing reservation printer regression. One opt-in live reservation write case was skipped with prior evidence retained. The document tests covered all eight widths, three themes, reduced motion, keyboard focus, sampled Axe and A4 output.

Operational payments, statutory tax and invoice configuration, privileged MFA and the existing production release gates remain open. Additional expenditure was ₹0. [Commerce API](docs/COMMERCE_API.md)

## Phase 3J commercial frontend · 13 December 2026

Verified the clean starting checkpoint `f6004f3`. The production frontend build passed. All 130 Django/MySQL 8.4.9 tests passed, including exact customer lookup, venue-scoped details, staff-only maker metadata and checkout release gating. Django migration drift checks passed. No schema migration was needed. The local synthetic checkout fixture published once and preserved the profile on repeat.

Live Chrome used separate synthetic customer, sales, receptionist and reviewer accounts with genuine Django sessions and password proof. It created a customer order and UPI claim, confirmed that the claim did not activate membership, verified with an independent reviewer, and opened the paid order, demonstration documents and active athlete pass from the customer account. Sales created a linked assisted order and reception recorded cash without access to verification. MySQL retained one paid order, one pending order, one verified payment, one submitted payment, one receipt and one pass from these checks. The test accounts were disabled, and the browser sessions were closed.

All 15 targeted Playwright tests passed, including six commerce cases and nine membership and athlete pass regressions. Coverage included all eight supported widths, dark/light/system themes, reduced motion, sampled accessibility scans, uncertain retries, role and venue denial, maker-checker separation and terminal order states. The local preview continues to use the saved Google development configuration. Operational payments, legal tax treatment and statutory invoices remain gated, along with production identity, MFA, email, OAuth, deployment and monitoring. Additional expenditure was ₹0. [Commerce API](docs/COMMERCE_API.md)

## Phase 3I offline payment reconciliation and financial documents · 12 December 2026

Verified the starting checkpoint `4873be1`. Reviewed the SQL and applied `memberships.0004_verified_offline_payments` and `commerce.0003_verified_offline_payments` on isolated development MySQL 8.4.9. Before and after fingerprints matched for 13 existing tables across identity, catalogue, reservations, memberships, commerce and sales. Django checks passed and migration drift and pending operations were clear. No development payment or tax records were seeded.

All 127 Django/MySQL tests passed, including 18 new payment tests. Separate connections produced one verified payment and one already-reviewed response, and one accepted claim and one blocked cross-method reference. Cancellation and exact-boundary expiry preserved independently confirmed funds as unreconciled. A document failure rolled back activation, and the separate evidence write won against concurrent rejection. A held order lock triggered MySQL 1205. Verification retried successfully and restored the original session timeout. Tests also verified role, fresh proof, CSRF and origin, frozen terms after retirement, the paid-state constraints, one commercial subscription and document pair per paid order, and protected financial mutation paths.

TypeScript, the production build and all nine targeted membership and athlete pass browser tests passed. The updated local preview returned 401 for anonymous payment access, 24 sports, three published plans and configured Google bootstrap after restarting the verified workspace Django listener. Reconciliation and invoices are synthetic only. Existing production identity, MFA, email, OAuth, origin/proxy and deployment gates remain open, as do operational tax, issuer, invoice and live payment controls. Additional expenditure was ₹0. [Commerce architecture](docs/COMMERCE_ARCHITECTURE.md) · [API](docs/COMMERCE_API.md)

## Phase 3H commerce, sales leads, tax profiles and pending orders · 12 December 2026

Implemented ackend/commerce (TaxProfile, MembershipLead, MembershipOrder, OrderRequest), additive MySQL 8.4 migrations (commerce.0001_initial, commerce.0002_alter_taxprofile_published_scope_key), integer-paise tax-inclusive derivation (ackend/commerce/tax.py), customer-first lock-ordered services (ackend/commerce/service.py), overdue order sweep command (expire_pending_orders), and private JSON endpoints under /api/v1/orders/ and /api/v1/sales/ (ackend/commerce/views.py).

Verified clean Django system and migration checks on sportsync4_dev plus all 10 commerce tests and 109 total backend tests (ccounts, catalogue, eservations, memberships, commerce) on isolated MySQL 8.4 (sportsync4_test), confirming tax-inclusive rounding reconciliation, production tax verification gates, MySQL CheckConstraint and GeneratedField enforcement, queryset write guards, role separation across customer/receptionist/sales/venue-admin/superadmin, idempotent retries, and multi-threaded MySQL concurrency safety. Verified payment confirmation, financial receipts, subscription activation, and live legal tax verification remain open for Phase 3I and production release gates. Additional expenditure was ₹0. [Commerce contract](docs/COMMERCE_API.md)
## Phase 3G frontend digital athlete pass and Depth Card · 12 December 2026

Implemented rontend/src/memberships/passApi.ts, rontend/src/memberships/athlete-pass.css, and rontend/src/memberships/AthletePassSection.tsx, and integrated Memberships into /account (rontend/src/pages/Account.tsx). Rendered the interactive Depth Card Digital Athlete Pass with tier appearance (elocity-blue, championship-gold, 	itanium-silver), reduced-motion-safe 3D tilt, deterministic verification matrix, CSRF-protected pass rotation (POST /api/v1/passes/{reference}/rotate/), subscription history list, empty-state guidance, and the role-gated venue-staff pass verification desk (POST /api/v1/passes/verify/).

Verified clean 	sc --noEmit, Vite client build, SSR bundle, and static prerender output, plus all 3 Playwright browser and @axe-core/playwright WCAG 2.1 AA accessibility tests (rontend/tests/athlete-pass.spec.ts) across desktop (1280x800) and mobile (390x844) viewports with zero violations and zero horizontal overflow. Commerce (Phases 3I–L) and production release gates remain open. Additional expenditure was ₹0. [Athlete pass contract](docs/ATHLETE_PASS_API.md)
## Phase 3F digital athlete pass backend · 12 December 2026

Applied additive migration memberships.0003_athletepass on isolated MySQL 8.4.9 (sportsync4_dev via migrate profile and sportsync4_test via test runner). Added AthletePass with SHA-256 digest-only token persistence (	oken_digest), non-secret 	oken_preview, database check constraints for status and revocation timestamps, one-to-one otated_from lineage, and verification audit counters.

Implemented lock-ordered issuance, rotation, administrative revocation, and venue-scoped verification (ackend/memberships/pass_service.py), owner and venue-staff REST routes (GET /api/v1/passes/current/, POST /api/v1/passes/{reference}/rotate/, POST /api/v1/passes/verify/) under PRIVATE_API_PREFIXES with Cache-Control: no-store, and read-only AthletePassAdmin inspection excluding 	oken_digest.

All 25 memberships tests and the full 99-test Django/MySQL suite passed, including DB check constraint backstops, immediate pass invalidation upon subscription suspension/cancellation/expiry, cross-account 404 isolation, venue-role authorization and scope checks, and two-connection MySQL Barrier(2) issuance and rotation races. Frontend pass UI (Phase 3G), commerce (Phases 3I–L), and production release gates remain open. Additional expenditure was ₹0. [Athlete pass contract](docs/ATHLETE_PASS_API.md)
## Phase 3E subscription architecture and backend · 12 December 2026

Applied additive migration memberships.0002_subscription on isolated MySQL 8.4.9 (sportsync4_dev via migrate profile and sportsync4_test via test runner). Added Subscription and SubscriptionRequest models with database check constraints for [starts_at, ends_at) bounds, INR integer-paise commercial terms, lifecycle status/timestamp invariants, scope exclusivity, and idempotent activation/renewal keys.

Implemented the anchor-timezone calendar-month/annual validity engine (ackend/memberships/validity.py), lock-ordered lifecycle services (ackend/memberships/subscription_service.py), and owner-scoped REST endpoints (GET /api/v1/subscriptions/, GET /api/v1/subscriptions/current/, GET /api/v1/subscriptions/{reference}/) protected under PRIVATE_API_PREFIXES with Cache-Control: no-store. Customer self-activation of paid plans remains closed until Phase 3I verified payment reconciliation.

All 20 memberships tests and the full 94-test Django/MySQL suite passed, including direct DB constraint backstops, month-end/leap-year clamping, scheduler-independent expiry, historical price preservation across plan retirement, cross-account 404 isolation, and a two-connection MySQL Barrier(2) activation race yielding one active subscription and one 409 subscription_already_active. Digital athlete pass backend (Phase 3F), frontend pass (Phase 3G), commerce (Phases 3I–L) and production release gates remain open. Additional expenditure was ₹0. [Subscription contract](docs/SUBSCRIPTION_API.md)
## Phase 3C–D public membership experience · 12 December 2026

TypeScript and the production build passed. Playwright passed 55 cases, with the opt-in reservation write scenario covered by prior evidence. All six membership cases passed again after the cold-load layout fixes. Coverage included all eight widths, dark/light/system, sampled Axe, keyboard, touch, reduced motion, price disclosure, both billing periods, and API loading, empty and recovery states. The added navigation link prompted a tablet spacing fix, and the facility, reservation and sports regressions passed after it.

Live Chrome rendered the three published synthetic plans from isolated Django/MySQL through both public membership endpoints. The live API also returned 24 sports, 15 facilities and configured Google bootstrap. All displayed membership prices include **Inclusive of all applicable taxes (including GST)** directly below the amount and interval. Savings use published integer-paise totals. The API lacks explicit tax metadata, so the display convention applies to synthetic prices and other amounts await confirmed metadata. Published terms and the database schema were unchanged. [Membership API](docs/MEMBERSHIP_API.md)

Worst cold local Chrome results in dark and light for LCP/CLS were 0.456 s/0.0388 on desktop and 1.628 s/0.0236 on mobile for the Arena, and 0.200 s/0.0033 and 1.700 s/0.0064 for the annual Platinum detail. The 390 px mobile profile used 4× CPU slowdown, 75 ms latency and 200 KiB/s throughput. Both routes meet the 2.5 s/0.05 targets. Plan details also meet the 0.01 CLS stretch target. Loading placeholders and stable small-screen heading and billing layouts resolved the cold mobile shifts.

Production release gates below still apply. Subscriptions, verified athlete passes and commerce await approval. Additional expenditure was ₹0. [Creative roadmap](PLANS.md#creative-component-roadmap)

## Phase 3A–B membership catalogue · 12 December 2026

Reviewed the additive SQL and applied `memberships.0001_initial` on isolated MySQL 8.4.9. The migration adds four catalogue tables and constraints for identities, state chronology, one current version, billing intervals, exact INR amounts and benefit configuration. The development fingerprint matched existing identities, sports, facilities, schedules and reservations. The seed published three synthetic versions on its first run and zero on its second.

The full Django/MySQL suite passed all 86 tests. The final 12 membership tests passed after hardening detached-instance and bulk-write guards. They cover admin authorization and CSRF, historical immutability, DB constraints, published and venue visibility, repeatable fixtures, and independent MySQL connections racing publication and a stale price edit. The live preview returned three demo plans, 24 sports and 15 facilities, with the signed-out reservation guard and configured Google bootstrap. Both focused Playwright regressions passed. The prior frontend build remains applicable.

Commerce, subscriptions and pass issuance await separate approval and implementation. Production privileged MFA and recovery, email delivery, live Google Security tests, production OAuth, trusted origins and proxy, deployment and database operations, backup and restore, monitoring and field performance remain open. Additional expenditure was ₹0. [API and fixtures](docs/MEMBERSHIP_API.md) · [Commercial approval decisions](docs/MEMBERSHIP_ARCHITECTURE.md#approval-boundaries-for-later-phase-3)

## Phase 2R catalogue and Sports Spotlight · 12 December 2026

The isolated MySQL seed added 20 sports and 11 facilities, then added zero on repeat. All 24 sports have distinct slugs and published detail routes. The existing category URLs remain valid. Athletics retains Track & field, with Fitness & movement for gym, yoga and gymnastics. The catalogue has seven categories.

The new synthetic inventory consists of cricket practice nets, basketball, tennis, volleyball, squash and pickleball courts, a table tennis hall, combat and fitness studios, a chess room and an archery range. Gymnastics, Hockey, Kabaddi and Water Polo have no bookable demo inventory. Pre-seed fingerprints matched existing sport, facility, schedule and reservation records and existing facility-to-sport links. No migration was needed. The homepage still returns the four original film sports.

All 26 targeted Django/MySQL tests passed, including catalogue data, reservation checks and both commit orders in 14 inventory races. TypeScript and the production build passed. The combined browser run and 16-check focused rerun covered all 50 cases. The rerun confirmed the corrected booking-link accessible name and exact matching for Tennis and Table Tennis. Live Chrome booked and cancelled the new basketball court, checked ownership and confirmed occupancy release. Browser coverage includes 24 detail routes, facility filter and empty states, all eight widths, dark/light/system, sampled Axe, Prism keyboard navigation, pointer drag, touch swipe and reduced motion. [Media and licences](MEDIA_REGISTER.md#phase-2r--sports-spotlight-and-catalogue)

Cold local Chrome samples in dark and light measured worst desktop LCP/CLS of 0.476 s/0.0023 for Spotlight and 0.224 s/0.0008 for Cricket detail. At 390 px with 4× CPU slowdown, 75 ms latency and 200 KiB/s throughput, the worst measures were 1.988 s/0.0105 and 1.792 s/0.0011. Both meet the required limits. Spotlight is above the optional 0.01 CLS stretch target. The catalogue preloads its lead photo and uses CSS card entrances. Existing homepage films and prior reservation performance evidence carry forward.

Production MFA and recovery, email, OAuth and live Google Security, trusted origin and proxy settings, deployment, database operations, backup and restore, monitoring and field measurements remain open. Additional expenditure was ₹0. [Updated creative roadmap](PLANS.md#creative-component-roadmap)

## Phase 2.4 reservation concurrency and integrity · 12 December 2026

Phase 2 is complete for local development. All 73 Django/MySQL tests and 23 targeted Playwright tests passed. TypeScript, the production build and migration drift checks passed. Live Chrome booked, read and cancelled a synthetic reservation through Django/MySQL and verified cross-account denial and occupancy release. Prior responsive and performance evidence still applies. [Local Phase 2.3C–D evidence](#phase-23cd-reservation-experience--12-december-2026)

### Real MySQL race results

The final run synchronized independent MySQL 8.4.9 connections at the first contested row lock. Each row below uses a different slot. Rate limits were exercised separately.

| Workers / POST attempts | 201 confirmed | 409 occupied | Replays / 429 / unexpected | Final confirmed for slot | Duration |
| --- | ---: | ---: | --- | ---: | ---: |
| 2 / 2 | 1 | 1 | 0 / 0 / 0 | 1 | 61 ms |
| 5 / 5 | 1 | 4 | 0 / 0 / 0 | 1 | 101 ms |
| 10 / 10 | 1 | 9 | 0 / 0 / 0 | 1 | 183 ms |
| 20 / 20 | 1 | 19 | 0 / 0 / 0 | 1 | 382 ms |

- **Independent slots and replay.** Four independent requests all committed in 98 ms, and two same-customer requests for different starts both committed in 71 ms. Matching keys produced one commit and one replay in 50 ms. Mismatched payloads produced one commit and one 409 in 53 ms. A deliberately discarded success response recovered the original reference. Replay authorization, seven-day retention and cleanup preserved history.
- **Cancellation.** Two simultaneous matching cancellations produced one state transition and one replay in 52 ms. Both cancellation and rebooking orders were verified for competing customers in 50–61 ms. An uncommitted cancellation still reported occupied. Same-customer rebooking after cancellation committed in 56 ms.
- **Inventory.** Fourteen two-worker races tested both commit orders for deactivation, unpublication, hours, exceptions, temporary closure, maintenance and slot duration in 86–185 ms. Booking first preserved the reservation and rolled back the edit. Edit first made the subsequent request return 404 or 409. The Django admin is the supported mutation path, and synthetic seeding locks the venue and writes schedules only for new facilities. Public APIs are read-only for inventory. Direct SQL, shell and bulk mutations of existing inventory sit outside this coordination guarantee.
- **Lock recovery.** The normal matrix recorded zero deadlocks and timeouts. A deliberately induced InnoDB deadlock recovered after one retry in 64 ms. A held facility lock produced three MySQL lock timeouts and a controlled 503 in 3.29 s, with no partial write. A held admin lock produced one timeout and a retry notice in 1.06 s. These are bounded local measurements.

### Integrity and findings

Verified customer-before-facility locking, commit-before-confirmation, half-open intervals, rollback before insertion and after idempotency/cancellation writes, owner scope, CSRF, session expiry and suspension, account/IP throttling, bounded history, private-data exclusion, venue midnight, daylight saving transitions and policy boundaries. MySQL rejected invalid foreign keys, references, intervals and cancellation states. Representative occupancy and history query plans used their supporting indexes. The fixture overlap scan found zero confirmed overlaps under READ COMMITTED.

| Severity | Finding and resolution |
| --- | --- |
| P1 | Immediate lock retries exhausted at 5, 10 and 20 workers. Scoped InnoDB row-lock waits and bounded transaction retries returned all expected conflicts in the final matrix. Admin lock contention now rolls back with a controlled retry notice. |
| P2 | Python accepted UTC hour 24 as an alternate representation. The API now rejects it and accepts canonical hours 00–23. |
| P2 | Refreshing the immediate booking confirmation dropped the receipt. Refresh now opens current owner detail, including cancelled state, without printing again or re-posting the booking. |

No new schema changes or dependencies. The raw test and race output is in ignored `.runtime/phase-24-django.log`. Local testing leaves production capacity unverified. Production gates remain open for privileged MFA and recovery, email delivery, live Google account-security flows, production Google OAuth, HTTPS and trusted origins, trusted proxy configuration, deployment security, production database operations, backup and restore, monitoring and field performance. Additional expenditure was ₹0. [MySQL session timeout reference](https://dev.mysql.com/doc/refman/8.4/en/innodb-parameters.html#sysvar_innodb_lock_wait_timeout) · [Phase 3 approval decisions](PLANS.md#phase-3-approval-decisions)

## Phase 2.3C–D reservation experience · 12 December 2026

TypeScript and the production build passed. All 36 existing browser checks passed in the combined run. The final targeted run passed all nine reservation checks, including date bounds, closed days, conflict refresh, a rate-limit response, same-key retry after reload, owner history, print styling and cancellation cutoff. Fixed initial dialog focus and a contrast dip during theme switching. Tested booking, receipt and history at 320, 360, 390, 768, 1024, 1280, 1440 and 1920 CSS pixels in dark, light and system modes, with keyboard, reduced-motion and sampled Axe checks.

In the local browser, synthetic customers authenticated with Django sessions against isolated MySQL. A signed-out booking preserved its date through sign-in and required explicit confirmation. The booked slot became occupied, owner history and the genuine reference loaded, another customer received 404, and cancellation preserved the record and reopened the slot. The saved Google development configuration remains available. The booking route used the existing API and schema.

Cold Chrome samples of booking measured worst desktop LCP of 0.432 s and CLS of 0.0010. The 390 px profile with 4× CPU slowdown, 75 ms latency and 200 KiB/s download measured worst LCP of 1.948 s and CLS of 0.0019. The updated facility detail on the same mobile profile measured 1.900 s LCP and 0.0146 CLS, within the required targets and above the optional 0.01 CLS stretch target. These are local samples. Production field performance and full accessibility certification remain open.

The reservation UI is ready for the Phase 2.4 concurrency matrix. Production identity safeguards and live Google Security checks remain open. Additional expenditure was ₹0. [Frontend route and API contract](docs/RESERVATION_API.md) · [Phase 2.4 scope](PLANS.md#phase-2-implementation-sequence)

## Phase 2.3A–B reservation backend · 12 December 2026

Verified the isolated MySQL 8.4.9 development, migration and test profiles. Reviewed the additive migration plan and SQL, applied `reservations.0001_initial` to the isolated development database and confirmed model drift checks. No existing tables or records were changed by the migration.

All 53 Django/MySQL tests passed, including 14 reservation tests. Coverage includes identity and catalogue regression, CSRF, owner scope, rate limiting, policy cutoffs, hours and maintenance, partial overlap and adjacency, idempotency and rollback, and conflicting schedule and publication edits. In separate MySQL transactions, two customers contesting one slot produced one confirmation and one occupied conflict. Concurrent matching keys produced one reservation and a replay of its reference. The wider concurrency matrix remains in Phase 2.4.

The local preview served the original schedule feed, reservation-aware availability and all four public sports. Anonymous reservation history returned 401. One Django listener was restarted using the saved configuration, and session bootstrap reported Google configured. Booking writes and cancellation were verified in the isolated test database. Phase 2.3C–D will consume the API. Live Google Security checks, production MFA and email, and the existing release gates remain open. Additional expenditure was ₹0. [Reservation contract and fixtures](docs/RESERVATION_API.md)

## Phase 2.2E facility integration closure · 12 December 2026

The production build, all 39 Django/MySQL tests and all 36 Playwright tests passed. The final checks covered publication and mutation scope, venue/facility/sport relationships, constraints, half-open overlap, local dates and DST, filters, direct routes, history, selection, gallery drag and swipe, error recovery and rapid date changes. Live preview checks matched the stored dated closure, replacement hours and maintenance overlap. Live Chrome also confirmed forward/back selection, all four credited images and their alt text and illustrative labels. MySQL 8.4.9 profiles were verified and the existing listener retained Google configuration.

Fixed a reproduced facility detail crash when the browser could not resolve the venue time zone. The availability panel now reports the issue, sends no schedule request and leaves the detail available. A focused browser regression covers that case. The supported-zone layout and media stayed the same. Reused 2.2C–D local performance evidence and reran the responsive, keyboard, reduced-motion, theme and sampled Axe checks. Facility detail CLS remains above the optional 0.01 stretch target. Field performance and full accessibility certification remain unverified.

Phase 2.2 is locally complete. The schedule feed reports eligibility, while occupancy, reservation confirmation and conflict prevention remain future work. Production release gates and live Google Security checks remain open. [Phase 2.3 entry decisions](PLANS.md#phase-23-reservation-entry-decisions) · [Media register](MEDIA_REGISTER.md#phase-22cd-facility-imagery)

## Phase 2.2C–D facility discovery · 12 December 2026

The production build and all 35 Playwright tests passed. The four added tests cover real published Django/MySQL inventory and dated availability, venue/sport/type filters and search, URL history, synchronized keyboard selection, pointer drag and touch swipe, closed days, error recovery, cancellation and stale-response handling. Chrome checked the four new route types across eight widths in dark and light. Sampled Axe checks passed on discovery and facility detail. Existing public, identity, account and theme tests passed.

Direct facility routes now clear the homepage prerender before first paint and preload only the detail record when applicable. Mobile discovery reserves its introduction during font swaps. Local cold Chrome samples in both themes measured desktop worst discovery/detail LCP of 0.344/0.184 s and CLS of 0.0004/0.0003. Under the existing 390 px, 4× CPU, 75 ms latency and 200 KiB/s profile, worst LCP was 1.596/1.776 s and CLS was 0.0003/0.0146. The sampled Badminton sport detail remained within the targets. The facility route is lazy-loaded at 7.60 kB JavaScript and 3.10 kB CSS gzip. The main bundle increased by 0.24 kB JavaScript gzip. These measurements are local, with facility detail CLS above the 0.01 stretch target.

The preview uses the unchanged backend API and isolated seeded MySQL. Demo facilities use labelled illustrative photos. The schedule explorer displays eligibility only. No field performance, live Google Security workflow, reservation integrity or booking concurrency was verified in this checkpoint. Phase 2.2E awaits approval. Additional expenditure was ₹0. [Media sources](MEDIA_REGISTER.md#phase-22cd-facility-imagery) · [API contract](docs/FACILITY_API.md)

## Phase 2.2A–B facility foundation · 12 December 2026

Confirmed MySQL 8.4.9 development, migration and test profiles before applying `catalogue.0002_facility_schedules`. Reviewed the additive migration plan and SQL. The time-zone validator generated no SQL. Existing sports and identity relationships were preserved, migration drift and Django checks passed, and legacy MySQL80 remained running.

All 39 Django/MySQL tests passed. Eight new tests cover model constraints, scope and visibility, intervals and closures, time-zone/date boundaries including DST, and repeatable local seeding. Existing catalogue and identity regressions passed. The live Vite preview returned the synthetic venue, four facilities, sport filtering, date-based availability and the existing four published sports. Restarted the single Django listener using the saved configuration, and bootstrap still reported Google configured. Prior production authentication gates and operator Google Security checks remain open.

Availability is schedule-only. Reservation occupancy and transactional double-booking protection are future checkpoints. Synthetic facilities have no sourced venue imagery. [API, capacity and scheduling rules](docs/FACILITY_API.md)

## Phases 2.1H–I local identity audit and closure · 12 December 2026

| Area | Verification status |
| --- | --- |
| Password and mailbox flows | Pass locally. MySQL tests cover validation, generic registration and recovery acknowledgements, account and IP throttling, expired and replayed proofs, competing registrations and competing resets. Delivery timing and proxy behavior remain production verification items. |
| Session and authorization | Pass locally. Tests cover CSRF including profile PATCH, session rotation, expiration, revocation, logout, suspended and unverified accounts, protected attributes, scoped venue access, privilege boundaries and the production gate. |
| Google | Pass with fixtures. Locally signed credentials exercise the real verifier with substituted certificates. Tests cover signature and claim checks, nonce expiry and replay, identity and email collisions, explicit linking with fresh proof, unlinking, mailbox-bound password addition, provider failure and concurrent creation/linking. Playwright uses controlled GIS and API fixtures. |
| Browser and integration | Pass locally. All 31 Django/MySQL tests, 31 Playwright tests and the production build passed. Browser coverage includes safe returns, proof scrubbing, provider failure, session expiry, public routes, themes, eight widths, keyboard, reduced motion and sampled accessibility checks. A fresh live local password sign-in, profile load, refresh and logout passed. The migration drift check reported no changes. |

**Medium, fixed locally.** Unexpected authentication view failures could reach Django's debug error response. Identity views and admin login now return generic non-cacheable failures and log only the exception class. **Low, fixed.** The frontend accepted malformed success payloads. It now validates the relevant identity data and provides a recoverable error. Regression tests cover both findings. [Django CSRF reference](https://docs.djangoproject.com/en/dev/ref/csrf/) · [Google credential verification](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)

The prior genuine Google sign-in, refresh, logout and repeat sign-in were operator-reported. This audit did not use a Google account. The new local launcher was verified to refuse an occupied port and restore one password-capable Django listener. The current runtime still lacks the operator's Client ID. Live Google through the current public UI and Security workflows remains a separate operator check. [Launcher and test steps](docs/IDENTITY_ARCHITECTURE.md#operator-setup)

Phase 2.1 is closed for local development. Production authentication remains gated pending the approved HTTPS origin, production Google OAuth, privileged MFA and recovery, trusted proxy setup, production email delivery and deployment security verification. Phase 2.2 awaits approval. Additional expenditure was ₹0.

## Phase 2.1G athlete account · 12 December 2026

The production build and all 30 Playwright tests passed. Dashboard coverage included profile failure and recovery, expired and unauthorized sessions, Google linking and unlinking, mailbox proof scrubbing, password addition, all eight required widths, keyboard navigation, dark/light/system selection, sampled Axe checks and reduced motion. Google browser tests substituted the GIS script and API responses. Existing backend evidence remains applicable to the unchanged Django code.

Live Chrome on `localhost:4175` used the isolated Django/MySQL runtime for password login, profile retrieval and update, reload persistence, sign-out and protected-route redirection. The test removed its disposable account. An old Vite preview rewrote the Host header and caused CSRF rejection. Restarting only Vite with the committed Host-preserving proxy restored valid requests. Django remained on its existing listener.

The live runtime has no inherited Google development client ID. The profile API does not expose password eligibility, so the UI presents password setup for linked accounts and Django decides whether the workflow applies. Live Google linking, unlinking and password addition remain unverified in this checkpoint. Production authentication and the full security audit remain gated. Additional cost was ₹0.

## Phase 2.1E–F authentication experience · 12 December 2026

The operator reported genuine local Google sign-in, refresh persistence, logout and a successful second sign-in with the same account on the Phase 2.1D lab. The operator resolved the earlier HTTP 404 by replacing stale SportSync Django process trees on port 8000. These are operator-reported results. Codex made no independent live Google account sign-in.

Production build and all 27 Playwright tests passed, including the 24 public regressions. Auth tests covered proof fragment scrubbing, no mutation replay on stale CSRF, provider callback fixtures, unsafe return rejection, session navigation, keyboard focus, reduced motion and sampled Axe WCAG A/AA checks. Chrome completed 80 layout checks across five auth routes, eight required widths and both explicit themes. No horizontal overflow or clipped headline was observed. Two local cold login samples at 390 and 1440 px recorded CLS 0.

A separate Chrome run used the real localhost Django API, isolated MySQL and local file email to complete email-first registration, verification, password login, return to catalogue, refresh persistence, logout and password recovery. Only the disposable account and its proofs were removed after testing. API contracts, schema and policies stayed as approved. The current localhost runtime resumed when port 8000 became vacant and has no inherited Google client ID. Google remains available when Django is launched with the operator's configured development environment. The Phase 2.1G account experience, 2.1H security audit and production authentication gates remain open. Additional cost was ₹0.

## Phase 2.1D Google identity · 12 December 2026

Verified MySQL 8.4.9 profiles and reviewed migration SQL. Applied `accounts.0003_google_challenge` only in the isolated development and test profiles. It adds the indexed nonce table. Additional email proof purposes generate no SQL and the user, provider identity and venue schemas are preserved.

All 28 Django/MySQL tests passed. The Google tests used local RSA-signed fixtures and a substituted certificate source with the real `google-auth` verifier. They checked signature, audience, issuer, expiry, authorized party, session/intent binding, replay, expired challenges, CSRF, provider failure, third-party mailbox ownership, identity collisions, suspension, privilege boundaries, linking, unlinking, concurrent enrollment and link conflicts. Production build and all 24 public Playwright tests passed. Chrome localhost smoke checked the popup headers, CSRF rejection, disabled-provider behavior and exclusion of the dev lab from production.

Live Google authentication and Google's browser behavior remain unverified pending the operator's development web client and account. The production gate remains closed pending approved HTTPS origin, privileged MFA/recovery, trusted proxy and mail delivery. The complete account UI remains future scope. Additional cost was ₹0. [Operator setup](docs/IDENTITY_ARCHITECTURE.md#operator-setup)

## Phase 2.1B–C local identity verification · 12 December 2026

Read-only preflight verified isolated MySQL 8.4.9 profiles, confirmed zero users, venues and normalization conflicts in development and test, and confirmed both email unique indexes and the existing collation. Reviewed `migrate --plan` and `sqlmigrate`, then applied `accounts.0002_identity` in development and via the isolated test runner. The migration adds two user fields and four tables with constraints and indexes. The migration drift check passed. No email rewrite, credential output or legacy database access occurred.

The 17 Django tests passed on MySQL, including both public catalogue regressions, duplicate and concurrent registration, concurrent password reset, normalization/collation, CSRF and session rotation, invalid credentials, profile privilege injection, venue isolation, suspended access, proof expiry and replay, limits, delivery failure, operator audit and provider identity constraints. The production frontend build and all 24 public Playwright tests passed. A Chrome smoke check against the Vite production preview confirmed anonymous bootstrap, missing-CSRF rejection, successful same-origin registration, actual local file mail and all four published sports. The test caught Vite's shorthand rewriting the request Host. Explicit Host preservation fixed the browser flow without expanding trusted origins.

Production identity and Django admin access are gated closed until the production origin, approved email delivery and privileged MFA/recovery are ready. Trusted proxy identity and rate-limit handling and durable enumeration-resistant mail dispatch require production verification. Google exchange/linking and account pages remain future work. No new dependencies or costs. [Implemented API](docs/IDENTITY_API.md)

## Phase 2.1A identity readiness · 11 December 2026

Reviewed Django settings, accounts and venue models, applied migration definitions, API routing, React Router and relative fetch clients, and the existing regression scope. Read-only verification confirmed MySQL 8.4.9 runtime, migration and separate test profiles and applied auth, session, accounts and catalogue migrations. The development email column uses `utf8mb4_0900_ai_ci`. The existing MySQL80 service reported Running. No migrations or auth implementation ran. Public verification from 1R.7 still applies to the unchanged application. [Findings and remaining decisions](docs/IDENTITY_ARCHITECTURE.md)

## Phase 1R.7 public verification · 11 December 2026

| Area | Result |
| --- | --- |
| Build and browser regressions | TypeScript, production client and SSR builds and homepage prerender passed. All 24 Chrome Playwright tests passed, including live catalogue search, filters, sorting and URL state, direct detail routes, related links, loading, error, empty and retry states, cinematic playback and its poster fallback, themes and keyboard and reduced-motion paths. Sampled Axe checks passed. Existing dependency module-directive warnings remain. |
| Navigation and assets | The desktop and mobile crawl exercised the homepage, catalogue and all four published details. Twelve unique link targets and 46 image, icon and video URLs passed. Unknown URLs and the two development-only specimen URLs showed the production fallback. |
| Appearance and interactions | Reused 1R.6's 48 Chrome layout checks at the eight required widths in both themes, the unchanged 1R.5 state-layout and contrast evidence, and 1R.4V's authored crop and representation review. The fresh suite reconfirmed keyboard focus, dark/light/System, reduced motion, touch controls, the catalogue edge light and scroll-linked journey. The registered media collection and application source match `a9678bb`. |
| Live integration | The existing isolated MySQL 8.4.9 instance connected on port 33084 with separate runtime, migration and test profiles. Django system checks and two tests passed on the provisioned keepdb test database. The catalogue responded through Django and the production preview. The legacy MySQL80 service remained running. |

Sixteen direct-detail cold loads repeated the 1R.6 Chrome profiles across four sports and both themes. Desktop median/worst LCP was 0.444/0.500 s and CLS was 0.0008/0.0008. Throttled mobile median/worst LCP was 2.126/2.296 s and CLS was 0.0131/0.0227. All samples met the 2.5 s LCP and 0.05 CLS targets. Mobile CLS exceeded the 0.01 stretch target in part of the sample. Mobile LCP headroom remains under monitoring. Unchanged homepage and video performance evidence is recorded in 1R.4V and its media correction.

No blocking defects surfaced. Wider browser engines, physical devices, screen readers, production deployment and field performance remain open. The preview is `http://127.0.0.1:4175/`. New evidence is under the ignored `.runtime/previews/phase-1r7` directory. Additional cost was ₹0. The [Phase 2 sequence](PLANS.md#phase-2-implementation-sequence) awaits approval beginning with identity and role scopes.

## Phase 1R.6 public motion checkpoint · 11 December 2026

The production build and all 24 Playwright tests passed, including pointer tracking, live reduced-motion changes and scroll-linked milestones. Forty-eight Chrome checks covered homepage, catalogue and Football detail across the eight required widths in both themes. The checks found no overflow or navigation overlap, and the card edge light stayed off at touch widths. The existing sampled Axe checks passed.

The edge light uses a transformed three-pixel strip while hovered. Navigation and milestone accents use transforms and leave content in place. The initial JavaScript size was unchanged at the build report's precision. Gzipped CSS added 0.08 kB to the entry and 0.15 kB to the catalogue. Gzipped JavaScript added 0.15 kB to the catalogue and 0.06 kB to the deferred journey chunk. No assets, dependencies or database changes. Additional cost was ₹0.

In 16 direct-detail cold loads using the 1R.5.8 profiles, desktop CLS median/worst was 0.0007/0.0008 and LCP was 0.462/0.536 s. Throttled mobile CLS was 0.0131/0.0227 and LCP was 2.350/2.416 s. The mobile median was 0.430 s above the 1R.5.8 sample and 0.072 s above the larger 1R.5.7 sample. Median image response completion was about 0.60 s in both recent samples. The later paint accompanied a later detail mount. A single sample per sport, theme and profile cannot isolate the cause of the timing difference. Mobile LCP headroom remains a monitoring item. Physical devices, other browser engines, screen readers and field performance remain unverified. Logs and raw measurements are under the ignored `.runtime/previews/phase-1r6` directory.

## Phase 1R.5 final regression and checkpoint · 11 December 2026

The TypeScript, production client and SSR builds and prerender passed. All 22 Playwright tests passed against the production preview, including catalogue query and URL state, detail facts, loading and recovery, keyboard focus, all appearance modes, reduced motion and Arena video. Django system checks and both tests passed. MySQL 8.4.9 verified the isolated development and test profiles. The preview returned four published sports from Django.

The final review reused the 96-case public layout sweep, 112-case state sweep and sampled Axe results. The latest detail samples had worst desktop/mobile CLS of 0.0008/0.0227 and LCP of 0.512/2.196 s. The larger mobile run's 12 ms LCP headroom remains a monitoring item. Physical devices, additional browser engines, screen readers and production field performance remain open.

The final diff check and credential scan passed. No temporary evidence or deployed media changes were included. Build and browser logs are under the ignored `.runtime/previews/phase-1r5-final` directory. Additional cost was ₹0.

## Phase 1R.5.8 loading, failure and empty states · 11 December 2026

The catalogue previously kept stale sport cards visible after the search changed and treated every empty response as a failed search. The detail used a single text loading placeholder, related-sports failures were silent, and unchecked responses could pass invalid values to the view. The request hook retained cancellation and now identifies each query or retry separately, including a return to a previously visited query. The API boundary validates successful payloads and the UI exposes only public messages.

The shared sport state component provides static skeletons, notices and retry controls. The catalogue preserves its form and announces pending or current result counts. Detail loading keeps the 1R.5.7 viewport reservation and the responsive hero proportions. Empty collection, unmatched search, missing detail and empty related sports each have their own recovery or next action. Missing optional equipment continues to omit the equipment section. Retry starts a fresh request, and focus transfers to a stable region when the button disappears. The existing card and detail entrances continue to respect reduced motion.

The TypeScript, production client and SSR build and prerender passed. All 22 Playwright tests passed. Five added tests exercised malformed payload, keyboard retry, unavailable sport, pending search supersession, navigation during a held detail request, related-sports failure and a legitimate empty result. The existing theme test covered the System preference. The state sweep used seven states across eight widths and two themes with reduced motion. Axe sampled those seven states at 1440 and 390 px in both themes. The visual fixture intercepted requests in Chrome and used the unchanged database for ordinary traffic.

All 112 state checks passed without overflow, unexpected console errors or tagged Axe A/AA violations. The final Chrome cold-load sample used the 1R.5.7 desktop and throttled mobile profiles, with one run per profile, theme and sport. All 16 entries measured the detail image as LCP.

| Profile | CLS median / worst | LCP median / worst |
| --- | --- | --- |
| Desktop | 0.0007 / 0.0008 | 0.438 / 0.512 s |
| Throttled mobile | 0.0131 / 0.0227 | 1.920 / 2.196 s |

The smaller 1R.5.8 sample stays within the prior guardrails. The 12 ms mobile LCP headroom from the larger 1R.5.7 run remains a monitoring item for whole-phase verification. Field CWV, physical devices, real assistive technologies and other browser engines remain unverified.

The ignored `.runtime/previews/phase-1r5-8` folder contains the build and Playwright logs, `states.json`, final cold-load measurements in `final.json` and 28 state screenshots. Captures are named by state, theme and width, such as `loading-sports-dark-1440.png`, `sport-temporarily-unavailable-dark-390.png` and `no-matching-sports-light-390.png`. Additional cost was ₹0.

## Phase 1R.5.7 cold-load layout stability · 11 December 2026

Chrome attributed the dominant baseline shift to the footer. On the throttled mobile viewport it first appeared at about 504 px and then moved below the viewport when the sport API resolved. The related-sports request moved the footer farther down after it was off-screen. The desktop baseline reported the detail image as LCP. Every mobile baseline reported the Athletics homepage poster because the production SPA fallback served the prerendered home markup before React mounted the detail route. The detail route uses a client mount. Its reserved image frame kept its dimensions as the image decoded, and the entry animation used transforms. Final mobile traces recorded an approximately 25 px vertical movement on some sports when the font swap added a summary line, with no footer-attributed shift.

The detail main now reserves the first viewport below the responsive header through route and API loading. Direct detail URLs discard the prerendered homepage before it can paint and preload the public API and matching artwork where an editorial image hint exists. The hints are generated from the shared artwork source and sizes. The published API still controls page content and image selection. Each measured detail load requested its detail API once. The footer started at the viewport edge during loading (960 px desktop and 844 px mobile), then remained below it on the published pages.

The Chrome production-preview comparison used 48 fresh contexts per build, with three runs per sport, theme and profile. Desktop used 1440 × 960 at local speed. Mobile used 390 × 844 with fourfold CPU slowdown, 75 ms simulated latency and 200 KiB/s downstream throughput. Each cell shows median / worst. CLS uses the maximum session window. LCP is in seconds.

| Profile and sport | CLS before → after | LCP before → after |
| --- | --- | --- |
| Desktop, all | .0537 / .0627 → .0007 / .0015 | .542 / .768 → .450 / .520 |
| Desktop, Athletics | .0537 / .0627 → .0007 / .0008 | .540 / .768 → .458 / .520 |
| Desktop, Football | .0537 / .0603 → .0008 / .0015 | .550 / .660 → .454 / .460 |
| Desktop, Badminton | .0537 / .0627 → .0007 / .0008 | .548 / .568 → .448 / .464 |
| Desktop, Swimming | .0537 / .0627 → .0008 / .0008 | .536 / .564 → .446 / .452 |
| Mobile, all | .1308 / .1416 → .0131 / .0227 | .882 / .968 → 2.278 / 2.488 |
| Mobile, Athletics | .1308 / .1318 → .0009 / .0009 | .878 / .932 → 2.248 / 2.488 |
| Mobile, Football | .1308 / .1317 → .0227 / .0227 | .862 / .932 → 2.340 / 2.480 |
| Mobile, Badminton | .1406 / .1416 → .0035 / .0035 | .892 / .960 → 2.346 / 2.412 |
| Mobile, Swimming | .1308 / .1318 → .0227 / .0227 | .894 / .968 → 2.232 / 2.460 |

The mobile baseline LCP column refers to the homepage poster. All final LCP entries refer to the detail image. For the same mobile detail image request, response completion fell from 2.332 s median / 2.831 s worst to .609 s / .693 s. Resource timing measures the transfer, while LCP includes rendering. Every final run met .05 CLS and 2.5 s LCP. Mobile Football and Swimming exceeded the .01 CLS stretch target. The slowest mobile LCP had 12 ms of headroom. Production field performance, physical devices, other browser engines and screen readers remain open.

The TypeScript, Vite client and SSR builds and prerender passed with existing Motion bundling notices. The entry JavaScript increased by 304 bytes uncompressed and the entry CSS by 169 bytes. This phase used the existing Chrome, Playwright, Axe, Django API and isolated development persistence at ₹0. The production preview uses port 4175 and the API uses port 8000. No schema or record changes were required.

All 17 Playwright tests passed, including the catalogue focus, detail rail and new delayed-response stability regressions. The 96-case Chrome sweep covered the homepage, catalogue and four detail pages at 320, 360, 390, 768, 1024, 1280, 1440 and 1920 px in both themes. It reported no horizontal overflow, browser errors or crop failures. Separate desktop and mobile checks verified the live loading status, warm reloads and keyboard navigation from the catalogue in both themes with reduced motion. Axe found zero tagged A/AA violations in the sampled loaded and delayed states.

Evidence is in the ignored `.runtime/previews/phase-1r5-7` directory. `before.json` and `final.json` contain raw paint, layout-shift, footer and resource observations. `summary.json` contains the paired comparisons. `verification.json` records the responsive sweep and Axe samples, `navigation.json` records delayed API, warm reload and keyboard navigation results, and `build.log` and `playwright.log` hold command output. The full-page captures use route, theme and width in the filename, for example `football-light-390.png`. The four `loading-*.png` captures show the held API state.

## Phase 1R.5.6 handover and information rail · 11 December 2026

| Checkpoint | Evidence |
| --- | --- |
| Recovery | `main` remained at `c904558`, with six incoming modified frontend files and `frontend/tests/catalogue-focus.spec.ts` untracked. The compact catalogue, metadata cards, image fitting and short detail entrance were already present. The detail contained partial rail markup. The inherited detail images decoded but measured 0 CSS px high at 1440 and 390 px. |
| Media | Football and Badminton retain their existing responsive illustrations. The desktop stage bounds the image ratio, and the mobile frame places the image below the summary. Chrome verified the footballer's head and ball and the Badminton player's head, racket and shuttle in the crop at all eight widths. The labels sit away from the affected subjects. Generated fallback images retain illustrative alt text and the twelve placements remain distinct. |
| Detail and catalogue | The API supplies discipline, setting, format, description and equipment. The separate catalogue request supplies up to three other published sports, prioritizing the current discipline. Compact filters render at 44 px or higher, results begin roughly 451 px from the top at 390 px, and resetting a category query clears the URL and returns focus to search. |
| Browser and local data | The TypeScript, client, SSR and pre-render build passed. All 16 Playwright tests passed, including the inherited keyboard test and the new visible-image and published-rail regression. Axe found no tagged A/AA violations in the sampled public routes. The six routes passed a 96-combination Chrome sweep across 320, 360, 390, 768, 1024, 1280, 1440 and 1920 px in both themes with reduced motion. No horizontal overflow or browser errors were observed. The runtime API returned four published sports and the isolated MySQL 8.4.9 profiles connected. |
| Open | The previous detail cold-load shift remains assigned to 1R.5.7. Historical local detail readings were 0.118 and 0.116 CLS. This checkpoint verifies rendered layout and leaves cold-route remeasurement, wider browser coverage, physical devices and screen readers pending. |

The verified production preview is `http://127.0.0.1:4175/` with the existing Django API on port 8000. From `frontend`, run `npm.cmd run build`, then `npm.cmd exec --offline -- playwright test` with `SPORTSYNC_PREVIEW_URL` set to the preview. The ignored `.runtime/previews/phase-1r5-6` directory contains `verification.json`, inherited-state comparison captures and 24 full-page screenshots. The capture filenames combine the route name, theme and width, such as `badminton-light-390.png`. The six route labels are `home`, `catalogue`, `athletics`, `football`, `badminton` and `swimming`.

## Phase 1R.4V final representation evidence · 11 December 2026

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| Media and representation | PASS | Each Arena scene pairs two different sporting moments, and desktop and mobile playback were inspected for both shots. The collection retains the adaptive Athletics illustration, adds women and men in complementary film roles, and uses twelve distinct still placements across discovery, catalogue and detail. [Source, cut and licence record](MEDIA_REGISTER.md) |
| Playback and data | PASS | All twelve encoded video variants decoded with no audio. Chrome confirmed real playback, poster selection, responsive crops, one active player, coordinated sport changes, manual pause and resume, off-screen pause, reduced motion and the poster fallback. API, catalogue search, filters, sorting, shared search state and details passed the existing tests. |
| Responsive and accessibility | PARTIAL | Chrome checked 320, 360, 390, 768, 1024, 1280, 1440 and 1920 px in both themes and followed the live System preference. No overflow, navigation collisions, console errors or unintended failed requests were observed. Axe found zero tagged A/AA violations in the sampled existing and additional states. Across 125 sampled text rectangles over video and sport-detail stills, the minimum was 7.15:1. Physical-device and screen-reader coverage remain open. |
| Build and persistence | PASS | TypeScript, client and SSR builds, pre-rendering, 14 Playwright tests and two Django tests on the provisioned keepdb test profile passed. The isolated MySQL 8.4.9 profiles connected and MySQL80 reported Running. The scoped changes used existing editorial data. |

### Local transfer and performance

| Measure | Approved 1R.4V | Corrected |
| --- | ---: | ---: |
| Paired simulated mobile median LCP | 844 ms | 752 ms |
| Paired simulated mobile median CLS | 0.002 | 0.002 |
| Local desktop median LCP | 168 ms | 140 ms |
| Local desktop median CLS | 0.011 | 0.011 |
| Four desktop WebMs | 4,790,036 B | 3,909,460 B |
| Four mobile WebMs | 2,020,315 B | 1,785,202 B |
| Main JavaScript, gzip | 123,329 B | 123,884 B |
| Main CSS, gzip | 8,341 B | 8,386 B |

The paired mobile test used three interleaved cold contexts per build with 390 × 844 px, 4× CPU slowdown, 75 ms latency and 200 KiB/s download. Both builds requested zero video before user input. The corrected initial mobile poster transferred 13,352 B and the final opt-in Athletics file transferred 277,235 B of media body. The desktop medians compare with the previous checkpoint under the same local profile. These are local measurements, and the follow-up browser, hardware and field checks still apply.

### Reproduction and evidence

- From `frontend`, run `npm.cmd run build` and `npm.cmd exec --offline -- playwright test` with `SPORTSYNC_PREVIEW_URL=http://127.0.0.1:4175`. Run `tools/local_mysql.py verify` and `tools/local_mysql.py manage test test` through workspace Python. The paired mobile script uses a separate loopback preview of an archived build of `4f12e5c`, served on port 4186.
- `.runtime/previews/phase-1r4v-balance` holds the local film edit, asset probe and browser evidence. `film-comparison-1440.jpg` and `film-comparison-390.jpg` show the four baseline scenes and both shots of the corrected edits. `editorial-placements.jpg` shows the twelve current stills. The same folder holds the final discovery and catalogue captures, sport-detail views, reduced-motion and failure states, and `verification.json`, `contrast.json`, `performance.json` and `paired-mobile.json`.

## Phase 1R.4V evidence · 11 December 2026

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| Production build and repository | PASS | TypeScript, client bundle, SSR bundle and homepage pre-render passed. Rolldown logged existing module-directive warnings in dependency builds. Package manifests and lockfiles were unchanged. |
| Playable footage and fallback | PASS | Chrome decoded real Athletics, Football, Badminton and Swimming film on desktop and mobile. The clips use individual responsive WebM variants, WebP posters and a compact compatible H.264 rendition. The unsupported-VP9 case exercised the real MP4. See [the media register](MEDIA_REGISTER.md). |
| Synchronized published data | PASS | Rapid switching left one current scene and poster, one selected tab and visible panel, the matching metadata, trajectory and real detail link. The old video lost its source and paused on replacement. The catalogue and detail regressions remained green. |
| Playback controls | PASS | Browser tests covered real frame progression, keyboard and touch play and pause, off-screen pause, simulated hidden-tab visibility changes, recovery after simulated autoplay denial, network failure and retry, live reduced-motion changes, and Save-Data behaviour. Fresh mobile and fresh reduced-motion visits used the poster without a video request. |
| Responsive and visual review | PASS | Chrome verified 1920, 1440, 1280, 1024, 768, 390, 360 and 320 px across dark and light, plus live System theme changes. Checked captions and controls, photography, mobile crops, keyboard focus, target heights, image loading and the full-page composition. The scan found no horizontal overflow, headline or header overlap, console errors or failed requests during the normal playback sweep. |
| Accessibility | PARTIAL | Axe reported zero tagged A/AA violations in the three existing public checks and the 10 additional normal-motion page states. The new control has equal visible and accessible labels. Pixel sampling beneath 96 headline, eyebrow and intro placements in 16 bright and dark video frames at 1440 and 390 px yielded a minimum of 11.22:1. Wider assistive-technology, browser and device verification remains open. |
| Django and persistence | PASS | Django returned all four published sports through the existing API. Isolated MySQL 8.4.9 runtime, migration and test profiles connected. The two Django tests passed on the existing keepdb test profile. MySQL80 reported Running. |

### Local performance comparison

| Measure | 1R.4 | 1R.4V |
| --- | ---: | ---: |
| Desktop median LCP | 124 ms | 168 ms |
| Desktop median CLS | 0.008 | 0.011 |
| Simulated mobile median LCP | 720 ms | 720 ms |
| Simulated mobile median CLS | 0.001 | 0.002 |
| Main JavaScript, gzip | 122,078 B | 123,329 B |
| Main CSS, gzip | 7,905 B | 8,341 B |
| Deferred journey JavaScript, gzip | 44,222 B | 44,296 B |

The comparison uses three new Chrome contexts per profile, 1440 × 960 on desktop and 390 × 844 with 4× CPU slowdown, 75 ms added network latency and 200 KiB/s throughput for mobile. The initial poster was the LCP element. The desktop auto request fetched only `athletics-desktop.webm` (782,609 B of media body), after the poster painted in the three runs. The mobile page requested zero video bytes before interaction. One constrained mobile tap started playback after 508 ms and fetched 332,014 B of video body. These are local loopback measurements. Field Core Web Vitals, battery impact and actual mobile Safari behaviour remain unmeasured.

### Open findings

Catalogue mobile spacing, card hierarchy, Football detail art direction and the cold detail layout shift remain assigned to Phase 1R.5. The detail-generation baseline from Phase 1R.4 was 0.116 CLS. The homepage itself uses diverse documentary footage and separate illustrative adaptive training artwork. Wider browser, real-device and assistive-technology testing remain release checks.

### Reproduction and evidence

- Run `npm.cmd run build` from `frontend` and run `npm.cmd exec --offline -- playwright test` with `SPORTSYNC_PREVIEW_URL=http://127.0.0.1:4175`. Run `tools/local_mysql.py verify` and `tools/local_mysql.py manage test test` through the workspace Python environment. Verify Git changes with `git diff --check`.
- The ignored `.runtime/previews/phase-1r4v` directory holds `verify.mjs`, `performance.mjs`, `contrast.py`, `record.mjs`, the corresponding JSON reports, the edit and download logs and the image-generation prompt. Browser scripts run from `frontend`. The Python pixel audit runs from the workspace root.
- The same directory holds `home-{dark,light}-{1440,390}.png` and matching full-page views, `home-full-dark-768.png`, `scene-{athletics,football,badminton,swimming}-{1440,390}.png`, `poster-fallback-1440.png`, `reduced-motion-390.png` and the 13.5-second `velocity-in-motion-demo.mp4`. The local recording shows initial autoplay, scene changes, pause and resume, the discovery section and the journey.

## Phase 1R.4 evidence · 11 December 2026

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| Production build | PASS | TypeScript, Vite production and SSR bundles, and homepage pre-rendering completed successfully. Rolldown reported module-directive warnings from existing React Router and Motion dependencies. |
| Synchronized Arena | PASS | At the next animation frame after each of six rapid selections, one tab was selected and controlled the one visible panel. The selected record's name, summary, metadata, photo, SVG and sole panel link agreed with the live API. Tests also covered held initial data, keyboard arrows and wrapping, Home, End, Tab focus, touch, reduced motion and theme switching during the interaction. |
| Public regression and data | PASS | 10 Playwright tests passed. The preview read the four published sports from Django. Catalogue search, discipline filtering, sorting, shared query strings and sport details passed. The isolated MySQL verifier confirmed version 8.4.9 and the existing profiles. Two Django tests passed with the provisioned test profile and keepdb. MySQL80 reported Running. |
| Responsive composition and images | PASS | Chrome verified 1920, 1440, 1280, 1024, 768, 390, 360 and 320 px in both themes and followed live changes to the System preference at each width. The sweep found no horizontal overflow, header collisions, hero title collisions, page exceptions, console errors or failed HTTP responses. All four Arena images decoded in each combination. The hero tabs measured about 45 CSS px high. |
| Visual inspection | PASS | Desktop, tablet and mobile captures show the original imagery with separate focal points. The revised lower scrim keeps Football's ball and movement easier to see while preserving a readable opaque Arena label. Discovery thumbnails have independent framing. The primary visual request is eager and high priority, with the mobile WebP variant. Below-fold photography uses native lazy loading. |
| Accessibility and motion | PARTIAL | Axe reported zero tagged A/AA violations on the three sampled public routes and in 16 additional Arena sport, width and theme combinations. The 192 computed homepage text pairs had a minimum of 5.00:1, covering text on solid surfaces and the hero gradient endpoints. They include the immediate theme-change state. Browser checks confirmed ticker control and off-screen pause, the journey lane at two scroll positions, static reduced-motion paths and no GSAP request on a fresh reduced-motion visit. Real screen readers, forced colours, additional browsers and physical devices remain separate checks. |
| Local performance | PASS | Medians below use three cold Chrome contexts per profile and the 1R.3 method. The hero Athletics image remained the LCP element. Local measurements describe the preview. Field Core Web Vitals and representative field INP remain unverified. |

### Local homepage performance

| Measure | 1R.3 | 1R.4 |
| --- | ---: | ---: |
| Desktop median LCP | 124 ms | 124 ms |
| Desktop median CLS | 0.014 | 0.008 |
| Simulated mobile median LCP | 700 ms | 720 ms |
| Simulated mobile median CLS | 0.003 | 0.001 |
| Main JavaScript, gzip | 122,452 B | 122,078 B |
| Main CSS, gzip | 6,836 B | 7,905 B |
| Deferred track JavaScript, gzip | 44,934 B | 44,222 B |
| Homepage font resources | 116,944 B | 131,848 B |

The mobile profile is 390 × 844 px with 4× CPU slowdown, 75 ms added latency and 200 KiB/s throughput. The desktop profile is 1440 × 960 px. The additional font transfer is the existing 14,904-byte IBM Plex Mono face used by the new metadata. The first selected photo on the mobile profile was `athletics-small.webp`. [Core Web Vitals thresholds](https://web.dev/articles/vitals)

### Open findings

Phase 1R.5 retains catalogue mobile spacing, catalogue card hierarchy, sport-detail photography framing and the detail loading shift. The 1R.3 Football detail CLS was 0.118, and the new check reproduced 0.116 with the footer movement. Cross-browser, physical-device, assistive-technology and field performance verification remain wider-release work. The project has no standalone lint script.

### Reproduction and artifacts

- From `frontend`, run `npm.cmd run build` and `npm.cmd exec --offline -- playwright test` with `SPORTSYNC_PREVIEW_URL` pointing to `http://127.0.0.1:4175`. From the repository root, run `tools/local_mysql.py verify` followed by `tools/local_mysql.py manage test test` with the existing virtual environment. The helper confines the Django tests to the provisioned test database.
- From `frontend`, run `node ../.runtime/previews/phase-1r4/performance.mjs` and `node ../.runtime/previews/phase-1r4/arena-audit.mjs` for the same local browser evidence. The ignored evidence directory holds scripts, `performance.json` and `verification.json`. To reproduce selection manually, open the homepage, use the four Arena tabs in quick succession, use arrows and Home or End while focused on the tabs, and switch theme before opening the displayed detail link. Scroll down to activate the journey and compare with reduced motion enabled.
- The ignored evidence includes `home-{dark,light}-{1440,390}.png`, `home-full-{dark,light}-{1440,390}.png`, `home-full-dark-768.png`, `arena-{athletics,football,badminton,swimming}-{1440,390}.png` and `home-reduced-football-390.png`. Desktop and mobile Football baseline captures support the crop comparison.

## Phase 1R.3 evidence · 11 December 2026

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| Logo geometry, variants and naming | PASS | Browser crops in both themes showed the same two-lane S at 16, 24, 32, 48 and 64 px. The favicon is the sole authored SVG, the header and footer mask that asset, and the 180 px touch icon is rendered from it. The tested home links expose one name each and hide their art from assistive technology. |
| Typography and responsive fit | PASS | Chrome checked 64 combinations across the homepage, catalogue, Football detail and development specimen at 320, 360, 390, 768, 1024, 1280, 1440 and 1920 px in dark and light. No horizontal overflow, header or footer overlap, clipped sampled text or page console errors remained. Card title type now fits its available column, and the specimen timer fits its panel. |
| Font loading and licensing | PASS | Browser font-state and resource entries confirmed Inter Variable at 100–900 and the existing Barlow Condensed faces. The home and catalogue requested only the existing four Latin WOFF2 font files. Football detail and the specimen loaded the additional IBM Plex Mono 500 Latin WOFF2. All three type families have OFL notices in frontend/public/licenses. |
| Local layout stability and performance | PARTIAL | Holding font requests at 320 px left the logo width at 121.59 px and navigation at x143.19 before and after the swap, with no overlap. Three homepage samples per profile gave desktop median LCP 124 ms and CLS 0.014, and simulated mobile median LCP 700 ms and CLS 0.003. The 1R.2 baselines were 124 ms and 0.013 on desktop, and 604 ms and 0.006 on mobile. Homepage fonts totalled 116,944 bytes, and the cold detail loaded 14,904 additional bytes for the mono face. Cold detail CLS was 0.118, with 0.116 attributed to the footer moving as loading resolved before Plex Mono finished loading. |
| Functional and photographic contrast | PASS | All 98 computed pairs and 112 photo-text samples passed in the final browser sweep. The worst sampled normal photo text was 5.88:1 and the worst large photo text was 5.29:1. |
| Build, browser tests and motion | PASS | TypeScript and the Vite production build passed, including pre-rendering. All six Playwright tests passed. The production route hides the development specimen. The opt-in mark reveal ran in no-preference mode and had no animation in reduced-motion mode. |
| Automated accessibility | PASS | Axe reported zero tagged A/AA violations in sampled public routes and in the specimen in both themes. Existing keyboard and first-paint theme tests passed. These checks describe the sampled Chrome states. |
| Database and API scope | PASS | Read-only verification connected the existing profiles to isolated MySQL 8.4.9. Django returned Athletics, Badminton, Football and Swimming. MySQL80 remained running and this milestone left database files and schemas untouched. |
| Broader accessibility and deployment | NOT VERIFIED | Real screen readers, platform-native favicon and icon placement, additional browsers, and live production field performance were outside the local verification sweep. |

### Open issues

At this checkpoint the hero panel labelling race remained open. It was resolved in 1R.4. The Football detail photo crop, mobile catalogue heading and filter spacing, sport-card information hierarchy, and cold detail loading-to-footer shift remain assigned to 1R.5.

### Reproduction and artifacts

- Font audit: npm view @fontsource/ibm-plex-mono and npm pack @fontsource/ibm-plex-mono@5.3.2 --ignore-scripts, followed by extracting only the selected Latin WOFF2 and its OFL notice. Package manifests and lockfiles remain unchanged.
- From frontend: node scripts/render-brand-icon.mjs, npm run build, and npm exec --offline -- playwright test with SPORTSYNC_PREVIEW_URL set to http://127.0.0.1:4175. The existing build includes tsc --noEmit.
- Local browser evidence: node ../.runtime/previews/phase-1r3/brand-audit.mjs, node ../.runtime/previews/phase-1r3/verify.mjs, node ../.runtime/previews/phase-1r3/performance.mjs and the Python photo-contrast.py helper. The mobile performance profile used 4× CPU slowdown, 75 ms added network latency and 200 KiB/s download. The evidence directory contains dark and light review sheets, 1440 and 390 px specimen screenshots, the five mark sizes, and JSON layouts and measurements. These artifacts are Git-ignored.
- Data verification: tools/local_mysql.py verify, Get-Service MySQL80 and a read-only HTTP request over loopback to the public catalogue route.

## Phase 1R.2 evidence · 11 December 2026

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| Production and TypeScript build | PASS | npm run build passed TypeScript checking, client and SSR bundling, and homepage pre-rendering. No separate lint script is configured. git diff --check passed. |
| Theme and public regressions | PASS | Five Playwright tests passed against the production build. The new test blocked the React entry while checking the saved System preference, root background, browser chrome and pre-rendered selector. System mode followed a live OS change and an explicit preference persisted after reload. The first-paint test also passed in development. Existing keyboard, reduced-motion, motion toggle and catalogue query tests passed. |
| Browser and screenshots | PASS | Chrome checked home, catalogue and Football detail in dark and light at 1920, 1440, 1280, 1024, 768, 390, 360 and 320 px. All 48 combinations had the correct theme, no horizontal overflow and no uncaught browser or console errors. A touch-emulated tap also opened the chosen sport detail. All three page types have 1440 and 390 px captures in both themes. |
| Functional contrast | PASS | All 98 sampled computed pairs passed their applicable minimums, including actual default, hover, pressed, disabled, selected and keyboard focus states and theme-specific reserved roles. |
| Photographic contrast | PASS | Composited backing pixels were sampled across 112 text regions on 18 underlays. The set covered all four current hero selections, all four sport detail heroes and catalogue photo cards at 1440 and 390 px. The minimum was 5.88:1 for normal text and 5.27:1 for large text. Both interface themes use the same cinematic foregrounds and scrims. |
| Overall WCAG 2.2 AA | PARTIAL | Automated axe checks returned no tagged A/AA violations in the sampled pages in either theme. Manual contrast covered the rendered local states above. Native dropdown popup and tooltip painting are controlled by the operating system. Assistive-technology, native popup, forced-colour and cross-browser coverage still require wider verification. |
| Persistence and scope | PASS | The read-only MySQL verifier connected the existing runtime, migration and test profiles to isolated MySQL 8.4.9. The production-preview catalogue API returned the same four published sports. MySQL80 remained running. Frontend styling, theme boot and tests were the application scope. |
| Local performance comparison | PASS | Three Chromium samples per profile using the 1R.1 procedure. Desktop median LCP held at 124 ms and CLS changed from 0.026 to 0.013. Simulated mobile median LCP changed from 596 to 604 ms and CLS held at 0.006. Mobile still selected athletics-small.webp. The gzip main JS grew from 122,372 to 122,427 bytes and the track chunk from 44,930 to 44,935 bytes. |
| Field performance or production certification | NOT VERIFIED | These measurements describe the local production build and simulated mobile profile. |

### Representative rendered contrast

| Surface or state | Dark | Light |
| --- | ---: | ---: |
| Primary button text, default | 5.11:1 | 6.70:1 |
| Primary button text, hover | 6.86:1 | 8.72:1 |
| Primary button text, pressed | 5.76:1 | 10.36:1 |
| Secondary button text, default | 16.55:1 | 17.85:1 |
| Disabled button text | 5.54:1 | 5.14:1 |
| Search placeholder | 7.02:1 | 5.55:1 |
| Filter border against its panel | 4.06:1 | 4.11:1 |
| Input focus ring against its panel | 10.34:1 | 5.79:1 |
| Selected lab step text | 8.01:1 | 8.39:1 |
| Photo focus outline against its backing ring | 13.11:1 | 13.11:1 |

Photo measurements use the brightest or otherwise lowest-contrast composited background pixel within each text rectangle. Computed colour and state checks use WCAG relative luminance without rounding before threshold comparison. Native inactive controls do not require the same WCAG threshold, but the disabled buttons were checked voluntarily for legibility. [Text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) · [Non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)

### Visual comparison and open findings

Compared the new captures to 1R.1 at the same representative widths. Velocity Blue is visible in the navigation, actions, lanes and cards. The narrower cyan emphasis, restrained ticker surface and separate filter boundaries reduce the reliance on one saturated accent. The sampled headline and card text remain legible on the composited artwork. The logo silhouette and display hierarchy are unchanged at this checkpoint.

At this checkpoint the P2 hero panel labelling race remained open. It was resolved in 1R.4. The Football detail crop, mobile catalogue spacing and card information hierarchy stay with 1R.5. The 1R.1 findings below retain the original severity and context.

### Reproduction and artifacts

- From frontend, run npm run build and run npm exec --offline -- playwright test with SPORTSYNC_PREVIEW_URL pointing to the local production preview. npm run lists the existing scripts.
- From frontend, node ../.runtime/previews/phase-1r2/verify.mjs records the browser sweep, screenshots and computed contrast. The existing Python virtual environment runs .runtime/previews/phase-1r2/photo-contrast.py against the composited underlays.
- The ignored .runtime/previews/phase-1r2 directory contains browser-verification.json, photo-contrast.json, performance.json and the desktop and mobile captures. The evidence does not enter Git.
- tools/local_mysql.py verify, Get-Service MySQL80 and an HTTP catalogue GET were read-only. ripgrep found no legacy branding in active presentation sources. The only standalone palette literals outside tokens.css are the approved favicon and first-paint metadata values.

## Phase 1R.1 evidence · 11 December 2026

The scope is the existing public application and the safety of its local environment. PASS requires evidence from the stated check. PARTIAL indicates incomplete coverage or a known limitation. NOT APPLICABLE marks checks outside this subphase. NOT VERIFIED marks claims without fresh evidence.

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| Existing application and source | PASS | Git and ripgrep inventory confirmed the documented React routes, theme implementation, catalogue client, Django backend and browser tests. The initial workspace Git branch had no commits when inspected. |
| Local runtime and MySQL connection | PASS | Node 24.22.3, Python 3.15.2, Django 6.1.4 and mysqlclient 2.3.2 reported locally. The helper's verify command connected all three profiles to MySQL 8.4.9 on 127.0.0.1:33084. MySQL80 was running on its existing service. |
| Local credentials and database access | PASS | Read-only SHOW GRANTS confirmed the runtime profile has only SELECT, INSERT, UPDATE and DELETE on sportsync4_dev. The migration profile's DDL is scoped to that schema, and the test profile is confined to sportsync4_test. Git confirmed the connection file and Django secret are ignored. |
| Public catalogue persistence | PASS | The production preview's HTTP API returned four published disciplines and the Football detail. The browser search, discipline filter, sorting, shareable query and detail regression passed. |
| Dark and light responsive structure | PASS | 48 Chrome page/width/theme captures or geometry checks across home, catalogue and Football detail. Tested 1920, 1440, 1280, 1024, 768, 390, 360 and 320 px in both themes. No page or main-region horizontal overflow and no page errors were observed. |
| Visual quality at current palette | PARTIAL | Desktop and mobile exports were inspected. Readability and routes are usable. Composition, crop and layout opportunities are recorded below. |
| Theme and accessibility baseline | PARTIAL | The browser suite passed theme choice, reload, system preference, keyboard hero control and reduced motion. A touch-emulated tap selected Swimming. Axe reported no tagged WCAG A/AA violations in the sampled routes and dark/light modes. The normal-motion state defect below and manual photo contrast checks remain open. |
| TypeScript and browser suite | PASS | npm exec --offline -- tsc --noEmit passed. npm exec --offline -- playwright test returned 4 passed against the existing Vite production preview. |
| Fresh production build and Django test execution | NOT VERIFIED | This documentation-only audit exercised the existing built bundle and read-only Django and MySQL paths. The previous milestone's build and Django results are in PROGRESS.md. No installation, migration or test-schema write was needed for this audit. |
| Local homepage measurement | PASS | Three Chromium samples per profile. Desktop median LCP 124 ms and CLS 0.026. Simulated mobile median LCP 596 ms and CLS 0.006, with 4× CPU slowdown, 75 ms added latency and 200 KiB/s download. The mobile route chose athletics-small.webp. The compressed main JS was about 120 KiB and the deferred track chunk about 44 KiB. |
| Production security controls and field performance | NOT VERIFIED | No deployment review, real-device coverage beyond Chrome emulation, field Core Web Vitals, or assistive-technology audit was performed. The findings apply to the local build. |
| Velocity Blue implementation | NOT APPLICABLE | This subphase establishes the baseline and acceptance criteria. Rendered Velocity Blue, theme-state contrast and photo composites will require browser verification after implementation. |

## Visual assessment and findings

| Priority | Area | Observation and follow-up |
| --- | --- | --- |
| P2 Medium | Brand and token coverage | The old identity is rendered by shared CSS plus literal scrims, ticker styling, logo accents, favicon and browser metadata. Dark and light both work, but the fixed promotional film carries the old colours into either theme. Consolidate these inputs in 1R.2. |
| P2 Medium | Hero state during motion | With motion enabled, clicking Football produced aria-selected on Football while the mounted tab panel was still labelled by Athletics. The exit-before-enter sequence made that observable. Phase 1R.4 addressed it with stable panel IDs, simultaneous selection and content updates, and decorative-only animation. |
| P2 Medium | Photography and mobile hierarchy | The homepage has a strong left-copy and right-athlete composition at desktop. On the 390 px hero, the sprinter is pushed to the right frame edge and occupies a less legible action crop. The broad Football detail hero cuts off the player's head at desktop while the same player reads better on mobile. Audit specific focal points for hero, card and detail contexts in 1R.4 and 1R.5. |
| P2 Medium | Functional contrast | The existing high-contrast headline and basic themed surfaces remain an asset. The approved Electric Blue and Titanium White pairing is only 3.59:1, and the decorative borders are below 1.4:1 on their reference surfaces. Use separate interactive and decorative roles. Verify colour over photography manually after the migration. |
| P3 Low | Logo, navigation and typography | The original running-lane motif is identifiable at desktop. The duplicated header and favicon paths need coordinated small-size refinement. Barlow Condensed gives the hero and titles athletic character, but the mobile catalogue display scale and generous top spacing make results slow to enter the first viewport. Active navigation depends largely on colour, and The track link is hidden on small screens. |
| P3 Low | Cards, filters and detail | Crop and image quality give the catalogue character, but all cards use the same right-biased focal point and show only category and title. The filter bar is comprehensible in both themes. At narrow widths the first result competes for space with headings and form controls. Add one meaningful setting or format line and bring the detail facts closer to the page summary. |
| P3 Low | Motion and performance | Existing photo crossfades, card reflow, lazy ScrollTrigger and ticker controls provide a suitable base. The solid ticker visually dominates the transition into the catalogue. Keep motion in the existing stack first, track transfer size and image selection, and compare layout shifts after refinement. |

P0 Critical and P1 High findings were not identified in this inspection. Production authentication, payment and portal work are future checks.

## Reproduction and artifacts

- Workspace inventory: git status --short --branch, git log, git check-ignore and rg on documentation, tokens and presentation sources.
- Environment and persistence: node --version, the existing virtual environment's Python, Django and pip metadata, Get-Service MySQL80, tools/local_mysql.py verify, read-only SHOW GRANTS, and HTTP GETs for /api/v1/sports/ and /api/v1/sports/football/.
- Frontend: npm exec --offline -- tsc --noEmit and npm exec --offline -- playwright test from frontend with SPORTSYNC_PREVIEW_URL set to http://127.0.0.1:4175.
- Chrome artifacts: .runtime/previews/phase-1r1 contains dark and light route screenshots, review-dark.jpg, review-light.jpg, browser-matrix.json, browser-matrix-light.json and performance.json. The evidence directory is deliberately ignored. Screenshots use reduced motion for reproducibility. The moving-tab issue was reproduced in a separate normal-motion run.
- Local performance evidence is a baseline for comparison. After the design changes, repeat comparable profiles, confirm no material increase in initial JS or hero transfer, and test a physical mobile device and additional browsers when available.

## Phase 12.5.8B.1

Production authentication activates explicitly and remains off by default. The controlled bootstrap and ingress policy passed local regression verification. The public-release audit remains open for Gitleaks candidate review, media redistribution and notices, and hosted verification. [Phase report and validation results](docs/PHASE_12_5_8B_1_PRODUCTION_AUTH.md)


## Phase 12.5.8B.2

Workflow and demonstration activation remain closed by default. Eight Gitleaks matches were traced to synthetic fixtures, with no history edits or suppressions. Media redistribution and hosted ingress remain release gates. [Phase report](docs/PHASE_12_5_8B_2_PRODUCTION_WORKFLOWS.md)


## Phase 12.5.8C

Confirmed eight synthetic scanner findings. Publication and deployment remain gated on media clearance, trusted ingress and remote MySQL TLS verification. [Deployment report](docs/PHASE_12_5_8C_FINAL_DEPLOYMENT.md)
