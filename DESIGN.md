# SportSync design

## Kinetic Athletic Experience

SportSync is The Athlete?s Operating System. Athletic Futurism, Velocity Track Geometry and **TRAIN. COMPETE. EXCEL.** inform the public experience and the athlete, staff and admin workspaces. The approved Kinetic Blue and Volt identity uses blue for the mark, dimensional surfaces and motion, with Volt for primary actions and dark-surface emphasis.

The compact navigation keeps the reservation action and colour picker available on desktop and mobile. The homepage opens with original Indian athletics artwork and live catalogue counts. The intention-led journey connects athletes and venue teams to supported workflows. The catalogue uses discipline pills, native horizontal scrolling and named rail controls. The booking walkthrough reads published availability by date, and the illustrative Athlete Pass uses pointer and scroll depth where supported. Reduced motion preserves all content and interactions.

## Illustrative sports imagery

SportSync's India-focused art direction primarily represents Indian women and men across the collection. Show varied Indian skin tones and appearances, builds, abilities, adult ages and experience levels through authentic movement in individual and team sports. Use contemporary sportswear, recognizable equipment and modern Indian sporting environments. Favor cinematic blue lighting, natural skin texture and original compositions. Avoid stereotypical cultural symbols and generic gym poses.

Apply this direction to discovery, facilities, coaching, training, memberships, equipment, events, The Track, athlete journeys and business storytelling. Preserve genuine venue, coach and user photography. Label generated and stock artwork as illustrative where it could imply a real person, facility or operating record.

## Approved Kinetic Blue and Volt palette

| Primitive | Value | Role |
| --- | --- | --- |
| Obsidian | #090B10 | Dark backdrop and action text |
| Carbon | #11151D | Default dark surface |
| Graphite Blue | #1B2230 | Elevated dark surface |
| Kinetic Blue | #315BFF | Brand, atmosphere and light-theme focus |
| Electric Volt | #D1FF3D | Primary action fill in both themes and dark focus |
| Chalk White | #F5F5F0 | Dark text foreground and light page background |
| Steel Grey | #9CA6B5 | Dark secondary text |
| Graphite Grey | #2B3442 | Subtle dark dividers |

The [shared CSS](frontend/src/styles/tokens.css) maps these primitives to semantic surface, control and motion roles. Light mode pairs Chalk White with white cards, pale blue-grey elevation, Obsidian text and dark blue links. A dark olive boundary defines Volt actions on light surfaces. Dark links and small blue brand text use a lighter blue. Cinematic surfaces retain dark backdrops with local focus and text roles in either theme. Success, warning, error and information use dedicated text, border and fill pairs across themes.

## Historical Phase 1 inventory

These values describe the audited Phase 1 build and are historical inputs to the migration.

| Token family | Current implementation |
| --- | --- |
| Brand | The primary custom properties are --ink #0C1118, --chalk #F5F7F2, --lime #D8FF3E and --olive #405C00. The last two drive dark and light accents respectively. |
| Surfaces and text | --surface, --surface-raised and --surface-muted provide the layers. --text and --text-muted provide two text levels. The layer values include #151B24 and #202731 in dark and #FFFFFF and #E9EDE4 in light. |
| Controls and states | --accent, --on-accent, --accent-soft, --border, --control-border and --focus. Buttons use a brightness filter for hover. --success, --warning and --danger are defined. Selected, pressed, disabled, information and chart roles are incomplete or absent. |
| Photography | --film, --film-text, --film-muted and --film-border are shared. Page and card CSS contains literal photo scrims, transparent panel fills, track stroke colours and spotlight tints. |
| Typography and geometry | Self-hosted Inter Variable and Barlow Condensed in upright 700/800 and italic 800. Nine spacing tokens from .25rem through 6rem, two radii (.35rem and .65rem), 87rem page width and fluid gutters. Display sizing and hierarchy are chiefly local CSS rules. |
| Timing and theme | --motion-fast 160ms, --motion-panel 420ms and --ease-out. Hero crossfades, card entry, ticker and scroll effects also have local durations. The dark CSS fallback repeats token mappings. ThemeControl and the HTML boot script apply stored or system preference. Metadata and the favicon embed legacy values directly. |

## Historical Phase 1R semantic design system

The tables in this section record the earlier Velocity Blue implementation.

[tokens.css](frontend/src/styles/tokens.css) is the shared implementation. The first group defines the approved palette and the type, spacing, radii, border widths, easing, clocks and stacking scale. Dark is the default map. One light selector overrides the semantic roles. Component aliases then resolve against the selected map. Cinematic sections use a local high-contrast colour context in both themes. Only the browser boot metadata and the independent favicon carry approved standalone colour literals.

| Group | Migration |
| --- | --- |
| Layers and type | Background, surface and elevated roles support distinct page, shell and panel colours. Primary, secondary and muted text use separate roles. Strong control boundaries are independent of subtle dividers. |
| Actions and accessibility | Primary fill, on-fill text, hover, pressed, selected, disabled, focus, links and selection use dedicated roles. Dark solid actions pair Midnight Arena with Electric Blue. Light solid actions use Pure White on Velocity Blue. Active navigation and lab steps have visible markers. In the Arena, a top rule and raised surface identify the selected tab. |
| Status and charts | Success, warning, error and information tokens each define a text, fill and border. Error and loading feedback use the current status roles. Chart series, axes and gridlines are available for future portals. Real charts should pair colour with labels, line styles or markers. |
| Cinema and motion | Shared photo colours, local control surfaces and scrims protect readable foregrounds in the hero, detail and cards. Cyan marks text emphasis and lane progress, and Electric Blue marks the solid cinematic CTA. CSS uses named interaction, image-hover and ticker durations. Existing component-specific Motion and GSAP choreography retains its established timing. |
| Scale | Self-hosted Barlow Condensed and Inter remain the display and interface typefaces. The token file defines their families, interface label size, common weights, leading, spacing, radii, border widths and component layers. |
| Theme boot | The HTML head validates the saved preference, resolves System against the OS and sets the root appearance and browser chrome before the app module loads. A post-markup step synchronizes the pre-rendered picker. The React control uses that preference after hydration, hands background colour to CSS, persists choices and listens for live OS changes in System mode. |

### Functional interaction colours

| Use | Dark | Light |
| --- | --- | --- |
| Primary fill, hover, pressed | #397BFF / #6196FF / #4A86FF | #1D4ED8 / #1E40AF / #1E3A8A |
| Primary text | #070B14 | #FFFFFF |
| Secondary fill, hover, pressed | #101827 / #18243A / #20365D | #FFFFFF / #E8EFFA / #DCE8FD |
| Secondary text | #F4F7FC | #0F172A |
| Link, link hover | #55E6F2 / #A6F4FA | #1D4ED8 / #1E40AF |
| Selected fill, text, indicator | #20365D / #55E6F2 / #55E6F2 | #DCE8FD / #1E3A8A / #1D4ED8 |
| Focus ring, backing ring | #55E6F2 / #070B14 | #1D4ED8 / #FFFFFF |
| Input fill, text, placeholder | #070B14 / #F4F7FC / #8A9CB4 | #F5F7FC / #0F172A / #53657E |
| Control border, hover | #7084A0 / #55E6F2 | #64748B / #1D4ED8 |
| Disabled fill, text | #18243A / #8A9CB4 | #E8EFFA / #53657E |
| Dropdown and dialog fill, text, boundary | #101827 / #F4F7FC / #7084A0 | #FFFFFF / #0F172A / #64748B |
| Tooltip fill, text, boundary | #18243A / #F4F7FC / #7084A0 | #E8EFFA / #0F172A / #64748B |
| Success fill, text, boundary | #152F29 / #A0E6A7 / #67B67D | #E5F4E9 / #246834 / #4D8A58 |
| Warning fill, text, boundary | #372814 / #FFD281 / #CF9D4B | #FFF0D7 / #755000 / #9C6F20 |
| Error fill, text, boundary | #391F2B / #FF9DA8 / #E5798B | #FFEDF0 / #9A2735 / #B05562 |
| Information fill, text, boundary | #20365D / #55E6F2 / #6196FF | #E8EFFA / #1E3A8A / #1D4ED8 |

The cinematic CTA uses the dark primary colours in both themes. With the dark image backing, photo focus rings always use Ice Cyan with a Midnight Arena backing ring. The current interface keeps the platform-native tooltip and select popup. Tooltip and dialog roles are available to future custom surfaces. See [the production audit](PRODUCTION_AUDIT.md) for the rendered contrast evidence.

### Phase 1R.1 contrast calculations

| Pair | Contrast | Design implication |
| --- | --- | --- |
| Midnight Arena on Electric Blue | 5.11:1 | Normal-size text on a dark primary button. |
| Titanium White on Electric Blue | 3.59:1 | Fails normal-text AA. Use the darker on-fill text. |
| Electric Blue on Elevated Stadium | 4.03:1 | Use Ice Cyan for small linked text on this surface, which measures 10.34:1. |
| Pure White on Velocity Blue | 6.70:1 | Normal-size text on a light primary button. |
| Midnight Arena on sample dark hover #6196FF and pressed #4A86FF | 6.86:1 / 5.76:1 | Preserve dark-theme button text contrast as the fill changes. |
| Pure White on sample light hover #1E40AF and pressed #1E3A8A | 8.72:1 / 10.36:1 | Preserve light-theme button text contrast as the fill changes. |
| Deep Cyan on Frost Blue | 4.63:1 | Passes normal-text AA at full opacity. Recheck small light-theme labels at their actual backing colour. |
| Steel Grey on Elevated Stadium / Slate Grey on Frost Blue | 6.06:1 / 6.55:1 | Viable secondary text on raised surfaces. |
| Arena Border on Deep Stadium / Silver Border on Pure White | 1.37:1 / 1.34:1 | Subtle dividers only. Use stronger roles for meaningful control edges. |
| Example stronger control roles #7084A0 on Elevated Stadium / #64748B on Frost Blue | 4.07:1 / 4.11:1 | Viable starting points for visible control edges. |
| Ice Cyan against Pure White / against Electric Blue | 1.50:1 / 2.57:1 | Use a different light focus role or a contrasting two-tone ring on a filled action. |

These planning ratios used WCAG relative luminance on opaque colours. The [1R.2 audit](PRODUCTION_AUDIT.md) records the rendered control states, photo composites and browser focus outlines for the implementation. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Logo system · 1R.3

The Velocity mark forms a forward-leaning S from two synchronized lanes. Straightaways share the same direction, while the opposing corners turn the pair as a unit. Stepped terminals and the gap between the lanes carry the sense of movement. The rounded curves keep the symbol connected at small sizes without representing one particular sport.

[favicon.svg](frontend/public/favicon.svg) contains the single authored path in a 64-unit square optical frame. The app uses it as a mask, so the theme sets the foreground without duplicating the geometry. The standalone favicon uses Kinetic Blue on light browser chrome and lighter blue on dark browser chrome. The Apple touch icon uses the same geometry on Obsidian. Run node scripts/render-brand-icon.mjs from frontend after changing the mark or icon palette.

| Variant | Use |
| --- | --- |
| Primary horizontal | The 48 px mark with an italic Barlow Condensed wordmark, suitable for brand headers and future account entrances. |
| Navigation | The 36 px lockup scales to 29 px on mobile and 24 px at the narrowest breakpoint. A reserved wordmark width keeps neighbouring links stable while the font loads. The home link retains its 44 px minimum height and accessible name. |
| Footer | The 36 px lockup with the smaller wordmark role and its existing positioning. |
| Compact | Symbol-only with inherited sizing. Verified at 16, 24, 32, 48 and 64 px. Suitable for a collapsed sidebar, status surface or restrained brand stamp. |
| Wordmark | Text-only SportSync lockup with the same tracking and theme accent. |
| Theme and monochrome | Theme tone pairs approved primary colour with interface text. Light and dark tones provide single-colour lockups on appropriate backings. |
| Browser and application | SVG favicon and 180 px derived touch icon. The SVG is the source for later application icon sizes. |

[Brand.tsx](frontend/src/components/Brand.tsx) combines variant, tone, an optional home link, and an opt-in reveal. Feature code can reuse navigation or compact for portals, primary for account and status screens, and wordmark for text-only lockups. Linked artwork exposes one “SportSync home” name. A standalone lockup exposes one “SportSync” name. Decorative artwork is hidden from assistive technology. The 340 ms CSS reveal runs only on request in the development specimen and under no-preference motion.

## Typography system · 1R.3

Approved role values live in [tokens.css](frontend/src/styles/tokens.css), with reusable role classes in [typography.css](frontend/src/styles/typography.css). Barlow Condensed owns editorial headings and the lockup. Inter handles prose, controls and tabular numeric metrics. IBM Plex Mono gives fixed-width technical values a distinct rhythm. The specimen compares the same timer in both numeric approaches. The Plex face is used for sport setting and format values and in the specimen's scoreboard. Public home and catalogue retain the existing font requests.

| Role | Family | Size in rem | Weight | Leading |
| --- | --- | ---: | ---: | ---: |
| Display XL | Barlow Condensed | 4.3–10, 3.65–6.3 on mobile | 800 | .83 |
| Display Large | Barlow Condensed | 3.55–8.5 | 800 | .92 |
| Display Medium | Barlow Condensed | 2.65–5.25 | 800 | .94 |
| Heading 1 | Barlow Condensed | 3.15–8.5 | 800 | .92 |
| Heading 2 | Barlow Condensed | 2.4–4.8 | 700 | .96 |
| Heading 3 | Barlow Condensed | 1.75–3.125 | 700 | .98 |
| Heading 4 | Barlow Condensed | 1.45–1.75 | 700 | 1.05 |
| Body Large | Inter | 1–1.16 | 400 | 1.55 |
| Body | Inter | 1 | 400 | 1.55 |
| Body Small | Inter | .9375 | 400 | 1.5 |
| Navigation | Inter | .875 | 650 | 1.35 |
| Button | Inter | 1 | 750 | 1.35 |
| Form label | Inter | .875 | 700 | 1.4 |
| Form helper | Inter | .875 | 400 | 1.5 |
| Caption | Inter | .875 | 500 | 1.4 |
| Eyebrow | Inter | .875 | 750 | 1.55 |
| Technical metadata | IBM Plex Mono | .875 | 500 | 1.45 |
| Numeric metrics | Inter, lining tabular figures | 1 | 650 | 1.35 |
| Scoreboard | IBM Plex Mono | 1.65–2.75 | 500 | 1.05 |
| Footer | Inter | .9375 | 500 | 1.5 |

Display tracking is −.018em, heading tracking −.01em, wordmark tracking −.017em, eyebrow tracking .105em, technical metadata tracking .025em and scoreboard tracking −.035em. The wordmark, eyebrows and selected athletic titles use uppercase. Sentence case is the default for prose, controls and operational headings. Body copy is capped at 62ch where useful and the hero intro at 39ch. Constrained catalogue cards and specimen timing examples cap large text to the available container width.

Barlow Condensed uses the existing Latin 700 upright, 800 upright and 800 italic WOFF2 faces. Inter uses the existing self-hosted upright variable face with weights 100–900. IBM Plex Mono is one unmodified Latin 500 upright WOFF2 at 14,904 bytes, taken from Fontsource 5.3.2. It loads on demand. The license notices for all three typefaces are in frontend/public/licenses. [Barlow Condensed](https://fontsource.org/fonts/barlow-condensed) · [Inter](https://fontsource.org/fonts/inter) · [IBM Plex Mono](https://fontsource.org/fonts/ibm-plex-mono) · [IBM Plex licence](https://github.com/IBM/plex/blob/master/LICENSE.txt)

The development route /lab/brand shows the lockups, optical sizes, browser icons, theme roles, type scale and a sample dashboard. It is linked from the motion lab and omitted from the production route tree.

## Homepage · 1R.4

The public homepage follows a sporting event from the compact branded navigation and Velocity Arena through the tagline ticker, Discover Sports, the Athlete Journey, a finish-line catalogue CTA and a branded footer. Sports and the Athlete Journey remain reachable in the mobile header. The dark and light pages use the same Velocity Blue roles and Barlow Condensed, Inter and IBM Plex Mono type hierarchy. The photo frame stays cinematic in both themes, and essential copy uses solid interface surfaces.

Velocity Arena pairs TRAIN. COMPETE. EXCEL. with The Athlete’s Operating System and a real catalogue action. The adjacent frame combines published sport photography, a visible selected tab, category, setting and format metadata, a summary and the sport-detail link. Each tab controls its own persistent panel shell. Selection and panel content update in one React render, while Motion only animates the decorative media. The manual tablist supports arrows, Home and End, and keeps only the selected panel's link in the tab order. [ARIA Authoring Practices Guide for tabs](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/)

The SVG scene map shares one coordinate system. Athletics uses three sweeping track lanes, Football uses pitch markings and a low passing arc, Badminton uses court lines and a rising shuttle arc, and Swimming uses surface ripples. A thin cyan trajectory draws when visitors switch sports, and a short photo fade introduces the incoming frame. The first scene and reduced-motion scenes show a complete path immediately. Each image has sport-specific focal positions in the arena and discovery cards. Mobile preserves the footballer's face and ball, the badminton racket and shuttle, and the swimmer’s visible stroke. Existing self-hosted WebP variants provide responsive sizes. The local Athletics image can appear as a decorative poster while published data loads.

Discover Sports uses one wide lead story and a stack of shorter stories. The source order comes from Django's featured editorial order. Headings link to the underlying sports, and the summary and metadata are available on keyboard and touch. Fine-pointer movement adds a bounded Velocity Blue highlight inspired by the free React Bits Spotlight Card. The original TypeScript/CSS variant uses React and CSS and includes proximity and smoothing effects. SportSync adopts the pointer-relative radial light with an element-local event and CSS properties. The photo zoom and light rest in reduced-motion mode, and the link keeps its standard focus indicator. [React Bits Spotlight Card](https://reactbits.dev/components/spotlight-card)

The CSS ticker repeats the approved tagline, presents it once to assistive technology and can pause by control, hover or off-screen visibility. Reduced motion shows a static version. Scroll Velocity was reviewed, and the ticker uses a steady CSS translation to keep speed predictable. The journey describes discovering a sport, checking its format and preparing equipment. When it nears the viewport, GSAP ScrollTrigger loads and draws the center lane during native scrolling. The three steps and static path render with the page, including at the direct anchor and with reduced motion. CSS handles control states and the final CTA keeps its track lines static. [React Bits Scroll Velocity](https://reactbits.dev/text-animations/scroll-velocity)

Pill Nav and Scroll Reveal were evaluated for navigation and the journey. The current layout uses native links, a compact active marker and immediately legible steps. The existing development lab retains its perspective gallery, tilt and spotlight, and step prototypes. Later facility exploration can use a photo and native marker controls with a linear list alternative. Coach profiles can use a perspective or draggable gallery with previous and next buttons, informed by Tilted Card and Carousel. Verified membership plans can support a pass treatment and an accessible comparison table. The recommendation quiz can use the stepper pattern. Training, booking and dashboards will use real schedules, available slots and role-scoped data as those services become available. The section structure can place those modules after the journey and before the final CTA. [Pill Nav](https://reactbits.dev/components/pill-nav) · [Scroll Reveal](https://reactbits.dev/text-animations/scroll-reveal) · [Tilted Card](https://reactbits.dev/components/tilted-card) · [Carousel](https://reactbits.dev/components/carousel)

## Velocity in Motion · 1R.4V

The full-width Arena frames the original athletic headline and catalogue CTA against film, with the selected sport's console across the edge of the scene. The photographic area stays dark in both themes. On desktop, a directional scrim protects the copy lane while the athlete side stays exposed. On mobile, a short copy block sits above a taller, independently cropped 4:5 film area and a compact control rail. The tab console and surrounding sections still respond to dark, light and System preference.

The source selection, paired poster, word and metadata panel, real detail link and SVG trajectory come from the current published sport. The poster and trajectory have distinct React keys. The tab panel shells retain their IDs and update with the selected tab. A film is decorative and hidden from the accessibility tree, and its adjacent Play, Pause or Retry button exposes the same spoken and visible name.

A single native video element belongs to each current scene. On desktop, the film can start about 400 ms after page load once the scene is visible. Phones first show their own WebP crop and start on request. A reduced-motion preference keeps the poster, while supported network-saving signals suppress automatic playback. When the scene or browser tab leaves view, playback pauses. Switching or leaving the page releases the previous source. Autoplay refusal and network failures keep the poster visible, and the button offers another attempt. See [the media register](MEDIA_REGISTER.md) for source, licensing, encoding and size details.

The expanded mix includes women sprinting, playing Football and sharing a Badminton court, and a male freestyle swimmer. Separate Athletics discovery artwork shows mixed-age track training, including a wheelchair racer, in an illustrative Indian stadium. The existing catalogue thumbnails and sport-detail images remain their own presentation work for 1R.5. The homepage keeps photo-only discovery cards and their Spotlight Card interaction. Their real detail links and at-rest text work with mouse, keyboard and touch.

Motion for React draws the chosen sporting line. The single deferred GSAP timeline advances the journey lane and its three markers on native scroll. CSS fades a decoded video over its poster, marks the active tab with a brief directional edge influenced by React Bits Border Glow, and runs the existing pausable ticker. The compact active navigation uses an underline, and the footer gives the original wordmark greater scale. Split Text and Pixel Transition were evaluated as potential treatments. The static headline and decoded-video reveal protect immediate legibility and give the motion a clear role. [React Bits Border Glow](https://reactbits.dev/components/border-glow) · [React Bits Split Text](https://reactbits.dev/text-animations/split-text)

## Sporting representation

SportSync is for every athlete. Review the complete media collection whenever a new surface is designed or an existing set is refreshed. Give women and men comparable presence across the collection and include mixed groups and individual athletes where the sporting moment supports it. Show first attempts, recreational sessions, competitive preparation and teamwork. Represent different adult ages and athletic backgrounds, Indian and international settings, and adaptive participation with appropriate equipment and technique. Select an image for the story it tells. Gender balance applies across the collection, so a single photo or film can stay focused on the sporting moment.

Use distinct images where discovery, catalogue and detail tell different stories. Credit licensed stock and label generated or illustrative images where readers might reasonably infer a real SportSync person, venue or service. Use verified images and consent for actual members, coaches and facilities. The same standard applies to future coach galleries, facility views, membership and onboarding. Record sources and editorial use in the [media register](MEDIA_REGISTER.md).

## Catalogue and details · 1R.5

- Bring the filter panel and first sport closer to the top, particularly at 390 and below. Keep the complete search, discipline, sort and clear controls, true result counts, recoverable errors and shareable URLs. Use a predictable layout with a clear search row and stacked or paired filters according to available width.
- Give cards an image focal crop specific to the sport and an editorial information band for category, name, and one useful metadata item. Use the existing API's setting or format where appropriate. Keep the primary card link whole, metadata available on touch and labels readable against the backdrop.
- Use a thin directional highlight on hover, with a stable boundary and focus ring. A short CSS entrance preserves the card geometry and leaves the resulting order and keyboard navigation clear.
- Carry the category and title from the card into the detail hero, with distinct imagery chosen for each placement. On desktop the artwork has a bounded cinematic stage beside the summary. On mobile the image sits below the title and above the facts. Keep faces and the relevant equipment in frame, and keep illustration labels clear of the sporting action.
- The information rail uses a compact definition list for discipline, setting and format. The editorial description and equipment list sit side by side on wider screens and stack on mobile. Below them, published sport links prefer the same discipline and then follow catalogue order. Motion is limited to the hero image and heading, with links and facts available immediately.

## React Bits and motion · 1R.6

| Pattern | Evaluation |
| --- | --- |
| Hero typography | Compare Split Text, Blur Text and Scroll Reveal for one restrained line-level entrance that leaves a complete accessible heading. Rotating Text, Text Pressure and Decrypted Text suit a lab comparison. Reserve Count Up for real dashboard measurements. |
| Sport cards | Prototype Spotlight Card, Glare Hover and Border Glow for one bounded highlight, and compare with the lab's Tilted Card and Chroma Grid patterns. The most economical version can use CSS and the existing Motion stack. Magic Bento, Profile Card, Reflective Card and Card Swap are stronger candidates for a feature panel, coaches or passes than for every catalogue row. |
| Navigation and filtering | Evaluate a restrained Pill Nav indicator and Animated List feedback without changing native navigation or form semantics. Card Nav and Staggered Menu remain options if mobile navigation depth grows. Scroll Stack, Pixel Transition and Magnet are lab candidates where they serve a clear interaction. |
| Galleries and journeys | Compare Circular Gallery, Dome Gallery and Carousel with the existing perspective lab when real coach content is available. Keep visible previous and next controls and a semantic list. Consider Stepper and Animated Content for the later onboarding flow. |

The official free catalogue lists these candidates and offers TypeScript and plain CSS variants. It grants commercial end-product use under MIT + Commons Clause. Check the exact source variant, dependencies and terms of any adopted candidate before use. CSS handles controls and the ticker, Motion handles keyed or shared layout changes, and scoped GSAP ScrollTrigger handles the track narrative with native scrolling. Disable continuous effects and load heavy motion only where it changes the experience. [Free React Bits catalogue](https://www.reactbits.dev/get-started/index) · [React Bits license](https://www.reactbits.dev/get-started/introduction) · [Motion accessibility](https://motion.dev/docs/react-accessibility) · [GSAP lifecycle](https://gsap.com/docs/v3/GSAP/gsap.matchMedia()/)

1R.6 uses three original implementations. A narrow catalogue edge light adapts the local pointer feedback of [Spotlight Card](https://reactbits.dev/components/spotlight-card) and [Border Glow](https://reactbits.dev/components/border-glow) without lighting the photo or text. A short navigation underline takes the state feedback from [Pill Nav](https://reactbits.dev/components/pill-nav) while retaining native links and current-page semantics. The existing GSAP track timeline draws each journey step's accent as its SVG marker lights. The card edge follows fine mouse input only. Reduced motion keeps the focus, navigation and milestone states available with static styling. No component source or dependency was imported.

## Planned identity and operational interactions

| Phase | Design and interaction |
| --- | --- |
| 2.1 | Split-screen account entry pairs Velocity Blue and the existing type system with an original Luminous Type-inspired headline. The compact mobile photo preserves the message above the form. A one-pass Ice Cyan highlight, short line stagger and SVG track draw settle to readable static states. Reused credited Athletics photography and the official Google button. Forms share labelled controls, visible focus, directional button light and dark/light/system tokens. [Creative reference](https://pro.reactbits.dev/docs/components/luminous-type) |
| 2.2 | The SportSync Arena Navigator pairs curved desktop placement and a one-pass SVG track with a roving tab selection and a compact mobile rail. A separate Cinematic Facility Gallery uses restrained perspective, one interactive foreground slide, previous/next controls, arrows, swipe and pointer drag. Both use published inventory and support reduced motion. [Arc List reference](https://pro.reactbits.dev/docs/components/arc-list) · [Skewed Carousel reference](https://pro.reactbits.dev/docs/components/skewed-carousel) |
| 2.3C–D | The booking calendar and slot grid use a three-stage track. A committed create reveals a print-ready confirmation from the Velocity Blue printer with an Ice Cyan status light. The record is readable immediately, static on revisit or reduced motion, and available from My reservations. Financial receipts follow in Phase 3. [Reservation API](docs/RESERVATION_API.md) · [Creative reference](https://pro.reactbits.dev/docs/components/receipt-printer) |
| 2R | Sports Spotlight centers one published sport with recessed photo neighbours and a one-pass colour sweep. Sport accents light the artwork while Velocity Blue carries the controls. The mobile stage uses one photo. Tabs, arrow buttons, drag and swipe share selection, and reduced motion keeps the static stage. Catalogue search and filters remain available below the Spotlight. [Prism Carousel reference](https://pro.reactbits.dev/docs/components/prism-carousel) |
| 3C–D | The Membership Arena uses metallic Card Spread styling, a keyboard-operable billing switch and a semantic comparison table. The Benefits Journey uses a sticky Scroll Stack on wide screens and a static stack on smaller screens and in reduced motion. Membership prices use the shared tax disclosure. [Card Spread reference](https://pro.reactbits.dev/docs/components/card-spread) · [Scroll Stack reference](https://pro.reactbits.dev/docs/components/scroll-stack) |
| 3 later | Use a Depth Card-inspired athlete pass with verified membership validity. Present financial receipts from verified payment records. |
| 4E | Spin Viewer uses original Canvas geometry for the demo racquet and marker cone, with mouse and touch drag, keyboard controls, labelled hotspots and reduced-motion snapping. |
| 4F | Album Rail uses a horizontal, scroll-snapping collection with authored shields and track symbols. Selected cards come forward, editorial rarity uses border patterns and text, and each medal exposes its eligibility, progress and records. Keyboard navigation and native touch scrolling keep participation accessible. Reduced motion removes depth transitions. |
| 4G | Event discovery uses Velocity Track Geometry on category illustrations. Venue-local dates, registration availability and queue states sit beside the event title. Desk and management workspaces share the existing forms, status treatments and confirmation patterns. |
| 4H | The account overview adds a role and venue selector, metric cards, compact operational panels and workspace links. Statuses are text-labelled, and the metric and schedule grids reflow at narrow widths. Existing appearance controls and reduced-motion settings apply. |
| 4I | Historical reporting pairs period-aware metric cards with labelled SVG daily trends, expandable data tables and distinct current snapshots. The print stylesheet uses existing SportSync artwork with the report scope and limitations. |

Build original equivalents with existing CSS, Motion, GSAP or SVG, or verify the licence and compatibility of a specific free React Bits variant before adopting it. React Bits Pro requires verified entitlement. Keep the existing styling stack without a global Tailwind or shadcn dependency.

The athlete dashboard uses a responsive section rail, a Velocity Track header and reusable cards. Section changes move focus to the new heading. Card reveals are short and staggered, with a directional border and pointer light on fine pointers. Reduced-motion mode removes entrance, track and status animation. Planned business modules appear as labels. Profile and account status derive from the Django API.

### Tax-inclusive price disclosure

The faculty requirement is to show **Inclusive of all applicable taxes (including GST)** directly below each membership amount and its billing interval. Use the same readable secondary type in cards, comparison cells, plan details, homepage previews, selection summaries, promotions and future checkout and order summaries. The disclosure remains visible through billing animations, in dark, light and system themes, and at all supported widths.

Phase 3J uses the shared disclosure in checkout, order totals and demonstration financial documents. Compact order timelines and labelled claim states distinguish submitted claims, verified payments and reconciliation exceptions. Staff review panels place the recorded and expected amounts side by side and stack them on small screens.

Phase 3K reuses the Velocity Blue reservation printer housing for verified payments. A short paper-feed movement leaves the receipt content readable throughout, and reduced motion presents a static receipt. The receipt and invoice use a light paper surface in every theme. Browser print isolates the selected document on A4 with high-contrast typography and the demonstration notice.

The existing synthetic membership prices are provisional tax-inclusive customer totals. Use the published amounts directly and derive savings from the corresponding monthly and annual totals. Future membership, facility, coaching, training, equipment rental, event, checkout, order, invoice and payment views must show their applicable, verified tax treatment next to the price. Tax calculations and invoice presentation depend on approved commerce configuration. [CBIC invoice rules](https://cbic-gst.gov.in/gst-invoice-rules.html)

## Editorial photography

Phase 4A uses the existing Velocity Blue surfaces and Barlow Condensed, Inter and IBM Plex Mono roles for the coach directory, editorial profiles and training catalogue. Rotating Cards use an original CSS perspective and two faces. A fixed button works with touch, mouse and keyboard, keeps focus during rotation and takes the inactive face out of the tab order. Reduced motion displays the same content with a static face switch. Sport accents identify disciplines and approved editorial photos carry a visible demo label. [Media provenance](MEDIA_REGISTER.md#phase-4a--coaching)

Phase 4B uses the existing sport accents and semantic surfaces for the operational calendar, mobile agenda and compact public session cards. Venue-local timing and operational status stay in text. Staff can use native date, time and choice controls, preview every occurrence and act without dragging. The calendar reuses the existing motion preferences and adds no media.

Phase 4C adds server-reported seats and waitlist states to session cards and detail pages. Customers confirm actions in accessible dialogs and review outcomes in My training. The staff roster uses compact tables and visible transition history. Coach rosters show confirmed names and counts. The screens retain the existing theme tokens, focus styles and reduced-motion rules.

Phase 4D keeps the existing theme and status tokens for receptionist lookup, operational attendance rosters and personal history. The desk puts the current server window beside the confirmed match and explicit check-in control. Administrative corrections and finalization use password confirmation dialogs. A short confirmation animation settles to the persistent status text and is disabled in reduced-motion mode.

The athletics, football, badminton and swimming artwork was generated specifically for SportSync. The images illustrate sporting disciplines. SportSync’s content editors can use the Django catalogue to publish operator-approved images and alt text.

The self-hosted Barlow Condensed, Inter and IBM Plex Mono fonts ship with their SIL Open Font License notices in the public licenses directory.

## Likely implementation files

| Subphase | Files |
| --- | --- |
| 1R.2 | Frontend styles/tokens.css and styles/base.css, pages/home.css, pages/catalogue.css, pages/lab.css, catalogue/cards.css, components/ThemeControl.tsx, frontend/index.html, and public/favicon.svg for colour alignment. |
| 1R.3 | components/Brand.tsx, public/favicon.svg, main.tsx and typography tokens or base styles. |
| 1R.4 | App.tsx, pages/Home.tsx, pages/home.css, pages/TrackStory.tsx and pages/home/ for the arena, geometry, discovery and deferred animation. Existing original WebP sources and responsive variants. |
| 1R.5 | catalogue/SportCard.tsx, catalogue/cards.css, catalogue/data.ts only if photo presentation metadata warrants a frontend map, pages/Catalogue.tsx, pages/SportDetail.tsx and pages/catalogue.css. |
| 1R.6–1R.7 | Scoped motion helpers or lab files as justified, frontend/tests/public.spec.ts, and project documentation. Backend files and database schema are outside this visual change. |
## Phase 11.1 homepage composition

Use original track lanes, oval, court, pitch, pool, basketball and orbital geometry as graphic support for corresponding sporting content. The SVG sprite lives in `frontend/public/media/landing/sport-geometry.svg`. Use existing published imagery with its attribution or illustrative label. The hero retains its Indian athlete artwork and the approved Logo 14 lockup.

The landing-page-design skill contributes semantic headings, deliberate line breaks, readable wrapping, clear primary actions, visible states, weighted easing and the word-by-word tagline. SportSync keeps its multi-audience homepage, athletic uppercase and italics, existing typefaces, branded lighting and reversible native scroll effects. The tagline stays readable throughout and appears at full contrast immediately with reduced motion or without scroll timeline support.
## Phase 11.2 hero motion

The hero uses stationary background markings, blue lane geometry and a separate Volt trajectory. Desktop runs a short entrance and moves the lanes, trajectory, PLAY typography and athlete artwork at different rates through the existing scroll timeline. Mobile uses a single shallow lane transform. Reduced motion and browsers without scroll timelines show the complete composition without scroll-linked movement.

The decorative PLAY lettering uses the existing display typeface, a theme-specific blue fill and a restrained edge and depth shadow. The approved photograph treatment, meaningful headline breaks, visible controls, weighted easing and native scroll remain part of the composition.
