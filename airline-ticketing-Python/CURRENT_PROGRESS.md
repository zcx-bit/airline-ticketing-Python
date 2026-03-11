# Current Progress Snapshot (client + ops refactor, round 5)

## Completed in this round

### Build / delivery stability
- Fixed frontend Vite scripts so `npm run dev/build/preview` now call the Vite CLI directly via `node ./node_modules/vite/bin/vite.js`.
- This avoids the broken `.bin/vite` symlink/import problem that appears after zip packaging in the current workspace.

### Frontend runtime / UX fixes
- Added a shared API error extractor:
  - `frontend/src/api/errorMessage.js`
  - Axios client / ops interceptors now surface readable DRF field errors instead of generic `request failed` or `status code 400/500`.
  - Envelope unwrap now also understands field-level validation payloads.
- Booking confirm page improved:
  - automatically syncs selected passengers with `offer.request.seated_travelers`
  - shows explicit passenger-count validation block
  - blocks order creation before hold / before passenger count matches
  - uses the currently logged-in member mobile as order contact instead of a hard-coded phone number
  - clearer actionable error messages when hold/order prerequisites are not met
- Ops base-data page improved:
  - frontend form validation for airport / route / aircraft / flight / flight instance
  - save button disabled when key fields are missing
  - explicit validation hint shown near the save area
  - delete action now asks for confirmation
- Ops fare-rule page improved:
  - basic form validation for key required fields
  - save button disabled until the form is minimally valid
  - delete action now asks for confirmation

### Backend support / data usability fixes
- Supply serializers now normalize and validate core fields:
  - airport IATA codes trimmed + uppercased
  - aircraft codes trimmed + uppercased
  - flight airline code / flight number trimmed + uppercased
  - `days_of_week` validated as 7-char `0/1` bitmask
  - routes reject identical origin/destination
- Newly created aircraft now auto-generate a default ECONOMY seat layout when:
  - `seat_capacity > 0`
  - no seat layout exists yet
- This makes newly created ops aircraft / flight / instance data immediately quotable by the Search -> Offer -> Hold -> Order flow, instead of failing because the aircraft has no cabin seat map.

### Frontend copy cleanup (continued)
- Remaining product copy cleaned further:
  - `OpenAir` branding replaced in visible client / ops shell areas
  - `开发实验台` renamed to `系统诊断`
  - ops shell / router titles / not-found copy aligned to enterprise-style wording

## Verification performed in this environment

### Backend
- `DB_ENGINE=sqlite python manage.py test`
- Result: **41 tests passed**

### Frontend
- `npm run build`
- Result: **passed**

### Additional smoke checks completed
- Ops login -> create airport / route / aircraft / flight / flight instance through `/ops/api/v1/base/*`: **passed**
- Newly created aircraft with only `seat_capacity` now receives default seat layout and becomes quotable: **passed**
- Search -> Offer -> Hold -> Order on newly created ops data: **passed**

## Still not fully completed
- true dual-entry build / deploy separation for client and ops
- richer ops role model (`viewer / operator / pricing-admin / superadmin`)
- deeper CRUD coverage for every ops entity and more batch operations
- additional UI micro-interactions and browser-level regression sweep on every page
- final `system diagnostics` page cleanup and consolidation of all raw debug controls

## Practical status summary
- Client booking flow is more robust than before, especially around "Create Order".
- Ops base-data creation is more robust and more usable, and the created data is now closer to "immediately usable" instead of only being storable.
- Frontend packaging/build is more reliable for delivery because the Vite CLI path is now explicit.
