# Phase 00 · Design system and brand audit

The [source tokens](../../../frontend/src/styles/tokens.css), [role classes](../../../frontend/src/styles/typography.css), [base styles](../../../frontend/src/styles/base.css) and [DESIGN](../../../DESIGN.md) define the approved Velocity Blue system. The rendered homepage uses the existing palette and the dark photographic model regardless of interface theme.

| Area | Current definitions |
| --- | --- |
| Dark layers | Midnight Arena #070B14, Deep Stadium #101827, Elevated Stadium #18243A; Titanium White #F4F7FC, Steel Grey #94A3B8; Arena Border #243247. Electric Blue #397BFF primary, Ice Cyan #55E6F2 link/emphasis/focus. Dark solid primary text #070B14. |
| Light layers | Glacier White #F5F7FC, Pure White #FFFFFF, Frost Blue #E8EFFA; Midnight Ink #0F172A, Slate Grey #475569; Silver Border #D6DFEC. Velocity Blue #1D4ED8 links/actions, Deep Cyan #0E7490 secondary brand. Light solid primary text #FFFFFF. |
| Semantic variants | Separate action hover/pressed/disabled, selected, focus, input, tooltip/dialog, success/warning/danger/info, chart and control-boundary roles. Dark uses cyan plus dark backing for focus; light resolves to blue plus white. Photography uses shared dark scrims and photo focus. [Theme mapping](../../../frontend/src/styles/tokens.css#L145) |
| Typography | Barlow Condensed editorial/brand, Inter Variable UI, IBM Plex Mono metadata. Display XL clamp 4.3–10rem with .83 leading, LG 3.55–8.5rem/.92, MD 2.65–5.25rem/.94, H2 2.4–4.8rem/.96, H3 1.75–3.125rem/.98. Display weight 800, H2/H3 700, label .875rem/650, action 750, body 1rem/1.55. Display tracking −.018em, heading −.01em, eyebrow .105em, metadata .025em. Mobile overrides further adjust size roles. [Type token scale](../../../frontend/src/styles/tokens.css#L20) |
| Geometry | Page cap 87rem, gutter clamp(1rem, 4.6vw, 5rem), spacing .25/.5/.75/1/1.5/2/3/4.5/6rem. Radii .35/.65rem and 1/2 px borders. Focus offset 4 px and two-tone focus backing. |
| Elevation and graphics | Dark surface 0 12px 25px black at 16%, overlay 0 18px 45px black at 34%, light equivalents use ink at 7% and 16%. Stacking 0/1/5/10/20/30. Dedicated photo gradients and scrims at wide and small widths. |
| Motion | 160 ms interaction, 620 ms section, 550 ms photo, 32 s ticker and 340 ms brand reveal. Eases cubic-bezier(.2,.65,.25,1) and (.16,1,.3,1). Component choreography has its own timing. |
| Breakpoints and theme | Tokens at 650/365, public base at 1100/900/650/365, hero/layout at 1024/900/760/650/420, guide at 730/440. [HTML boot](../../../frontend/index.html) resolves stored theme/system before hydration; [ThemeControl](../../../frontend/src/components/ThemeControl.tsx) updates the live preference. |

Keep semantic separation, two-tone focus, native form affordances, restrained accent use and strong typography. Refine vertical rhythm with heading/prose pairings, reserve headline-scale roles for key moments, and verify actual photo scrims in both themes. Dark and light have different boundary strengths and text contrast on raised surfaces. Prior ratios in DESIGN are historical; current axe manual results are listed in the UX report. Consolidate overlapping nav/section styles in base, experience and home. Audit raw cursor z-index 9, the hardcoded blue spotlight tint and box-shadow in experience/home against tokens where reused. Preserve localized scrims where composition requires them.

## Brand inventory and evaluation

- [Brand.tsx](../../../frontend/src/components/Brand.tsx) and [brand.css](../../../frontend/src/components/brand.css) provide navigation, compact, primary, wordmark and footer variants. Brand is visible in public chrome, account/auth entry points and development specimen. Theme and monochrome tones share one forward S lane geometry. The lockup uses italic condensed type, distinct SPORT/SYNC colors, and a spaced accessible name. The sports-neutral track concept works for the full collection.
- [favicon.svg](../../../frontend/public/favicon.svg) is the reusable 64-unit symbol and CSS mask. [apple-touch-icon.png](../../../frontend/public/apple-touch-icon.png) is the 180 px derived browser/app icon. No separate raster wordmark or installed app icon system surfaced. [BrandSpecimen](../../../frontend/src/pages/BrandSpecimen.tsx) provides the variant and size baseline.
- The mark and wordmark are distinguishable at rendered 1920 and 320 header sizes. Small browser icon legibility, touch-icon rendering and cross-theme variant tests are historical evidence or source-only for this audit. The mark can animate along its lanes with a readable static endpoint. Avoid compressing the SYNC wordmark to free nav room. Keep approved tagline TRAIN. COMPETE. EXCEL. and current Athlete’s Operating System positioning. “Everything that connects the game” is a strategic narrative line for review.

## Original identity directions

| Direction | Treatment and use |
| --- | --- |
| Velocity Lane | Preserve the synchronized S as master mark. Use variable lane width around imagery, panels and motion states. Fits editorial and daily navigation, with simple monochrome fallback. |
| Club Coordinates | Keep master mark and place structured lane coordinates, direction arrows and date/time data in operational contexts. The UI typography remains readable at dashboard density and decorative marks have no semantic burden. |
| Linked Lanes | Preserve the mark and build a family of intersecting routes for discover, book, train and participate. Recognizable platform motif for ecosystem storytelling and multi-sport campaign media. Keep the base icon simple at small sizes. |

Recommend Velocity Lane as the identity foundation and Linked Lanes as public editorial geometry. Across placements, show women and men naturally, with a mix of adult ages, abilities, backgrounds, settings and levels. Separate sports subjects from club claims through clear illustrative labeling and credits. Provide an image-independent text path through the experience.
