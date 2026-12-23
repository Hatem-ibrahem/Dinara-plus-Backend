# Dinara+ API

Base URL: `https://<backend>.vercel.app/api/v1` (local: `http://localhost:8000/api/v1`). Live Swagger UI: `/docs`.

## Envelope
Success: `{"success": true, "message": "...", "data": ..., "meta": {"page","page_size","total","total_pages"}}`
Error: `{"success": false, "message": "...", "code": "...", "data": null, "errors": [{"field","message"}]}` (`errors` only on 422).
The CSV report export is the one non-JSON response.

## Authentication flow (Supabase Auth only, no second user system)
1. `POST /auth/register` or `POST /auth/login` returns `session.access_token` and `refresh_token`.
2. Send `Authorization: Bearer <access_token>`. The API verifies signature, expiry, audience and issuer, then reads the role from `profiles`; a role sent by the client is never trusted.
3. On 401 call `POST /auth/refresh`.
4. Email confirmation: if enabled in Supabase, `session` is null and `email_confirmation_required` is true.
5. Password reset: `forgot-password` emails a link to your redirect URL with `#access_token=...&type=recovery`; post that token to `reset-password`.
6. Logout revokes refresh tokens. An issued access token stays valid until it expires (usually 1 hour).

## Frontend integration guide
The current frontend has **no API calls**: every screen reads `mockData.ts` / `AppContext`. It must be wired up (data only, no design change).
1. Copy `frontend_integration/api.ts` to `src/lib/api.ts`; set `VITE_API_URL=https://<backend>/api/v1`.
2. Add the frontend origin to `ALLOWED_ORIGINS`.
3. Replace mock sources screen by screen:

| Screen / mock | Calls |
|---|---|
| Home | `/stats`, `/sectors`, `/factories?featured=true`, `/listings?featured=true` |
| Search results, Marketplace | `/listings` (`q, sector[], governorate[], unit[], kind, verified, sale_mode, max_moq, sort, page`), `/filters` |
| Product details | `/listings/{id}`, `/listings/{id}/similar`, `POST /threads` |
| Factory directory / profile | `/factories`, `/factories/{id}` |
| Create RFQ | `uploadFile(f,'rfq_attachment')`, `POST /rfqs` (`status: draft\|open`) |
| Quotations | `/rfqs/{id}`, `/rfqs/{id}/quotes`, `/quotes/{id}/accept\|reject\|negotiate` |
| Contract manufacturing / suggested | `POST /oem-requests`, `/oem-requests/{id}/matches`, `.../request-quote` |
| Production capacity | `/capacities`, `/capacities/stats`, `POST /capacities/{id}/bookings` |
| Waste market | `/scrap`, `POST /scrap`, `POST /scrap/{id}/orders` |
| Auth | `/auth/register`, `/auth/login` |
| User dashboard | `/dashboard?mode=buyer\|factory`, `/orders`, `/quotes`, `/notifications` |
| Admin | `/admin/overview`, `/admin/verifications`, `/admin/content/activity`, `/admin/reports/export`, `/admin/notifications` |
| Messages | `/threads?tab=all\|negotiating\|unread`, `/threads/{id}`, messages, agreement, purchase-order, close |
| Footer / consultant / sales buttons | `POST /support` (topic `contact\|sales\|industrial_consultant`) |

4. Field mapping (mock → API): IDs are UUIDs, not slugs such as `nile-plastics`. `name.ar` → `name_ar` / `title_ar` (content is stored in Arabic; `name_en` is optional). `price` → `indicative_price`, `availableQty` → `available_qty`, `pricingTiers` → `price_tiers`, `specs` → `technical_specs`, `leadTimeDays` → `lead_time_days_min/max`, role `oem` → `oem_client` (register accepts both), supplier type `direct` → `direct_factory`, quote status `pending` → `submitted`.

## Feature map (screenshot → tables → permissions)
| # | Screen | Tables | Permission |
|---|---|---|---|
| 1 | Home | sectors, organizations, listings | public |
| 2 | Search results | listings, organizations | public |
| 3 | Factory directory | organizations, sectors | public |
| 4 | Factory profile | organizations, factory_machines, listings | public; contact needs org |
| 5 | Product details | listings, price_tiers, media, storage_assets | public; owner edits |
| 6 | Materials marketplace | listings | public |
| 7 | Create RFQ | rfqs, storage_assets | signed in |
| 8 | Quotations | rfq_quotes, orders | RFQ owner; verified sellers quote |
| 9 | OEM request | oem_requests | signed in |
| 10 | Suggested factories | oem_factory_matches, threads | request owner |
| 11 | Capacity | production_capacities, capacity_bookings | public read; sellers write |
| 12 | Waste | scrap_listings, scrap_orders | public read; sellers write |
| 13 | Register / login | auth.users, profiles, organizations | public |
| 14 | User dashboard | orders, rfqs, quotes, notifications | signed in |
| 15 | Admin | factory_verifications, profiles, audit_logs | admin |
| 16 | Messages | negotiation_threads, messages, thread_reads, orders | thread parties |

## Assumptions and behaviour not obvious from the screens
- Sellers = `factory` and `supplier` organisations; only verified ones can quote.
- A user acts for one organisation; issuing purchase orders and messaging require one.
- No online payment: an order starts `pending_payment`; the supplier confirms offline payment by moving it to `in_production`.
- Agreement: terms from the supplier are ready for approval; terms from the buyer need the supplier's `agreement/confirm` first. **The messages screen has no confirm button**, so the supplier side needs one.
- Buttons present on the screens without backend work: phone call (use `counterparty.phone`), language toggle.
- Screenshot data such as "94% satisfaction" or month-over-month growth has no real source and is not faked; the API returns only values computed from records.
- Screenshots show both EGP and SAR; records default to EGP and totals are grouped by currency.
- Admin export is CSV.
