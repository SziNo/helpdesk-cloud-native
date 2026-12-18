# Helpdesk frontend

The single page app of the helpdesk / support ticket app: **React 19 + TypeScript (strict), Vite**,
Redux Toolkit, React Router, axios, react-toastify, react-icons, react-modal.

`npm run build` makes a static build in `dist/` for **Amazon S3 + CloudFront**. There is no
Dockerfile and no nginx config for the frontend.

This folder is self-contained: it can be copied as it is into `apps/frontend/` of a repository made
from the EKS platform template.

## Structure

```text
apps/frontend/
├── index.html, public/          the page shell and the static files (favicon, manifest, ...)
├── package.json, package-lock.json, .npmrc (exact versions), .nvmrc (Node version)
├── tsconfig.json                the app (browser); tsconfig.node.json: vite.config.ts
├── vite.config.ts               dev server proxy, build, Vitest settings
├── eslint.config.js             ESLint + typescript-eslint (type-aware rules)
└── src/
    ├── main.tsx, App.tsx        start, routes
    ├── types/api.ts             types of the API: User, Ticket, Note, request shapes
    ├── app/store.ts, hooks.ts   the Redux store, typed hooks and typed thunks
    ├── features/                auth, tickets, notes: services (axios) and slices
    ├── pages/, components/      the screens and their parts
    ├── utils.ts                 extractErrorMessage, toastError
    └── test/                    test setup and helpers
```

## Scripts

| Command             | What it does                                                         |
| ------------------- | -------------------------------------------------------------------- |
| `npm run dev`       | Vite dev server on http://localhost:3000; `/api` goes to the backend |
| `npm run typecheck` | `tsc --noEmit` for the app and for `vite.config.ts`                  |
| `npm run build`     | type check, then the production build into `dist/`                   |
| `npm run lint`      | ESLint with typescript-eslint                                        |
| `npm test`          | Vitest, one run (no watch); the exit code is the result              |
| `npm run preview`   | serves `dist/` locally (without `/api`)                              |

## Run it locally

```bash
nvm use            # Node 26 LTS (see .nvmrc); Node 24.15+ works too
npm ci
npm run dev        # http://localhost:3000
```

The backend must run on http://localhost:8080 (see `apps/backend/README.md`). The Vite dev server
forwards every `/api/...` request there. Another target can be set with `VITE_DEV_API_TARGET`
(see `.env.example`); it is only used by the dev server, never by the build.

## How the app talks to the backend

- All calls go to **relative** paths (`/api/users`, `/api/tickets/<id>/notes`, ...). In AWS,
  CloudFront serves the app and sends `/api/*` to the backend on the **same domain**: no CORS, and
  no API URL is baked into the build. The same `dist/` works in every environment.
- Login and register answer `{ id, name, email, token }`. It is saved in `localStorage` under
  `user`; the token goes in the `Authorization: Bearer <token>` header. A value saved by the old
  MERN app (with `_id`) counts as logged out.
- Every error of the backend is `{ "message": "..." }`; `extractErrorMessage` reads it, and
  `toastError` shows it (or the message of an unexpected error) in a toast.
- Every id is a UUID string (`ticket.id`, not `ticket._id`).

## TypeScript

- `strict: true`, plus `noUncheckedIndexedAccess`, `noUnusedLocals`, `noUnusedParameters`.
- `src/types/api.ts` has the API types; the services are typed with them (`axios.get<Ticket[]>`).
- Typed Redux hooks: `useAppDispatch`, `useAppSelector`; typed thunks with
  `createAppAsyncThunk` (state, dispatch, and `rejectValue: string`).
- No `any` in the code.
- **TypeScript is 6.0.3, not 7.** TypeScript 7.0 is out, but the newest `typescript-eslint` (8.75)
  supports `typescript >=4.8.4 <6.1.0`. Move to 7 when typescript-eslint supports it.

## Tests

```bash
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

No database or network is needed: the API calls are mocked.

**32 tests** (Vitest + jsdom + React Testing Library):

| File                                   | What                                                                                       |
| -------------------------------------- | ------------------------------------------------------------------------------------------ |
| `App.test.tsx`                         | the 404 page on unknown paths; a private page sends a logged-out user to `/login`          |
| `features/tickets/ticketSlice.test.ts` | reducers, with the regression of old bug 6 (closing after a reload)                        |
| `features/notes/noteSlice.test.ts`     | reducers, with the regression of old bug 6 (adding a note to a list that failed to load)   |
| `features/auth/authSlice.test.ts`      | register / login keep the user, logout clears it, old saved users are ignored              |
| `features/services.test.ts`            | the services call the right relative paths with the Bearer token                           |
| `utils.test.ts`                        | `extractErrorMessage`, `toastError`                                                        |
| `pages/Login.test.tsx`                 | rejected and successful login                                                              |
| `pages/Register.test.tsx`              | passwords must match; the backend's password message is shown                              |
| `pages/Ticket.test.tsx`                | closing a ticket right after a reload shows the toast and goes to `/tickets`; load errors |
| `components/TicketItem.test.tsx`       | the link to `/ticket/<id>`, the date format                                                |

The tests do not depend on their order or on the time zone: every test gets a fresh Redux store,
`localStorage` is cleared after each test, and `TZ` is fixed to `UTC`. Checked with
`npx vitest run --sequence.shuffle` and `TZ=Pacific/Auckland`.

## Deploy to S3 + CloudFront

`npm run build` writes:

```text
dist/
├── index.html                 the only HTML file; it points to the hashed assets
├── assets/index-<hash>.js     hashed names: a new build gets new names
├── assets/index-<hash>.css
└── favicon.ico, logo192.png, logo512.png, manifest.json, robots.txt
```

### Uploading

The cache headers are stored as S3 object metadata when the files are uploaded:

| Files                     | `Cache-Control`                          | Why                                                                                 |
| ------------------------- | ---------------------------------------- | ----------------------------------------------------------------------------------- |
| `assets/*`                | `public, max-age=31536000, immutable`    | the name changes with the content, so a cached copy is never stale                  |
| `index.html`              | `no-cache`                               | browsers must check it every time, or they keep loading the asset names of an old release |
| the other root files      | `public, max-age=300`                    | not hashed: a short cache                                                           |

Upload the assets **first** and `index.html` **last**, so a visitor never gets an `index.html` that
points to assets not uploaded yet. Delete the old assets only at the end (or keep them for a while,
for visitors who still have the previous `index.html` open):

```bash
BUCKET=s3://<frontend-bucket>

aws s3 sync dist/assets "$BUCKET/assets" \
  --cache-control "public, max-age=31536000, immutable"
aws s3 sync dist "$BUCKET" --exclude "assets/*" --exclude "index.html" \
  --cache-control "public, max-age=300"
aws s3 cp dist/index.html "$BUCKET/index.html" \
  --cache-control "no-cache" --content-type "text/html; charset=utf-8"
aws s3 sync dist "$BUCKET" --delete --exclude "index.html"   # removes files of old builds
```

A new `index.html` reaches visitors without an invalidation (`no-cache`), but CloudFront may still
hold the old one for its own TTL: invalidate `/index.html` after a deploy, or set the CloudFront
cache policy of the default behaviour to honour the origin's `Cache-Control`.

### CloudFront: routing and the SPA fallback

- **Behaviour `/api/*`** → origin: the backend (NLB → Envoy Gateway). Caching disabled, all
  methods, forward the `Authorization` header, the query string and the cookies (for the admin).
- **Default behaviour (`*`)** → origin: the S3 bucket (Origin Access Control, private bucket).
- **SPA fallback with a CloudFront Function, on the default (S3) behaviour only.** A deep link like
  `/tickets` or `/ticket/<id>` is not a file in S3; the function rewrites it to `/index.html`, and
  React Router shows the page (or the 404 page). Paths with a file extension are left alone.

```javascript
// CloudFront Function (runtime cloudfront-js-2.0), event type: viewer-request,
// on the DEFAULT behaviour only
function handler(event) {
  var request = event.request
  // No dot in the last path segment -> an app route, not a file
  if (request.uri.split('/').pop().indexOf('.') === -1) {
    request.uri = '/index.html'
  }
  return request
}
```

- **Never use a distribution-wide custom error response** (e.g. "403/404 → `/index.html`, 200")
  for the SPA fallback. Error responses apply to **every** behaviour, so they would also turn the
  API's JSON 404 (`{"message": "Ticket not found"}`) and its 403s into `index.html` with status 200,
  and the app could not see the error any more.

Locally, `gateway/nginx.conf` in the project root imitates exactly this setup (see the root
README).

## Versions

Pinned exactly in `package.json` (and `package-lock.json`); `.npmrc` keeps new installs exact.

| Package                                   | Version         |
| ----------------------------------------- | --------------- |
| Node.js                                   | 26.15.0 LTS (`.nvmrc`); `engines: >=24.15.0` |
| TypeScript                                | 6.0.3           |
| Vite / @vitejs/plugin-react               | 8.4.2 / 6.3.1   |
| React / react-dom                         | 19.3.1          |
| @reduxjs/toolkit / react-redux            | 2.16.0 / 9.3.1  |
| react-router                              | 8.5.4           |
| axios                                     | 1.22.0          |
| react-toastify                            | 11.2.0          |
| react-icons                               | 5.7.0           |
| react-modal                               | 3.16.3          |
| eslint / @eslint/js / typescript-eslint   | 10.17.0 / 10.0.1 / 8.75.0 |
| eslint-plugin-react-hooks / react-refresh | 7.1.1 / 0.5.8   |
| vitest / jsdom                            | 5.1.2 / 31.3.0  |
| @testing-library/react / dom / jest-dom / user-event | 16.3.3 / 10.4.2 / 8.0.0 / 14.6.15 |
| @types/react / react-dom / react-modal / node | 19.3.3 / 19.3.0 / 3.16.3 / 26.6.12 |
