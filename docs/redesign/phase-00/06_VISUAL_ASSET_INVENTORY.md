# Phase 00 · Visual assets

Current production assets are self-hosted under frontend/public. Inventory below covers the public images, films, branded SVG, icon and bundled standalone type asset. Byte sizes and still dimensions are file-header observations. Film resolutions come from the [media register](../../../MEDIA_REGISTER.md#phase-1r4v--final-representation-correction). Inline and CSS graphics are tracked by source below. No new media was sourced or generated.

## Placement and provenance

| Asset family and coverage | Focal point, usage and disposition |
| --- | --- |
| Velocity athletics, football, badminton, swimming posters and their WebM/MP4 families | **KEEP / REFINE.** From the register, women at the athletics start and a male runner, men's football match and women's practice, men's and women's badminton rallies, woman and man swimming. Scene-specific layout positions in [home.css](../../../frontend/src/pages/home.css#L43) bias the desktop composition right and keep centered action in portrait crops. [Arena](../../../frontend/src/pages/home/Arena.tsx) loaded the athletics 1280×720 poster in Chrome and displayed the portrait at 320; films and other active scene loads are unverified in this session. Pexels footage provenance, derivative and endorsement restrictions documented in the [register](../../../MEDIA_REGISTER.md#phase-1r4v--final-representation-correction). |
| velocity/athletics-discovery pairs | **KEEP.** Generated editorial track illustration with women, an older man and a racing wheelchair in an illustrative Indian setting. Layout keeps the group visible, with a distinct mobile crop. Used through the [artwork manifest](../../../frontend/src/catalogue/sportArtwork.ts). Preserve context label. [Register](../../../MEDIA_REGISTER.md#discovery-and-underlying-catalogue-imagery) |
| editorial photo pairs | **KEEP / REFINE.** Athletics detail shows women jogging on track; football discovery shows a woman playing, football catalogue a field/team action; badminton discovery and catalogue show distinct male players; swimming catalogue a woman in a lap pool, swimming detail a participant in goggles. Manifest sets crop positions by placement; watch forearms and sporting equipment at small sizes. Used across discovery, detail, facilities, coaching, memberships and onboarding through existing mappings; shared images are illustrative and should remain credited. [Pexels source rows](../../../MEDIA_REGISTER.md#additional-editorial-photographs) |
| Base athletics, football, badminton and swimming pairs, and sport-track-artwork | **REFINE / OPTIONAL.** Original generated sport stills illustrate their respective disciplines. The track fallback represents a generic lane with no subject. Preserve registered placement labels; prefer a sport-specific study or well-cropped action where generic artwork conveys little. [Artwork manifest](../../../frontend/src/catalogue/sportArtwork.ts) · [Media register](../../../MEDIA_REGISTER.md#discovery-and-underlying-catalogue-imagery) |
| Cricket, basketball, tennis and boxing spotlight pairs | **KEEP.** Cricket batter Mithali Raj and basketball jump shot center the athletic action; tennis forehand and women's boxing bout follow the racquet/ring respectively. Use paired responsive crops where registered. Credits respectively CC BY-SA 3.0, CC BY-SA 2.0, CC0 and CC BY 4.0 per register. Prior edited derivation and attribution remain applicable. [Spotlight sources](../../../MEDIA_REGISTER.md#phase-2r--sports-spotlight-and-catalogue) |
| 24 sport studies | **KEEP.** Original SportSync vector studies with central sport equipment/field geometry and no person claim. Catalogue fallback and synthetic coach/equipment art where mapped, plus equipment/progress imagery in the club guide. Distinct images differentiate disciplines. [Media register](../../../MEDIA_REGISTER.md#premium-public-experience) |
| App icon, wordmark, icons and technical graphics | **KEEP.** Public favicon/touch icon and Brand CSS mask. Inline [Icon](../../../frontend/src/components/Icon.tsx), [arenaArt](../../../frontend/src/pages/home/arenaArt.ts), [TrackStory](../../../frontend/src/pages/TrackStory.tsx), [event surfaces](../../../frontend/src/events/events.css), [SpinViewer](../../../frontend/src/equipment/SpinViewer.tsx), and [badge artwork](../../../frontend/src/progress/Progress.tsx) build original foreground gestures. Mark decorative paths hidden from assistive technology; preserve explicit names on controls. |
| Operational screenshots and approved real local photography | **MISSING / UNVERIFIED.** No public operational screenshot or transparent authored hero cutout surfaced in the shipping inventory. Existing photos do not establish SportSync venues, coaches or members. Clinical claims about adaptive facilities or local availability require inventory evidence. |

The collection shows women and men across individual and team activities, includes a documented adaptive athletics composition, and mixes Indian-context editorial material with international scenes. Actual adult age range, settings, athlete levels and all interior crops cannot be fully established from file headers. Current hero and guide draw repeatedly on athletics and badminton; future distinct placements should expand beginner, older adult, competitive and adaptive coverage with appropriate licensing and credits. The guide's visible photo context should distinguish illustrative photography from real venue or coach evidence.

## Proposed assets for a later approved phase

| File under frontend/public/media/redesign/ (proposed) | Technique, composition and usage |
| --- | --- |
| hero-athlete-track.webp; hero-athlete-court.webp | Transparent WebP figures 1400×1800, 7:9. Distinct athletes and sports in authentic action, right-biased desktop focal point, studio side rim from upper right, room to left and above for headline and lanes. Use one foreground per initial visit, with a bespoke portrait crop. |
| hero-track-environment.webp; hero-track-portrait.webp | 1600×900 and 640×800 opaque WebP derivatives. Low-detail left/upper negative space, cool side-light with clear action separation, poster-first composition for Arena and static fallback. |
| facilities-venue.webp; equipment-at-desk.webp | 1440×900, 8:5 opaque WebP, balanced daylight/window or overhead directional light. Frame verified venue lines or identifiable gear and leave edge room for compact label. Collect rights and venue verification or use explicitly illustrative art. |
| coaching-session.webp; community-event.webp | 1440×900 or portrait derivative, opaque WebP. Real instruction and team activity at intermediate depth, natural side light and safe crop for faces/hands/ball. Diverse adults and skill levels. |
| booking-preview.webp; progress-preview.webp; venue-report-preview.webp | Optional approved 1280×800, 8:5 opaque WebP derivatives of authorized, redacted UI. Soft even screen backing, readable focal record at center and surrounding negative space. Prefer live HTML preview markup with accessible text. No live customer, booking or financial identity. |
| track-path.svg | Optional authored 1600×600 viewBox, transparent. Adapt original lane geometry to section width; separate path from text and use current theme stroke roles. |

## Exact bundled file inventory

Runtime loading is only confirmed for the inspected homepage poster and rendered control/visual surfaces. For other binaries, file presence and appropriate metadata are verified independently of route rendering.

| Repository file | Format | Bytes | Resolution or viewBox |
| --- | --- | ---: | --- |
| [`frontend/public/apple-touch-icon.png`](../../../frontend/public/apple-touch-icon.png) | png | 3,866 | 180 × 180 |
| [`frontend/public/favicon.svg`](../../../frontend/public/favicon.svg) | svg | 454 | viewBox 0 3 64 64 |
| [`frontend/public/fonts/ibm-plex-mono-latin-500.woff2`](../../../frontend/public/fonts/ibm-plex-mono-latin-500.woff2) | woff2 | 14,904 | — |
| [`frontend/public/media/athletics-small.webp`](../../../frontend/public/media/athletics-small.webp) | webp | 21,090 | 760 × 507 |
| [`frontend/public/media/athletics.webp`](../../../frontend/public/media/athletics.webp) | webp | 61,390 | 1536 × 1024 |
| [`frontend/public/media/badminton-small.webp`](../../../frontend/public/media/badminton-small.webp) | webp | 16,866 | 760 × 428 |
| [`frontend/public/media/badminton.webp`](../../../frontend/public/media/badminton.webp) | webp | 45,056 | 1600 × 900 |
| [`frontend/public/media/basketball-spotlight-small.webp`](../../../frontend/public/media/basketball-spotlight-small.webp) | webp | 37,270 | 480 × 516 |
| [`frontend/public/media/basketball-spotlight.webp`](../../../frontend/public/media/basketball-spotlight.webp) | webp | 96,192 | 930 × 999 |
| [`frontend/public/media/boxing-spotlight-small.webp`](../../../frontend/public/media/boxing-spotlight-small.webp) | webp | 21,042 | 480 × 201 |
| [`frontend/public/media/boxing-spotlight.webp`](../../../frontend/public/media/boxing-spotlight.webp) | webp | 56,842 | 930 × 390 |
| [`frontend/public/media/cricket-spotlight-small.webp`](../../../frontend/public/media/cricket-spotlight-small.webp) | webp | 26,304 | 480 × 480 |
| [`frontend/public/media/cricket-spotlight.webp`](../../../frontend/public/media/cricket-spotlight.webp) | webp | 73,458 | 930 × 929 |
| [`frontend/public/media/editorial/athletics-detail-small.webp`](../../../frontend/public/media/editorial/athletics-detail-small.webp) | webp | 27,408 | 640 × 426 |
| [`frontend/public/media/editorial/athletics-detail.webp`](../../../frontend/public/media/editorial/athletics-detail.webp) | webp | 86,816 | 1440 × 960 |
| [`frontend/public/media/editorial/badminton-catalogue-small.webp`](../../../frontend/public/media/editorial/badminton-catalogue-small.webp) | webp | 9,680 | 640 × 426 |
| [`frontend/public/media/editorial/badminton-catalogue.webp`](../../../frontend/public/media/editorial/badminton-catalogue.webp) | webp | 32,198 | 1440 × 960 |
| [`frontend/public/media/editorial/badminton-discovery-small.webp`](../../../frontend/public/media/editorial/badminton-discovery-small.webp) | webp | 11,656 | 640 × 396 |
| [`frontend/public/media/editorial/badminton-discovery.webp`](../../../frontend/public/media/editorial/badminton-discovery.webp) | webp | 69,418 | 1440 × 892 |
| [`frontend/public/media/editorial/football-catalogue-small.webp`](../../../frontend/public/media/editorial/football-catalogue-small.webp) | webp | 40,502 | 640 × 540 |
| [`frontend/public/media/editorial/football-catalogue.webp`](../../../frontend/public/media/editorial/football-catalogue.webp) | webp | 173,784 | 1440 × 1216 |
| [`frontend/public/media/editorial/football-discovery-small.webp`](../../../frontend/public/media/editorial/football-discovery-small.webp) | webp | 62,170 | 640 × 466 |
| [`frontend/public/media/editorial/football-discovery.webp`](../../../frontend/public/media/editorial/football-discovery.webp) | webp | 181,582 | 1024 × 744 |
| [`frontend/public/media/editorial/swimming-catalogue-small.webp`](../../../frontend/public/media/editorial/swimming-catalogue-small.webp) | webp | 23,316 | 640 × 428 |
| [`frontend/public/media/editorial/swimming-catalogue.webp`](../../../frontend/public/media/editorial/swimming-catalogue.webp) | webp | 85,974 | 1440 × 962 |
| [`frontend/public/media/editorial/swimming-detail-small.webp`](../../../frontend/public/media/editorial/swimming-detail-small.webp) | webp | 19,428 | 640 × 426 |
| [`frontend/public/media/editorial/swimming-detail.webp`](../../../frontend/public/media/editorial/swimming-detail.webp) | webp | 63,768 | 1440 × 960 |
| [`frontend/public/media/football-small.webp`](../../../frontend/public/media/football-small.webp) | webp | 31,436 | 760 × 428 |
| [`frontend/public/media/football.webp`](../../../frontend/public/media/football.webp) | webp | 101,076 | 1600 × 900 |
| [`frontend/public/media/sport-studies/archery.svg`](../../../frontend/public/media/sport-studies/archery.svg) | svg | 856 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/athletics.svg`](../../../frontend/public/media/sport-studies/athletics.svg) | svg | 829 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/badminton.svg`](../../../frontend/public/media/sport-studies/badminton.svg) | svg | 853 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/basketball.svg`](../../../frontend/public/media/sport-studies/basketball.svg) | svg | 792 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/boxing.svg`](../../../frontend/public/media/sport-studies/boxing.svg) | svg | 832 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/chess.svg`](../../../frontend/public/media/sport-studies/chess.svg) | svg | 796 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/cricket.svg`](../../../frontend/public/media/sport-studies/cricket.svg) | svg | 820 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/football.svg`](../../../frontend/public/media/sport-studies/football.svg) | svg | 800 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/gym-fitness.svg`](../../../frontend/public/media/sport-studies/gym-fitness.svg) | svg | 766 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/gymnastics.svg`](../../../frontend/public/media/sport-studies/gymnastics.svg) | svg | 803 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/hockey.svg`](../../../frontend/public/media/sport-studies/hockey.svg) | svg | 840 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/judo.svg`](../../../frontend/public/media/sport-studies/judo.svg) | svg | 832 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/kabaddi.svg`](../../../frontend/public/media/sport-studies/kabaddi.svg) | svg | 789 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/karate.svg`](../../../frontend/public/media/sport-studies/karate.svg) | svg | 809 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/pickleball.svg`](../../../frontend/public/media/sport-studies/pickleball.svg) | svg | 845 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/squash.svg`](../../../frontend/public/media/sport-studies/squash.svg) | svg | 794 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/swimming.svg`](../../../frontend/public/media/sport-studies/swimming.svg) | svg | 756 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/table-tennis.svg`](../../../frontend/public/media/sport-studies/table-tennis.svg) | svg | 842 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/taekwondo.svg`](../../../frontend/public/media/sport-studies/taekwondo.svg) | svg | 811 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/tennis.svg`](../../../frontend/public/media/sport-studies/tennis.svg) | svg | 768 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/volleyball.svg`](../../../frontend/public/media/sport-studies/volleyball.svg) | svg | 850 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/water-polo.svg`](../../../frontend/public/media/sport-studies/water-polo.svg) | svg | 853 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/wrestling.svg`](../../../frontend/public/media/sport-studies/wrestling.svg) | svg | 798 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-studies/yoga.svg`](../../../frontend/public/media/sport-studies/yoga.svg) | svg | 784 | viewBox 0 0 800 500 |
| [`frontend/public/media/sport-track-artwork.webp`](../../../frontend/public/media/sport-track-artwork.webp) | webp | 24,294 | 900 × 640 |
| [`frontend/public/media/swimming-small.webp`](../../../frontend/public/media/swimming-small.webp) | webp | 43,186 | 760 × 380 |
| [`frontend/public/media/swimming.webp`](../../../frontend/public/media/swimming.webp) | webp | 130,746 | 1600 × 800 |
| [`frontend/public/media/tennis-spotlight-small.webp`](../../../frontend/public/media/tennis-spotlight-small.webp) | webp | 19,228 | 480 × 588 |
| [`frontend/public/media/tennis-spotlight.webp`](../../../frontend/public/media/tennis-spotlight.webp) | webp | 50,788 | 930 × 1139 |
| [`frontend/public/media/velocity/athletics-compatible.mp4`](../../../frontend/public/media/velocity/athletics-compatible.mp4) | mp4 | 562,343 | 854 × 480 (register) |
| [`frontend/public/media/velocity/athletics-desktop.webm`](../../../frontend/public/media/velocity/athletics-desktop.webm) | webm | 589,477 | 1280 × 720 (register) |
| [`frontend/public/media/velocity/athletics-discovery-mobile.webp`](../../../frontend/public/media/velocity/athletics-discovery-mobile.webp) | webp | 49,984 | 650 × 366 |
| [`frontend/public/media/velocity/athletics-discovery.webp`](../../../frontend/public/media/velocity/athletics-discovery.webp) | webp | 150,694 | 1200 × 676 |
| [`frontend/public/media/velocity/athletics-mobile.webm`](../../../frontend/public/media/velocity/athletics-mobile.webm) | webm | 277,235 | 512 × 640 (register) |
| [`frontend/public/media/velocity/athletics-poster-mobile.webp`](../../../frontend/public/media/velocity/athletics-poster-mobile.webp) | webp | 13,352 | 512 × 640 |
| [`frontend/public/media/velocity/athletics-poster.webp`](../../../frontend/public/media/velocity/athletics-poster.webp) | webp | 34,150 | 1280 × 720 |
| [`frontend/public/media/velocity/badminton-compatible.mp4`](../../../frontend/public/media/velocity/badminton-compatible.mp4) | mp4 | 823,026 | 854 × 480 (register) |
| [`frontend/public/media/velocity/badminton-desktop.webm`](../../../frontend/public/media/velocity/badminton-desktop.webm) | webm | 1,116,175 | 1280 × 720 (register) |
| [`frontend/public/media/velocity/badminton-mobile.webm`](../../../frontend/public/media/velocity/badminton-mobile.webm) | webm | 496,355 | 512 × 640 (register) |
| [`frontend/public/media/velocity/badminton-poster-mobile.webp`](../../../frontend/public/media/velocity/badminton-poster-mobile.webp) | webp | 33,660 | 512 × 640 |
| [`frontend/public/media/velocity/badminton-poster.webp`](../../../frontend/public/media/velocity/badminton-poster.webp) | webp | 88,682 | 1280 × 720 |
| [`frontend/public/media/velocity/football-compatible.mp4`](../../../frontend/public/media/velocity/football-compatible.mp4) | mp4 | 693,390 | 854 × 480 (register) |
| [`frontend/public/media/velocity/football-desktop.webm`](../../../frontend/public/media/velocity/football-desktop.webm) | webm | 750,521 | 1280 × 720 (register) |
| [`frontend/public/media/velocity/football-mobile.webm`](../../../frontend/public/media/velocity/football-mobile.webm) | webm | 337,966 | 512 × 640 (register) |
| [`frontend/public/media/velocity/football-poster-mobile.webp`](../../../frontend/public/media/velocity/football-poster-mobile.webp) | webp | 21,814 | 512 × 640 |
| [`frontend/public/media/velocity/football-poster.webp`](../../../frontend/public/media/velocity/football-poster.webp) | webp | 50,992 | 1280 × 720 |
| [`frontend/public/media/velocity/swimming-compatible.mp4`](../../../frontend/public/media/velocity/swimming-compatible.mp4) | mp4 | 1,020,490 | 854 × 480 (register) |
| [`frontend/public/media/velocity/swimming-desktop.webm`](../../../frontend/public/media/velocity/swimming-desktop.webm) | webm | 1,453,287 | 1280 × 720 (register) |
| [`frontend/public/media/velocity/swimming-mobile.webm`](../../../frontend/public/media/velocity/swimming-mobile.webm) | webm | 673,646 | 512 × 640 (register) |
| [`frontend/public/media/velocity/swimming-poster-mobile.webp`](../../../frontend/public/media/velocity/swimming-poster-mobile.webp) | webp | 20,146 | 512 × 640 |
| [`frontend/public/media/velocity/swimming-poster.webp`](../../../frontend/public/media/velocity/swimming-poster.webp) | webp | 53,268 | 1280 × 720 |
