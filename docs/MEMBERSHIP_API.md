# Membership catalogue API · Phase 3A–B

These same-origin public JSON routes use the published catalogue. They expose no customer data. Current plans at a published venue and global plans are visible. Passing `venue` includes global plans and plans scoped to that published venue. Synthetic records are visible only in the isolated local environment.

| Method and path | Contract |
| --- | --- |
| `GET /api/v1/membership-plans/` | Returns `{ plans, count, next, previous }` ordered by `displayOrder` then `slug`. Supports `venue`, `limit` (default 24, maximum 50) and `offset`. |
| `GET /api/v1/membership-plans/{slug}/` | Returns the current public version using the same plan object as the list. Supports the optional `venue` filter. |

Malformed venue filters return HTTP 400 with field errors. Unknown or private venues and missing, draft-only or retired-only plans return 404 with `{ detail }`. The routes are read-only and successful responses use `Cache-Control: no-store`.

| Plan fields | Meaning |
| --- | --- |
| `slug`, `version` | Stable plan identifier and positive version number. Keep both when comparing quoted terms. |
| `name`, `tier`, `summary`, `description`, `displayOrder` | Published version copy and sort order. New plan tiers may use the same visual presets. |
| `appearance` | `titanium-silver`, `championship-gold` or `velocity-blue`. Map to approved SportSync visual tokens. |
| `publishedAt`, `isSynthetic` | UTC publication time and demo-data indicator. Label synthetic prices as provisional demonstration prices. |
| `scope` | `{ type: "global", venue: null }` or `{ type: "venue", venue: { slug, name } }`. |
| `availability` | `acceptsNewPurchases` describes whether the current version is configured for offers. `checkoutEnabled` is true only for an eligible synthetic offer in the isolated environment with an applicable published synthetic tax profile. The `venue` query takes precedence for a global plan. Creation rechecks eligibility and freezes the published price. |
| `prices` | `{ interval, currency, amountMinor }[]`. Intervals are `monthly` and `annual`. INR amounts are integer paise. Display the server-provided amount for the chosen interval. |
| `benefits` | Ordered `{ kind, status, name, description, discountBps }[]`. Descriptive and planned are the only current states. `discountBps` is an integer for planned discounts and null for other benefits. |

Card Spread compares published prices and benefits and identifies plans by slug and version. Scroll Stack presents published benefit copy and status. The future Depth Card needs a separate authenticated membership and pass contract driven by verified activation and current validity. [API fixtures](fixtures/membership-api.json) · [Architecture and commercial boundaries](MEMBERSHIP_ARCHITECTURE.md)

Phase 3C–D displays published synthetic prices as provisional totals under the faculty’s tax-inclusive convention. Every displayed amount has the adjacent disclosure **Inclusive of all applicable taxes (including GST)**. The API currently provides interval, currency and amount only. Published terms remain immutable. The public frontend withholds non-demo price amounts until the API can provide verified tax treatment. Annual savings use 12 times the monthly total minus the annual total in integer paise.
