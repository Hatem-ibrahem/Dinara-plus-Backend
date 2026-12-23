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


## Endpoint reference

`*` = required. Errors listed per endpoint use the error envelope above.


## Admin


### GET `/api/v1/admin/overview`

Overview

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Possible errors: 401, 403, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"factories": 4, "users": 8, "pending_verifications": 0, "active_listings": 0, "open_rfqs": 0, "open_oem_requests": 0, "rfq_completion_percent": 0, "oem_active_percent": 0, "factory_verification_percent": 50, "average_verification_hours": null, "order_value_by_currency": {}}}
```

### GET `/api/v1/admin/verifications`

Verifications

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `status` (query): pending \| approved \| rejected \| needs_revision, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "340dd5fb-6d4c-4115-ba55-59763912400b", "organization_id": "cedf5d74-63ff-4b9c-a73d-00ce7951de19", "submitted_by": "037ccf4b-5ba4-4025-81cd-73e4532aab60", "status": "pending", "document_asset_ids": ["960861f2-8e7a-4067-961e-7f0e08ffb76b"], "reviewer_id": null, "review_notes": null, "submitted_at": "2026-12-23T01:13:24.139532+00:00", "reviewed_at": null, "created_at": "2026-12-23T01:13:24.139532+00:00", "updated_at": "2026-12-23T01:13:24.139532+00:00", "organization": "{…}", "documents": ["{…}"]}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### POST `/api/v1/admin/verifications/{verification_id}/{decision}`

Decide

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `verification_id*` (path): uuid, `decision*` (path): approve \| reject \| needs-revision
- Body (application/json): `review_notes`: string
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "340dd5fb-6d4c-4115-ba55-59763912400b", "status": "approved"}}
```

### GET `/api/v1/admin/users`

Users

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `q` (query): string, `role` (query): string, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "da9dc73f-d956-48fd-bf4b-d350019351b9", "full_name": "Tester", "email": "701becbb@example.com", "phone": "01000000000", "role": "buyer", "account_status": "suspended", "preferred_locale": "ar", "created_at": "2026-12-23T01:13:14.004448+00:00", "updated_at": "2026-12-23T01:13:14.074664+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 2, "total_pages": 1}}
```

### PATCH `/api/v1/admin/users/{user_id}`

Patch User

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `user_id*` (path): uuid
- Body (application/json): `account_status`: active \| pending_verification \| suspended, `role`: buyer \| factory \| supplier \| oem_client \| admin
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "046eb93e-54e3-4034-828d-b494321c0eae", "full_name": "Tester", "email": "5d013e2d@example.com", "phone": "01000000000", "role": "buyer", "account_status": "suspended", "preferred_locale": "ar", "created_at": "2026-12-23T01:13:24.691186+00:00", "updated_at": "2026-12-23T01:13:24.791985+00:00"}}
```

### GET `/api/v1/admin/organizations`

Organizations

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `q` (query): string, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "d58e2e48-304a-414c-a80f-e6ae41879914", "owner_user_id": "046eb93e-54e3-4034-828d-b494321c0eae", "name_ar": "u", "name_en": null, "org_type": "buyer", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": null, "address": null, "phone": "01000000000", "email": "5d013e2d@example.com", "commercial_registry": null, "industrial_registry": null}], "meta": {"page": 1, "page_size": 12, "total": 9, "total_pages": 1}}
```

### PATCH `/api/v1/admin/organizations/{org_id}`

Patch Org

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `org_id*` (path): uuid
- Body (application/json): `is_featured`: boolean, `is_verified`: boolean
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "cedf5d74-63ff-4b9c-a73d-00ce7951de19", "owner_user_id": "037ccf4b-5ba4-4025-81cd-73e4532aab60", "name_ar": "مصنع جديد", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": null, "address": null, "phone": "01000000000", "email": "5b21feb9@example.com", "commercial_registry": null, "industrial_registry": "IND-1"}}
```

### GET `/api/v1/admin/content/{kind}`

Content

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `kind*` (path): listings \| scrap \| rfqs \| oem \| orders \| support \| activity, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "63e91409-2052-445d-8787-3e4fe09999c9", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "listing_kind": "finished_product", "sku": null, "title_ar": "مؤقت", "description_ar": null, "sale_mode": "all", "unit": "قطعة", "moq": 500.0, "available_qty": null, "indicative_price": 85.0, "currency_code": "EGP", "lead_time_days_min": null}], "meta": {"page": 1, "page_size": 12, "total": 2, "total_pages": 1}}
```

### POST `/api/v1/admin/content/{kind}/{item_id}/deactivate`

Deactivate

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Parameters: `kind*` (path): listings \| scrap, `item_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم الإيقاف", "data": null}
```

### POST `/api/v1/admin/notifications`

Broadcast

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Body (application/json): `title_ar*`: string, `body_ar`: string, `role`: buyer \| factory \| supplier \| oem_client
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"recipients": 7}}
```

### GET `/api/v1/admin/reports/export`

Export

- Auth: Admin token; header `Authorization: Bearer <access_token>`
- Possible errors: 401, 403, 500

## Auth


### POST `/api/v1/auth/register`

Register

- Auth: Public
- Body (application/json): `account_type*`: factory \| supplier \| buyer \| oem \| oem_client, `company_name*`: string, `contact_name*`: string, `email*`: email, `phone*`: string, `password*`: string, `governorate*`: string, `industrial_registry`: string, `sector_id`: uuid, `accept_terms*`: True
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "تم إنشاء الحساب", "data": {"user_id": "781dca54-d5e1-43a9-b058-08f703b295ac", "organization_id": "f4383a9a-be53-46c5-b72f-090d5225c732", "session": {"access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ…", "refresh_token": "r", "expires_in": 3600, "token_type": "bearer"}, "email_confirmation_required": false}}
```

### POST `/api/v1/auth/login`

Login

- Auth: Public
- Body (application/json): `email*`: email, `password*`: string
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "تم تسجيل الدخول", "data": {"session": {"access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ…", "refresh_token": "r", "expires_in": 3600, "token_type": "bearer"}, "user": {"id": "781dca54-d5e1-43a9-b058-08f703b295ac", "full_name": "Tester", "email": "328c741f@example.com", "phone": "01000000000", "role": "factory", "account_status": "active", "preferred_locale": "ar", "created_at": "2026-12-23T01:13:13.001203+00:00", "updated_at": "2026-12-23T01:13:12.977609+00:00"}}}
```

### POST `/api/v1/auth/refresh`

Refresh

- Auth: Public
- Body (application/json): `refresh_token*`: string
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"access_token": "new", "refresh_token": "r2", "expires_in": 3600, "token_type": "bearer"}}
```

### POST `/api/v1/auth/logout`

Logout

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Possible errors: 400, 401, 403, 409, 429, 500

```json
{"success": true, "message": "تم تسجيل الخروج", "data": null}
```

### POST `/api/v1/auth/forgot-password`

Forgot

- Auth: Public
- Body (application/json): `email*`: email
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "إذا كان البريد مسجلاً فسيصلك رابط إعادة التعيين", "data": null}
```

### POST `/api/v1/auth/resend-verification`

Resend

- Auth: Public
- Body (application/json): `email*`: email
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "إذا كان الحساب بانتظار التأكيد فسيصلك البريد", "data": null}
```

### POST `/api/v1/auth/reset-password`

Reset

- Auth: Public
- Body (application/json): `access_token*`: string, `new_password*`: string
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "تم تغيير كلمة المرور", "data": null}
```

### POST `/api/v1/auth/change-password`

Change

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `current_password*`: string, `new_password*`: string
- Possible errors: 400, 401, 403, 409, 422, 429, 500

```json
{"success": true, "message": "تم تغيير كلمة المرور", "data": null}
```

### GET `/api/v1/auth/me`

Me

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Possible errors: 401, 403, 429, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"profile": {"id": "781dca54-d5e1-43a9-b058-08f703b295ac", "full_name": "Tester", "email": "328c741f@example.com", "phone": "01000000000", "role": "factory", "account_status": "active", "preferred_locale": "ar", "created_at": "2026-12-23T01:13:13.001203+00:00", "updated_at": "2026-12-23T01:13:12.977609+00:00"}, "organization": {"id": "f4383a9a-be53-46c5-b72f-090d5225c732", "owner_user_id": "781dca54-d5e1-43a9-b058-08f703b295ac", "name_ar": "مصنع الاختبار", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": null, "address": null, "phone": "01000000000", "email": "328c741f@example.com", "commercial_registry": null, "industrial_registry": "IND-1"}}}
```

### PATCH `/api/v1/auth/me`

Update Me

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `full_name`: string, `phone`: string, `preferred_locale`: ar \| en
- Possible errors: 400, 401, 403, 409, 422, 429, 500

```json
{"success": true, "message": "تم تحديث الملف الشخصي", "data": {"profile": {"id": "781dca54-d5e1-43a9-b058-08f703b295ac", "full_name": "اسم جديد", "email": "328c741f@example.com", "phone": "01000000000", "role": "factory", "account_status": "active", "preferred_locale": "en", "created_at": "2026-12-23T01:13:13.001203+00:00", "updated_at": "2026-12-23T01:13:13.162803+00:00"}, "organization": {"id": "f4383a9a-be53-46c5-b72f-090d5225c732", "owner_user_id": "781dca54-d5e1-43a9-b058-08f703b295ac", "name_ar": "مصنع الاختبار", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": null, "address": null, "phone": "01000000000", "email": "328c741f@example.com", "commercial_registry": null, "industrial_registry": "IND-1"}}}
```

## Contract Manufacturing


### POST `/api/v1/oem-requests`

Create

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `product_name_ar*`: string, `sector_id*`: uuid, `technical_specs_ar*`: string, `quantity*`: number, `unit`: string, `expected_delivery_date*`: date, `required_materials_ar*`: string, `prototype_required`: boolean, `nda_required`: boolean, `custom_branding`: boolean, `lab_qc_required`: boolean, `additional_notes_ar`: string, `target_budget`: number, `attachment_asset_ids`: uuid[]
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تم إرسال طلب التصنيع", "data": {"id": "c94c91df-f8f3-4671-addb-fb9696ffdf43", "request_code": "OEM-2026-1003", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "product_name_ar": "عبوة خاصة", "technical_specs_ar": "حقن بلاستيك HDPE", "quantity": 5000.0, "unit": "unit", "expected_delivery_date": "2027-01-22", "required_materials_ar": "بلاستيك HDPE", "prototype_required": false, "nda_required": true, "custom_branding": false}}
```

### GET `/api/v1/oem-requests`

Mine

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "c94c91df-f8f3-4671-addb-fb9696ffdf43", "request_code": "OEM-2026-1003", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "product_name_ar": "عبوة خاصة", "technical_specs_ar": "حقن بلاستيك HDPE", "quantity": 5000.0, "unit": "unit", "expected_delivery_date": "2027-01-22", "required_materials_ar": "بلاستيك HDPE", "prototype_required": false, "nda_required": true, "custom_branding": false}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### GET `/api/v1/oem-requests/{request_id}`

Detail

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `request_id*` (path): uuid
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "c94c91df-f8f3-4671-addb-fb9696ffdf43", "request_code": "OEM-2026-1003", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "product_name_ar": "عبوة خاصة", "technical_specs_ar": "حقن بلاستيك HDPE", "quantity": 5000.0, "unit": "unit", "expected_delivery_date": "2027-01-22", "required_materials_ar": "بلاستيك HDPE", "prototype_required": false, "nda_required": true, "custom_branding": false}}
```

### PATCH `/api/v1/oem-requests/{request_id}`

Update

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `request_id*` (path): uuid
- Body (application/json): `product_name_ar`: string, `sector_id`: uuid, `technical_specs_ar`: string, `quantity`: number, `unit`: string, `expected_delivery_date`: date, `required_materials_ar`: string, `prototype_required`: boolean, `nda_required`: boolean, `custom_branding`: boolean, `lab_qc_required`: boolean, `additional_notes_ar`: string, `target_budget`: number, `attachment_asset_ids`: uuid[]
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "c94c91df-f8f3-4671-addb-fb9696ffdf43", "request_code": "OEM-2026-1003", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "product_name_ar": "عبوة خاصة", "technical_specs_ar": "حقن بلاستيك HDPE", "quantity": 6000.0, "unit": "unit", "expected_delivery_date": "2027-01-22", "required_materials_ar": "بلاستيك HDPE", "prototype_required": false, "nda_required": true, "custom_branding": false}}
```

### GET `/api/v1/oem-requests/{request_id}/matches`

Matches

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `request_id*` (path): uuid, `zone` (query): string
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "362dfb78-c8d4-4bb9-b3b7-b7272202ef75", "oem_request_id": "c94c91df-f8f3-4671-addb-fb9696ffdf43", "factory_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "match_score": 100.0, "match_summary_ar": "نفس القطاع الصناعي • توافق في: hdpe، بلا…", "estimated_days_min": null, "estimated_days_max": null, "created_at": "2026-12-23T01:13:22.919868+00:00", "factory": "{…}"}]}
```

### POST `/api/v1/oem-requests/{request_id}/matches/refresh`

Refresh

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `request_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"matches_count": 2}}
```

### POST `/api/v1/oem-requests/{request_id}/matches/{factory_id}/request-quote`

Request Quote

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `request_id*` (path): uuid, `factory_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"thread_id": "5e19fddc-5c6b-4226-9d14-0e6ffba10bd5"}}
```

## Factories & Organizations


### GET `/api/v1/factories`

Factories

- Auth: Public
- Parameters: `q` (query): string, `sector` (query): string[], `governorate` (query): string[], `zone` (query): string[], `verified` (query): boolean, `featured` (query): boolean, `page` (query): integer, `page_size` (query): integer
- Possible errors: 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "name_ar": "مصنع النيل", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": "العاشر من رمضان", "address": null, "phone": "01000000000", "email": "488f00bc@example.com", "iso_certifications": ["ISO 9001"], "monthly_capacity_text": null, "moq_summary": null}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### GET `/api/v1/factories/{org_id}`

Factory

- Auth: Public
- Parameters: `org_id*` (path): uuid
- Possible errors: 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "name_ar": "مصنع النيل", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": "العاشر من رمضان", "address": null, "phone": "01000000000", "email": "488f00bc@example.com", "iso_certifications": ["ISO 9001"], "monthly_capacity_text": null, "moq_summary": null}}
```

### POST `/api/v1/organizations`

Create Org

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `org_type*`: factory \| supplier \| buyer \| oem_client, `name_ar*`: string, `governorate*`: string
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "7619b399-e263-4176-acf2-1cb9469fd288", "owner_user_id": "ee17a4c0-dabd-4f69-baab-d65e065fd3b3", "name_ar": "الإدارة", "name_en": null, "org_type": "buyer", "country_code": "EG", "currency_code": "EGP", "governorate": "القاهرة", "industrial_zone": null, "address": null, "phone": null, "email": null, "commercial_registry": null, "industrial_registry": null}}
```

### GET `/api/v1/organizations/me`

My Org

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Possible errors: 401, 403, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "owner_user_id": "810da00d-c01f-4409-8751-817a4dd0f8e9", "name_ar": "مصنع النيل", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": "العاشر من رمضان", "address": null, "phone": "01000000000", "email": "488f00bc@example.com", "commercial_registry": null, "industrial_registry": "IND-1"}}
```

### PATCH `/api/v1/organizations/me`

Patch Org

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `name_ar`: string, `name_en`: string, `governorate`: string, `industrial_zone`: string, `address`: string, `phone`: string, `email`: email, `commercial_registry`: string, `industrial_registry`: string, `iso_certifications`: string[], `monthly_capacity_text`: string, `moq_summary`: string, `lead_time_summary`: string, `about_ar`: string, `sector_id`: uuid, `working_hours_ar`: string, `cover_asset_id`: uuid, `activities`: Activity[], `response_time_hours`: integer
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "owner_user_id": "810da00d-c01f-4409-8751-817a4dd0f8e9", "name_ar": "مصنع النيل", "name_en": null, "org_type": "factory", "country_code": "EG", "currency_code": "EGP", "governorate": "الشرقية", "industrial_zone": "العاشر من رمضان", "address": null, "phone": "01000000000", "email": "488f00bc@example.com", "commercial_registry": null, "industrial_registry": "IND-1"}}
```

### POST `/api/v1/organizations/me/machines`

Add Machine

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `name_ar*`: string, `machine_type*`: string, `specs_ar`: string, `quantity`: integer
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "8b489cd2-55a9-42f8-aed9-bed5ca0cb18e", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "name_ar": "ماكينة حقن بلاستيك", "machine_type": "injection", "specs_ar": null, "quantity": 1, "created_at": "2026-12-23T01:13:14.498615+00:00", "updated_at": "2026-12-23T01:13:14.498615+00:00"}}
```

### PUT `/api/v1/organizations/me/machines/{machine_id}`

Edit Machine

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `machine_id*` (path): uuid
- Body (application/json): `name_ar*`: string, `machine_type*`: string, `specs_ar`: string, `quantity`: integer
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "8b489cd2-55a9-42f8-aed9-bed5ca0cb18e", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "name_ar": "ماكينة حقن", "machine_type": "injection", "specs_ar": null, "quantity": 2, "created_at": "2026-12-23T01:13:14.498615+00:00", "updated_at": "2026-12-23T01:13:14.558474+00:00"}}
```

### DELETE `/api/v1/organizations/me/machines/{machine_id}`

Delete Machine

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `machine_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم الحذف", "data": null}
```

### GET `/api/v1/organizations/me/verification`

My Verifications

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Possible errors: 401, 403, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "340dd5fb-6d4c-4115-ba55-59763912400b", "organization_id": "cedf5d74-63ff-4b9c-a73d-00ce7951de19", "submitted_by": "037ccf4b-5ba4-4025-81cd-73e4532aab60", "status": "pending", "document_asset_ids": ["960861f2-8e7a-4067-961e-7f0e08ffb76b"], "review_notes": null, "submitted_at": "2026-12-23T01:13:24.139532+00:00", "reviewed_at": null, "created_at": "2026-12-23T01:13:24.139532+00:00", "updated_at": "2026-12-23T01:13:24.139532+00:00"}]}
```

### POST `/api/v1/organizations/me/verification`

Submit Verification

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `document_asset_ids*`: uuid[]
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تم إرسال طلب التوثيق", "data": {"id": "340dd5fb-6d4c-4115-ba55-59763912400b", "organization_id": "cedf5d74-63ff-4b9c-a73d-00ce7951de19", "submitted_by": "037ccf4b-5ba4-4025-81cd-73e4532aab60", "status": "pending", "document_asset_ids": ["960861f2-8e7a-4067-961e-7f0e08ffb76b"], "reviewer_id": null, "review_notes": null, "submitted_at": "2026-12-23T01:13:24.139532+00:00", "reviewed_at": null, "created_at": "2026-12-23T01:13:24.139532+00:00", "updated_at": "2026-12-23T01:13:24.139532+00:00"}}
```

## Files


### POST `/api/v1/files/upload-url`

Step 1 of direct-to-Storage upload (required for files over 4 MB).

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `filename*`: string, `size*`: integer, `purpose*`: catalog_image \| rfq_attachment \| oem_attachment \| verification \| message_attachment
- Possible errors: 400, 401, 403, 409, 422, 429, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"upload_url": "http://sb.test/upload/private-docs/79449…", "object_path": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda/rfq…", "content_type": "application/pdf", "method": "PUT"}}
```

### POST `/api/v1/files/complete`

Step 2: verify what was really stored, then register it.

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `object_path*`: string, `filename*`: string, `purpose*`: catalog_image \| rfq_attachment \| oem_attachment \| verification \| message_attachment
- Possible errors: 400, 401, 403, 409, 422, 429, 500

```json
{"success": true, "message": "تم رفع الملف", "data": {"id": "f19efe96-4a20-4cd5-bba7-9f2c35819551", "owner_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "organization_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "bucket_kind": "private_docs", "bucket_name": "private-docs", "object_path": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda/rfq…", "original_filename": "d.pdf", "mime_type": "application/pdf", "file_size_bytes": 109, "is_confidential": true, "created_at": "2026-12-23T01:13:16.794983+00:00", "url": null}}
```

### POST `/api/v1/files`

Direct

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (multipart/form-data): `purpose*`: string, `file*`: binary
- Possible errors: 400, 401, 403, 409, 422, 429, 500

```json
{"success": true, "message": "تم رفع الملف", "data": {"id": "0864118b-445a-4481-a171-811c8447a0dd", "owner_user_id": "810da00d-c01f-4409-8751-817a4dd0f8e9", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "bucket_kind": "public_catalog", "bucket_name": "public-catalog", "object_path": "810da00d-c01f-4409-8751-817a4dd0f8e9/cat…", "original_filename": "c.png", "mime_type": "image/png", "file_size_bytes": 108, "is_confidential": false, "created_at": "2026-12-23T01:13:14.308503+00:00", "url": "http://sb.test/public/public-catalog/810…"}}
```

### GET `/api/v1/files/{asset_id}/url`

Url

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `asset_id*` (path): uuid
- Possible errors: 401, 403, 404, 422, 429, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"url": "http://sb.test/signed/private-docs/79449…", "expires_in": 300}}
```

### DELETE `/api/v1/files/{asset_id}`

Delete

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `asset_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 429, 500

```json
{"success": true, "message": "تم الحذف", "data": null}
```

## Health


### GET `/`

Root

- Auth: Public
- Possible errors: 500

```json
{"success": true, "message": "Dinara+ API", "data": {"docs": "/docs"}}
```

### GET `/api/v1/health`

Health

- Auth: Public
- Possible errors: 500

```json
{"success": true, "message": "ok", "data": {"database": "up"}}
```

## Industrial Waste


### GET `/api/v1/scrap`

List Scrap

- Auth: Public
- Parameters: `category` (query): string, `governorate` (query): string, `min_price` (query): number, `max_price` (query): number, `negotiable` (query): boolean, `page` (query): integer, `page_size` (query): integer
- Possible errors: 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "24c1b1e2-2d53-4459-81f5-0a5a9f2729d2", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "waste_category": "plastic", "title_ar": "هالك", "specs_ar": "مجروش", "available_qty": 8.0, "unit": "ton", "price_per_unit": 29500.0, "currency_code": "EGP", "is_negotiable": false, "is_lab_verified": false, "governorate": "الجيزة", "is_active": true, "created_at": "2026-12-23T01:13:17.942048+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### POST `/api/v1/scrap`

Create

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `waste_category*`: plastic \| metals \| paper \| wood \| textile \| other, `title_ar*`: string, `specs_ar*`: string, `available_qty*`: number, `unit`: string, `price_per_unit`: number, `is_negotiable`: boolean, `governorate*`: string
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت إضافة المخلفات", "data": {"id": "24c1b1e2-2d53-4459-81f5-0a5a9f2729d2", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "waste_category": "plastic", "title_ar": "هالك HDPE", "specs_ar": "مجروش", "available_qty": 8.0, "unit": "ton", "price_per_unit": 29500.0, "currency_code": "EGP", "is_negotiable": false, "is_lab_verified": false, "governorate": "الجيزة", "is_active": true, "created_at": "2026-12-23T01:13:17.942048+00:00"}}
```

### PATCH `/api/v1/scrap/{scrap_id}`

Update

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `scrap_id*` (path): uuid
- Body (application/json): `title_ar`: string, `specs_ar`: string, `available_qty`: number, `price_per_unit`: number, `is_negotiable`: boolean, `governorate`: string, `is_active`: boolean
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "24c1b1e2-2d53-4459-81f5-0a5a9f2729d2", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "waste_category": "plastic", "title_ar": "هالك", "specs_ar": "مجروش", "available_qty": 8.0, "unit": "ton", "price_per_unit": 29500.0, "currency_code": "EGP", "is_negotiable": false, "is_lab_verified": false, "governorate": "الجيزة", "is_active": true, "created_at": "2026-12-23T01:13:17.942048+00:00"}}
```

### DELETE `/api/v1/scrap/{scrap_id}`

Remove

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `scrap_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم الإيقاف", "data": null}
```

### POST `/api/v1/scrap/{scrap_id}/orders`

Order

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `scrap_id*` (path): uuid
- Body (application/json): `quantity*`: number, `offered_price_per_unit`: number
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إرسال طلب الشراء", "data": {"id": "4135803a-44c0-4838-ad25-dd00cebdeb31", "scrap_listing_id": "24c1b1e2-2d53-4459-81f5-0a5a9f2729d2", "buyer_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "quantity": 8.0, "offered_price_per_unit": 29500.0, "status": "requested", "created_at": "2026-12-23T01:13:18.235298+00:00"}}
```

### GET `/api/v1/scrap-orders`

Orders

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `direction` (query): sent \| incoming, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "4135803a-44c0-4838-ad25-dd00cebdeb31", "scrap_listing_id": "24c1b1e2-2d53-4459-81f5-0a5a9f2729d2", "buyer_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "quantity": 8.0, "offered_price_per_unit": 29500.0, "status": "accepted", "created_at": "2026-12-23T01:13:18.235298+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### PATCH `/api/v1/scrap-orders/{order_id}`

Status

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `order_id*` (path): uuid
- Body (application/json): `status*`: accepted \| rejected \| cancelled \| completed
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "4135803a-44c0-4838-ad25-dd00cebdeb31", "scrap_listing_id": "24c1b1e2-2d53-4459-81f5-0a5a9f2729d2", "buyer_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "quantity": 8.0, "offered_price_per_unit": 29500.0, "status": "accepted", "created_at": "2026-12-23T01:13:18.235298+00:00"}}
```

## Messages & Negotiation


### GET `/api/v1/threads`

Threads

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `tab` (query): all \| negotiating \| unread, `status` (query): open \| negotiating \| preliminary_agreement \| converted_to_po \| closed, `q` (query): string, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "88998ce1-6e15-4fbe-9b96-eae677d5604c", "rfq_id": null, "quote_id": null, "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "subject_ar": "ألواح", "agreed_amount": null, "agreed_qty": null, "agreed_unit": null, "agreed_lead_time_days": null, "payment_terms": null, "currency_code": "EGP", "status": "open", "created_at": "2026-12-23T01:13:21.654797+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### POST `/api/v1/threads`

The caller is the buyer side; the target is a factory or supplier.

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `organization_id*`: uuid, `subject_ar*`: string, `message*`: string
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "88998ce1-6e15-4fbe-9b96-eae677d5604c", "rfq_id": null, "quote_id": null, "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "subject_ar": "ألواح", "agreed_amount": null, "agreed_qty": null, "agreed_unit": null, "agreed_lead_time_days": null, "payment_terms": null, "currency_code": "EGP", "status": "open", "created_at": "2026-12-23T01:13:21.654797+00:00"}}
```

### GET `/api/v1/threads/{thread_id}`

Detail

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `thread_id*` (path): uuid
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "f1e94763-917b-4704-9f64-252a1c957b37", "rfq_id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "quote_id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "subject_ar": "عبوات 20 لتر", "agreed_amount": 212500.0, "agreed_qty": 5000.0, "agreed_unit": "قطعة", "agreed_lead_time_days": 10, "payment_terms": "net30", "currency_code": "EGP", "status": "preliminary_agreement", "created_at": "2026-12-23T01:13:19.965120+00:00"}}
```

### POST `/api/v1/threads/{thread_id}/messages`

Send

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `thread_id*` (path): uuid
- Body (application/json): `body*`: string, `attachment_asset_ids`: uuid[]
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "1688bfd0-d5ad-496b-9733-88cbac75fa78", "thread_id": "88998ce1-6e15-4fbe-9b96-eae677d5604c", "sender_user_id": "acda3360-936c-42fd-8f34-fd0fb6860fcf", "sender_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "body": "العرض", "attachment_asset_ids": ["91428f48-4848-4178-9e75-e13b269ab310"], "created_at": "2026-12-23T01:13:22.099054+00:00"}}
```

### PUT `/api/v1/threads/{thread_id}/agreement`

Terms set by the supplier are ready to approve; terms set by the buyer wait for the supplier.

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `thread_id*` (path): uuid
- Body (application/json): `agreed_amount*`: number, `agreed_qty*`: number, `agreed_unit*`: string, `agreed_lead_time_days*`: integer, `payment_terms*`: string
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "88998ce1-6e15-4fbe-9b96-eae677d5604c", "rfq_id": null, "quote_id": null, "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "subject_ar": "ألواح", "agreed_amount": 142500.0, "agreed_qty": 50.0, "agreed_unit": "طن", "agreed_lead_time_days": 10, "payment_terms": "30/70", "currency_code": "EGP", "status": "negotiating", "created_at": "2026-12-23T01:13:21.654797+00:00"}}
```

### POST `/api/v1/threads/{thread_id}/agreement/confirm`

Confirm

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `thread_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "88998ce1-6e15-4fbe-9b96-eae677d5604c", "rfq_id": null, "quote_id": null, "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "subject_ar": "ألواح", "agreed_amount": 142500.0, "agreed_qty": 50.0, "agreed_unit": "طن", "agreed_lead_time_days": 10, "payment_terms": "30/70", "currency_code": "EGP", "status": "preliminary_agreement", "created_at": "2026-12-23T01:13:21.654797+00:00"}}
```

### POST `/api/v1/threads/{thread_id}/purchase-order`

Purchase Order

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `thread_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إصدار أمر الشراء", "data": {"id": "850d466a-b73f-439e-ac9a-f7f769be090f", "order_code": "ORD-2026-1001", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "quote_id": null, "thread_id": "88998ce1-6e15-4fbe-9b96-eae677d5604c", "item_summary_ar": "ألواح", "quantity": 50.0, "unit": "طن", "total_amount": 142500.0, "currency_code": "EGP", "status": "pending_payment", "created_at": "2026-12-23T01:13:22.651899+00:00", "updated_at": "2026-12-23T01:13:22.651899+00:00"}}
```

### POST `/api/v1/threads/{thread_id}/close`

Close

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `thread_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إغلاق التفاوض", "data": null}
```

## Notifications


### GET `/api/v1/notifications`

Index

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `unread_only` (query): boolean, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "14c45525-592d-4ac9-9fe8-4b5a72b32639", "recipient_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "organization_id": null, "category": "admin", "title_ar": "إعلان", "body_ar": null, "is_read": false, "created_at": "2026-12-23T01:13:25.535084+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 14, "total_pages": 2}}
```

### GET `/api/v1/notifications/unread-count`

Unread Count

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Possible errors: 401, 403, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"count": 0}}
```

### POST `/api/v1/notifications/read-all`

Read All

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Possible errors: 400, 401, 403, 409, 500

```json
{"success": true, "message": "تم تعليم الكل كمقروء", "data": null}
```

### POST `/api/v1/notifications/{notification_id}/read`

Read

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `notification_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "14c45525-592d-4ac9-9fe8-4b5a72b32639", "recipient_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "organization_id": null, "category": "admin", "title_ar": "إعلان", "body_ar": null, "is_read": true, "created_at": "2026-12-23T01:13:25.535084+00:00"}}
```

## Orders & Dashboard


### GET `/api/v1/orders`

Orders

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `mode` (query): buyer \| factory, `active` (query): boolean, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "f6767e89-70d7-4c9b-b7a1-23ebf71dc694", "order_code": "ORD-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "quote_id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "thread_id": null, "item_summary_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "total_amount": 212500.0, "currency_code": "EGP", "status": "delivered", "created_at": "2026-12-23T01:13:20.138837+00:00", "updated_at": "2026-12-23T01:13:20.752178+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### GET `/api/v1/orders/{order_id}`

Detail

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `order_id*` (path): uuid
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "f6767e89-70d7-4c9b-b7a1-23ebf71dc694", "order_code": "ORD-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "quote_id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "thread_id": null, "item_summary_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "total_amount": 212500.0, "currency_code": "EGP", "status": "delivered", "created_at": "2026-12-23T01:13:20.138837+00:00", "updated_at": "2026-12-23T01:13:20.752178+00:00"}}
```

### PATCH `/api/v1/orders/{order_id}/status`

Status

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `order_id*` (path): uuid
- Body (application/json): `status*`: in_production \| quality_check \| awaiting_shipment \| shipped \| delivered \| cancelled
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "f6767e89-70d7-4c9b-b7a1-23ebf71dc694", "order_code": "ORD-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "quote_id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "thread_id": null, "item_summary_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "total_amount": 212500.0, "currency_code": "EGP", "status": "in_production", "created_at": "2026-12-23T01:13:20.138837+00:00", "updated_at": "2026-12-23T01:13:20.378048+00:00"}}
```

### GET `/api/v1/dashboard`

Dashboard

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `mode` (query): buyer \| factory
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"active_orders": 0, "active_orders_this_week": 0, "quotes_received": 2, "quotes_awaiting_review": 0, "rfqs_sent": 1, "completion_percent": 100, "unread_threads": 0, "unread_notifications": 8, "orders": [], "quotes": [], "activity": ["{…}"]}}
```

## Production Capacity


### GET `/api/v1/capacities`

List Capacities

- Auth: Public
- Parameters: `sector` (query): string, `governorate` (query): string, `machine` (query): string, `available_on` (query): date, `page` (query): integer, `page_size` (query): integer
- Possible errors: 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "dc460daf-f561-4cfe-838f-b2cc0e4574b2", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "machine_id": null, "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "line_name_ar": "خط حقن", "machine_summary_ar": "حقن 350 طن", "capacity_value": 100.0, "capacity_unit": "ساعة/أسبوع", "available_from": "2026-12-24", "available_to": "2027-01-22", "notes_ar": null, "is_active": true, "created_at": "2026-12-23T01:13:17.164836+00:00", "updated_at": "2026-12-23T01:13:17.249981+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### POST `/api/v1/capacities`

Create

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `sector_id*`: uuid, `machine_id`: uuid, `line_name_ar*`: string, `machine_summary_ar*`: string, `capacity_value*`: number, `capacity_unit*`: string, `available_from*`: date, `available_to*`: date, `notes_ar`: string
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت إضافة الطاقة الإنتاجية", "data": {"id": "dc460daf-f561-4cfe-838f-b2cc0e4574b2", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "machine_id": null, "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "line_name_ar": "خط حقن", "machine_summary_ar": "حقن 350 طن", "capacity_value": 120.0, "capacity_unit": "ساعة/أسبوع", "available_from": "2026-12-24", "available_to": "2027-01-22", "notes_ar": null, "is_active": true, "created_at": "2026-12-23T01:13:17.164836+00:00", "updated_at": "2026-12-23T01:13:17.164836+00:00"}}
```

### GET `/api/v1/capacities/stats`

Stats

- Auth: Public
- Possible errors: 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"lines": 1, "verified_percent": 100, "totals_by_unit": {"ساعة/أسبوع": 100.0}}}
```

### PATCH `/api/v1/capacities/{capacity_id}`

Update

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `capacity_id*` (path): uuid
- Body (application/json): `sector_id`: uuid, `machine_id`: uuid, `line_name_ar`: string, `machine_summary_ar`: string, `capacity_value`: number, `capacity_unit`: string, `available_from`: date, `available_to`: date, `notes_ar`: string, `is_active`: boolean
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "dc460daf-f561-4cfe-838f-b2cc0e4574b2", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "machine_id": null, "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "line_name_ar": "خط حقن", "machine_summary_ar": "حقن 350 طن", "capacity_value": 100.0, "capacity_unit": "ساعة/أسبوع", "available_from": "2026-12-24", "available_to": "2027-01-22", "notes_ar": null, "is_active": true, "created_at": "2026-12-23T01:13:17.164836+00:00", "updated_at": "2026-12-23T01:13:17.249981+00:00"}}
```

### DELETE `/api/v1/capacities/{capacity_id}`

Remove

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `capacity_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم الإيقاف", "data": null}
```

### POST `/api/v1/capacities/{capacity_id}/bookings`

Book

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `capacity_id*` (path): uuid
- Body (application/json): `requested_hours_or_qty*`: number, `start_date*`: date, `end_date*`: date, `notes`: string
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إرسال طلب الحجز", "data": {"id": "c47a729d-2fb4-4710-b9d3-be9013134d43", "capacity_id": "dc460daf-f561-4cfe-838f-b2cc0e4574b2", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "requested_hours_or_qty": 50.0, "start_date": "2026-12-24", "end_date": "2027-01-22", "notes": null, "status": "pending", "created_at": "2026-12-23T01:13:17.575527+00:00"}}
```

### GET `/api/v1/bookings`

Bookings

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `direction` (query): sent \| incoming, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "c47a729d-2fb4-4710-b9d3-be9013134d43", "capacity_id": "dc460daf-f561-4cfe-838f-b2cc0e4574b2", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "requested_hours_or_qty": 50.0, "start_date": "2026-12-24", "end_date": "2027-01-22", "notes": null, "status": "accepted", "created_at": "2026-12-23T01:13:17.575527+00:00"}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### PATCH `/api/v1/bookings/{booking_id}`

Booking Status

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `booking_id*` (path): uuid
- Body (application/json): `status*`: accepted \| rejected \| cancelled
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "c47a729d-2fb4-4710-b9d3-be9013134d43", "capacity_id": "dc460daf-f561-4cfe-838f-b2cc0e4574b2", "requester_user_id": "79449d64-ec3e-4f14-b31c-1d53d1f8cdda", "requester_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "requested_hours_or_qty": 50.0, "start_date": "2026-12-24", "end_date": "2027-01-22", "notes": null, "status": "accepted", "created_at": "2026-12-23T01:13:17.575527+00:00"}}
```

## Products & Materials


### GET `/api/v1/listings`

Search

- Auth: Public
- Parameters: `q` (query): string, `sector` (query): string[], `governorate` (query): string[], `unit` (query): string[], `kind` (query): finished_product \| raw_material, `verified` (query): boolean, `featured` (query): boolean, `sale_mode` (query): all \| b2b_only \| samples_retail, `max_moq` (query): number, `sort` (query): relevance \| newest \| price_asc \| price_desc \| moq_asc, `page` (query): integer, `page_size` (query): integer
- Possible errors: 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "listing_kind": "finished_product", "sku": null, "title_ar": "جركن HDPE 20 لتر", "description_ar": null, "sale_mode": "all", "unit": "قطعة", "moq": 500.0, "available_qty": null, "indicative_price": 80.0, "currency_code": "EGP", "lead_time_days_min": null}], "meta": {"page": 1, "page_size": 1, "total": 1, "total_pages": 1}}
```

### POST `/api/v1/listings`

Create

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `sku`: string, `description_ar`: string, `sale_mode`: all \| b2b_only \| samples_retail, `available_qty`: number, `indicative_price`: number, `lead_time_days_min`: integer, `lead_time_days_max`: integer, `technical_specs`: object, `is_ready_to_ship`: boolean, `sector_id*`: uuid, `title_ar*`: string, `listing_kind`: finished_product \| raw_material, `unit`: string, `moq`: number
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تمت إضافة المنتج", "data": {"id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "listing_kind": "finished_product", "sku": null, "title_ar": "جركن HDPE 20 لتر", "description_ar": null, "sale_mode": "all", "unit": "قطعة", "moq": 500.0, "available_qty": null, "indicative_price": 85.0, "currency_code": "EGP", "lead_time_days_min": null}}
```

### GET `/api/v1/listings/mine`

Mine

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "listing_kind": "finished_product", "sku": null, "title_ar": "جركن HDPE 20 لتر", "description_ar": null, "sale_mode": "all", "unit": "قطعة", "moq": 500.0, "available_qty": null, "indicative_price": 80.0, "currency_code": "EGP", "lead_time_days_min": null}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### GET `/api/v1/listings/{listing_id}`

Detail

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `listing_id*` (path): uuid
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "listing_kind": "finished_product", "sku": null, "title_ar": "جركن HDPE 20 لتر", "description_ar": null, "sale_mode": "all", "unit": "قطعة", "moq": 500.0, "available_qty": null, "indicative_price": 80.0, "currency_code": "EGP", "lead_time_days_min": null}}
```

### PATCH `/api/v1/listings/{listing_id}`

Update

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `listing_id*` (path): uuid
- Body (application/json): `sku`: string, `description_ar`: string, `sale_mode`: all \| b2b_only \| samples_retail, `available_qty`: number, `indicative_price`: number, `lead_time_days_min`: integer, `lead_time_days_max`: integer, `technical_specs`: object, `is_ready_to_ship`: boolean, `sector_id`: uuid, `title_ar`: string, `listing_kind`: finished_product \| raw_material, `unit`: string, `moq`: number, `is_active`: boolean
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "organization_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "listing_kind": "finished_product", "sku": null, "title_ar": "جركن HDPE 20 لتر", "description_ar": null, "sale_mode": "all", "unit": "قطعة", "moq": 500.0, "available_qty": null, "indicative_price": 80.0, "currency_code": "EGP", "lead_time_days_min": null}}
```

### DELETE `/api/v1/listings/{listing_id}`

Remove

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `listing_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إيقاف المنتج", "data": null}
```

### GET `/api/v1/listings/{listing_id}/similar`

Similar

- Auth: Public
- Parameters: `listing_id*` (path): uuid, `limit` (query): integer
- Possible errors: 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": []}
```

### PUT `/api/v1/listings/{listing_id}/price-tiers`

Tiers

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `listing_id*` (path): uuid
- Body (application/json): array of { `min_qty*`: number, `max_qty`: number, `unit_price`: number, `is_quote_required`: boolean }
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "b1e799da-0f42-4c01-b312-cd9d467ca71f", "listing_id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "min_qty": 500.0, "max_qty": 1999.0, "unit_price": 85.0, "is_quote_required": false, "created_at": "2026-12-23T01:13:15.691107+00:00"}]}
```

### POST `/api/v1/listings/{listing_id}/media`

Add Media

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `listing_id*` (path): uuid
- Body (application/json): `asset_id*`: uuid, `sort_order`: integer, `is_primary`: boolean
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "7b92d5c5-a3cd-4abf-9805-48f2d0710214", "listing_id": "ffc224d3-224f-4b58-bcf7-e06277c32ad6", "asset_id": "dad90b67-3c6a-4f0d-b979-ab9fc45da5b7", "sort_order": 0, "is_primary": true, "created_at": "2026-12-23T01:13:15.858334+00:00"}}
```

### DELETE `/api/v1/listings/{listing_id}/media/{media_id}`

Del Media

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `listing_id*` (path): uuid, `media_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم الحذف", "data": null}
```

## Public


### GET `/api/v1/sectors`

Sectors

- Auth: Public
- Possible errors: 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "e9c632c6-3603-4814-b03d-9cf935c41329", "slug": "furniture", "name_ar": "الأثاث والخشب", "name_en": "Furniture & Wood", "is_active": true, "created_at": "2026-12-23T01:13:11.468383+00:00", "updated_at": "2026-12-23T01:13:11.468383+00:00", "factories_count": 0, "listings_count": 0}]}
```

### GET `/api/v1/stats`

Real counters for the home, marketplace, OEM and auth pages.

- Auth: Public
- Possible errors: 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"verified_factories": 2, "verified_suppliers": 2, "active_listings": 0, "active_scrap_listings": 0, "capacity_lines": 0, "industrial_zones": 1}}
```

### GET `/api/v1/filters`

Filters

- Auth: Public
- Possible errors: 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"governorates": ["الشرقية"], "industrial_zones": ["العاشر من رمضان"], "units": [], "machine_summaries": []}}
```

### POST `/api/v1/support`

Support

- Auth: Public
- Body (application/json): `topic*`: contact \| sales \| industrial_consultant, `name*`: string, `email*`: email, `phone`: string, `message*`: string
- Possible errors: 400, 409, 422, 429, 500

```json
{"success": true, "message": "تم استلام طلبك وسنتواصل معك", "data": {"id": "baf8cc4e-534b-47ce-9bf9-149875ba6e37"}}
```

## RFQs & Quotations


### POST `/api/v1/rfqs`

Create

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Body (application/json): `title_ar*`: string, `sector_id*`: uuid, `quantity*`: number, `unit*`: string, `specs_ar`: string, `preferred_supplier_type`: direct_factory \| oem \| distributor, `delivery_governorate`: string, `expected_delivery_date`: date, `closing_date`: date, `nda_required`: boolean, `attachment_asset_ids`: uuid[], `status`: draft \| open
- Possible errors: 400, 401, 403, 409, 422, 500

```json
{"success": true, "message": "تم حفظ الطلب", "data": {"id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "rfq_code": "RFQ-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "title_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "specs_ar": "", "preferred_supplier_type": "direct_factory", "delivery_governorate": "", "expected_delivery_date": null, "closing_date": null, "nda_required": true, "attachment_asset_ids": []}}
```

### GET `/api/v1/rfqs`

List Rfqs

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `scope` (query): mine \| open, `sector` (query): string, `status` (query): string, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "rfq_code": "RFQ-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "title_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "specs_ar": "HDPE", "preferred_supplier_type": "direct_factory", "delivery_governorate": "الشرقية", "expected_delivery_date": "2027-01-22", "closing_date": null, "nda_required": true, "attachment_asset_ids": ["9faea00d-79b7-479f-9e6e-1a574eed1e78"]}], "meta": {"page": 1, "page_size": 12, "total": 1, "total_pages": 1}}
```

### GET `/api/v1/rfqs/{rfq_id}`

Detail

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `rfq_id*` (path): uuid
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "rfq_code": "RFQ-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "title_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "specs_ar": null, "preferred_supplier_type": "direct_factory", "delivery_governorate": "الشرقية", "expected_delivery_date": "2027-01-22", "closing_date": null, "nda_required": true, "attachment_asset_ids": []}}
```

### PATCH `/api/v1/rfqs/{rfq_id}`

Update

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `rfq_id*` (path): uuid
- Body (application/json): `title_ar`: string, `sector_id`: uuid, `quantity`: number, `unit`: string, `specs_ar`: string, `preferred_supplier_type`: direct_factory \| oem \| distributor, `delivery_governorate`: string, `expected_delivery_date`: date, `closing_date`: date, `nda_required`: boolean, `attachment_asset_ids`: uuid[]
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "rfq_code": "RFQ-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "title_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "specs_ar": "HDPE", "preferred_supplier_type": "direct_factory", "delivery_governorate": "الشرقية", "expected_delivery_date": "2027-01-22", "closing_date": null, "nda_required": true, "attachment_asset_ids": ["9faea00d-79b7-479f-9e6e-1a574eed1e78"]}}
```

### POST `/api/v1/rfqs/{rfq_id}/submit`

Submit

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `rfq_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إرسال طلب الشراء", "data": {"id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "rfq_code": "RFQ-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "sector_id": "6534eb05-9bb6-4d3a-8141-b7279a84f83f", "title_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "specs_ar": "HDPE", "preferred_supplier_type": "direct_factory", "delivery_governorate": "الشرقية", "expected_delivery_date": "2027-01-22", "closing_date": null, "nda_required": true, "attachment_asset_ids": ["9faea00d-79b7-479f-9e6e-1a574eed1e78"]}}
```

### POST `/api/v1/rfqs/{rfq_id}/cancel`

Cancel

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `rfq_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إلغاء الطلب", "data": null}
```

### POST `/api/v1/rfqs/{rfq_id}/quotes`

Creates or revises the organisation's single quote on an RFQ.

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `rfq_id*` (path): uuid
- Body (application/json): `unit_price*`: number, `available_qty*`: number, `lead_time_days*`: integer, `payment_terms*`: cash \| net30 \| advance, `notes`: string
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم إرسال العرض", "data": {"id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "rfq_id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "unit_price": 42.5, "total_price": 212500.0, "currency_code": "EGP", "available_qty": 5000.0, "lead_time_days": 10, "payment_terms": "net30", "notes": null, "status": "submitted", "created_at": "2026-12-23T01:13:19.428251+00:00", "updated_at": "2026-12-23T01:13:19.428251+00:00", "supplier": {"id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "name_ar": "مصنع النيل", "governorate": "الشرقية", "industrial_zone": "العاشر من رمضان", "is_verified": true}}}
```

### GET `/api/v1/rfqs/{rfq_id}/quotes`

Quotes

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `rfq_id*` (path): uuid, `payment_terms` (query): cash \| net30 \| advance, `sort` (query): best_value \| price \| lead_time \| newest
- Possible errors: 401, 403, 404, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "rfq_id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "unit_price": 42.5, "total_price": 212500.0, "currency_code": "EGP", "available_qty": 5000.0, "lead_time_days": 10, "payment_terms": "net30", "notes": null, "status": "submitted", "created_at": "2026-12-23T01:13:19.428251+00:00", "updated_at": "2026-12-23T01:13:19.428251+00:00", "supplier": "{…}"}], "meta": {"count": 2, "best_unit_price": 42.5, "average_lead_time_days": 10}}
```

### GET `/api/v1/quotes`

My Quotes

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `direction` (query): received \| sent, `page` (query): integer, `page_size` (query): integer
- Possible errors: 401, 403, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": [{"id": "ded74e1c-8220-489f-bf36-cc19fcbe8835", "rfq_id": "67a27226-709c-4b38-b3d7-bfd396662cd3", "supplier_org_id": "270e76c8-b873-4a3c-833b-2e2ae50b5523", "unit_price": 47.0, "total_price": 235000.0, "currency_code": "EGP", "available_qty": 5000.0, "lead_time_days": 10, "payment_terms": "cash", "notes": null, "status": "submitted", "created_at": "2026-12-23T01:13:19.533822+00:00", "updated_at": "2026-12-23T01:13:19.533822+00:00", "supplier": "{…}"}], "meta": {"page": 1, "page_size": 12, "total": 2, "total_pages": 1}}
```

### POST `/api/v1/quotes/{quote_id}/accept`

Accept

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `quote_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم قبول العرض وإصدار أمر الشراء", "data": {"id": "f6767e89-70d7-4c9b-b7a1-23ebf71dc694", "order_code": "ORD-2026-1000", "buyer_org_id": "ad7fa38a-8fd8-4092-bac0-9ee272b22145", "supplier_org_id": "64d2ae75-89b4-4e9f-97a5-2d43f9606b81", "quote_id": "12afcb79-e2ec-440e-9f84-a13e91877a00", "thread_id": null, "item_summary_ar": "عبوات 20 لتر", "quantity": 5000.0, "unit": "قطعة", "total_amount": 212500.0, "currency_code": "EGP", "status": "pending_payment", "created_at": "2026-12-23T01:13:20.138837+00:00", "updated_at": "2026-12-23T01:13:20.138837+00:00"}}
```

### POST `/api/v1/quotes/{quote_id}/reject`

Reject

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `quote_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تم رفض العرض", "data": null}
```

### POST `/api/v1/quotes/{quote_id}/negotiate`

Negotiate

- Auth: Bearer token (optional on public-capable reads); header `Authorization: Bearer <access_token>`
- Parameters: `quote_id*` (path): uuid
- Possible errors: 400, 401, 403, 404, 409, 422, 500

```json
{"success": true, "message": "تمت العملية بنجاح", "data": {"thread_id": "f1e94763-917b-4704-9f64-252a1c957b37"}}
```
