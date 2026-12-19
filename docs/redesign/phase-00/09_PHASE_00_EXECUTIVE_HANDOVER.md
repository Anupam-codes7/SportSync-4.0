# Phase 00 · Executive handover

**14 December 2026 · SportSync 4.0 · Discovery and planning**

SportSync already connects sports and facility discovery, venue-scoped reservations, membership with an Athlete Pass, coaching and session enrolment, attendance, equipment, events, private progress, sales and verified offline finance, and scoped business reporting. The project starts with one operator and models venue scope. The source and the historical local audits establish these capabilities. This audit independently reproduced the current public runtime failure and assessed the rendered homepage and select public shells.

## Start with the runtime routing failure

Vite on 127.0.0.1:5173 forwards /api to 127.0.0.1:8000. Direct and proxied sport catalogue GETs both returned HTTP 200 JSON containing success, message and data with nested resource/count/records. The current Django view and strict React client expect root sports and categories. The featured request expects at most four items from Django, while the observed service returned ten records for both queries. The retry button repeats the request and receives the same shape. The mismatch also affects facilities and equipment, and auth/session, plans, coaches/programmes, and events returned 404. Equipment then threw in its catalogue render and blanked the page. [Project intelligence and incident](01_PROJECT_INTELLIGENCE.md) · [UX evidence](03_UI_UX_AUDIT.md)

Confirm the expected listener and isolated runtime/test profiles in the next approved checkpoint. Port 33084 was not observed listening. Process provenance was not established from the sandbox; the cause is an incompatible responding service, with identity still open. Avoid modifying either catalogue contract merely to accept this envelope. Successful authenticated journeys, full public data states, live tab/film switching, role enforcement in this run and real production service readiness are still unverified.

## Existing architecture and user value

- React 19, TypeScript, Vite, React Router and local styles. [App.tsx](../../../frontend/src/App.tsx) defines routing and shared chrome, session context lives in [Session.tsx](../../../frontend/src/identity/Session.tsx). [Django URLs](../../../backend/config/urls.py) join domain code that uses MySQL models/services and protected scopes. Keep booked state, financial state and role logic in those systems.
- Supported personas include visitor, verified athlete/customer, coach, reception, sales, venue admin and privileged platform operator. A customer can discover, reserve, train, show an eligible membership pass and see finalized activity. Coaches and desk staff manage authorized schedules/rosters/check-ins. Operators oversee capacity, service delivery, verified commerce and scoped reports. [Product capability and journeys](02_PRODUCT_CAPABILITY_MATRIX.md)
- The current homepage order is **Arena → SportsCollection → SportTicker → featured Discovery → ClubGuide and pass banner → TrackStory → HomeMemberships → finish → footer**. [Home](../../../frontend/src/pages/Home.tsx) composes it, and [home.css](../../../frontend/src/pages/home.css), [experience.css](../../../frontend/src/styles/experience.css) and [base.css](../../../frontend/src/styles/base.css) control the key layouts. Hash routes include #track, #home-sports and #home-memberships.
- Preserve the approved Velocity Blue and Cyan tone, forward S lane symbol, Barlow Condensed editorial type with Inter UI, self-hosted imagery, strong hero headline and browse/book actions. Current motion uses Motion for Arena trajectories, opt-in GSAP ScrollTrigger on TrackStory, CSS for ticker/reveals, and [PublicMotion](../../../frontend/src/components/PublicMotion.tsx) for the cursor/spotlight. Preserve one motion system per responsibility and meaningful static equivalents. [Brand audit](04_DESIGN_SYSTEM_AND_BRAND_AUDIT.md) · [Motion inventory](05_COMPONENT_AND_MOTION_INVENTORY.md)

## Design and evidence

Chrome found 2–3 rows of navigation links at all requested widths, separate from extra mobile brand/tools chrome. Header height reached 152 px at 768. The light catalogue heading visibly intrudes into its supporting line. At 320, sports links wrap unevenly and the portrait CTA crosses brighter imagery. The sticky header covers the focused #track section top. Current featured content expands blank spacing when API data fails. Several image-shaped guide cards look alike and the homepage seldom shows what happens after clicking into booking, progress or venue operations.

Use **Connected Sports Ecosystem**, with cinematic athletic editorial at entry and truthful workflow demonstrations below it. Proposed order is Arena, one sports discovery section, Booking, Train and Track (incl. events/equipment), Membership and Pass, Venue Operations, Finish and Footer. Use existing Arena, SportCard, TrackStory, MembershipPreview and Brand. Consider a read-only ProductPreview and simplified ecosystem links after the functional checkpoint. Future assets include original layered transparent athletes, art-directed poster variants, distinct coaching/community and venue imagery, and authorized, labelled preview frames. [Assets](06_VISUAL_ASSET_INVENTORY.md) · [Creative plan](07_CREATIVE_DIRECTION_AND_HOMEPAGE_PLAN.md)

First restore the functional baseline. Then approve brand/type, navigation, Arena, shared motion, homepage narrative, product/operations demonstrations, public routes, authenticated UX, accessibility and regression as incremental checkpoints. Phase 5 remains separate. Open decisions include correct service ownership, whether an approved isolated database session is available, public operator messaging and which licensed media or specimen records may be published. [Risks and checkpoints](08_TECHNICAL_RISKS_AND_IMPLEMENTATION_ROADMAP.md)

## Commands and verification

| Run | Result |
| --- | --- |
| git rev-parse --show-toplevel, git status --short --branch, git log -6 --oneline, git diff --stat, git diff --no-ext-diff --binary piped to git hash-object --stdin | Verified root, branch, HEAD and existing ten-file diff. Final comparison confirms application diff preserved. |
| rg --files and targeted rg -n / Get-Content reads | Inspected real route and source files, manifests and local docs. Source links in reports identify affected modules and contracts. |
| node --version, npm.cmd --version, npm.cmd --prefix frontend ls --depth=0, .venv/Scripts/python.exe --version and Python package metadata imports with -B | Matched installed technologies to the repo. No additions or upgrades. |
| netstat -ano, then scoped Get-CimInstance Win32_Process | Confirmed 5173 and 8000 listeners; no 33084 listener in the captured result. Windows denied the filtered process query, so service project identity remains unverified. |
| GET probes via Node fetch, then Playwright Chrome DOM/layout, keyboard, error and axe probes | Direct/proxy envelope and retry confirmed. Eight widths, two theme scans, visible 1920/320 hero evidence and light title crop. No document overflow. Axe reported zero violations in the rendered home states with contrast/ARIA incomplete. Equipment error reproduced a second time. |
| npm.cmd run build in frontend, then Node zlib for emitted chunks | Typecheck, Vite build, SSR and homepage prerender succeeded. Motion directive warnings recorded. |
| Playwright public.spec.ts with grep “homepage fits a 320px viewport” and base URL localhost 5173 | One failure. The Athletics tab was absent because upstream catalogue validation failed; test stopped before its width assertion. The independent Chrome probe measured zero overflow at 320. |
| Node file-header inspection, local link-target checks, git diff --check and git check-ignore | Measured file sizes and still dimensions. Film resolutions carried from the media register. Report link targets resolved, tracked patches passed the whitespace check and temporary output was confirmed ignored. |

Database-backed or state-changing suites were not run. No services were started, stopped or reconfigured. Local diagnostics were limited to ignored build and browser evidence. Additional cost ₹0. The working tree remains on main at c1d56bc. The ten pre-existing frontend modifications are preserved; new tracked-scope work consists of these nine untracked reports and documentation entries in the three project registers. No commit was made.

## Report locations

All reports are under `docs/redesign/phase-00/`.

1. [01_PROJECT_INTELLIGENCE.md](01_PROJECT_INTELLIGENCE.md)
2. [02_PRODUCT_CAPABILITY_MATRIX.md](02_PRODUCT_CAPABILITY_MATRIX.md)
3. [03_UI_UX_AUDIT.md](03_UI_UX_AUDIT.md)
4. [04_DESIGN_SYSTEM_AND_BRAND_AUDIT.md](04_DESIGN_SYSTEM_AND_BRAND_AUDIT.md)
5. [05_COMPONENT_AND_MOTION_INVENTORY.md](05_COMPONENT_AND_MOTION_INVENTORY.md)
6. [06_VISUAL_ASSET_INVENTORY.md](06_VISUAL_ASSET_INVENTORY.md)
7. [07_CREATIVE_DIRECTION_AND_HOMEPAGE_PLAN.md](07_CREATIVE_DIRECTION_AND_HOMEPAGE_PLAN.md)
8. [08_TECHNICAL_RISKS_AND_IMPLEMENTATION_ROADMAP.md](08_TECHNICAL_RISKS_AND_IMPLEMENTATION_ROADMAP.md)
9. [09_PHASE_00_EXECUTIVE_HANDOVER.md](09_PHASE_00_EXECUTIVE_HANDOVER.md)

Phase 00 ends here. Phase 01 awaits explicit approval.
