# The application's history: from MERN to Django

The helpdesk app was first written in the MERN stack (`helpdesk-eks-ready`), then rewritten as `helpdesk-project`
(Django + React + PostgreSQL) for this platform: the same features and the same user experience. This page keeps
what changed and why; the project's own steps are in [project-notes.md](project-notes.md).

## What changed compared to the MERN version

### Stack

| Part     | MERN (`helpdesk-eks-ready`)                               | Now                                                                       |
| -------- | --------------------------------------------------------- | ------------------------------------------------------------------------- |
| Backend  | Node 24, Express 5, Mongoose 9, bcrypt, JWT               | Python 3.14, Django 5.2 LTS, DRF, simplejwt, gunicorn                     |
| Database | MongoDB (Atlas planned)                                   | PostgreSQL 18 (Amazon RDS)                                                |
| Frontend | React 19, Vite, **JavaScript**, nginx container           | React 19, Vite, **TypeScript (strict)**, static build for S3 + CloudFront |
| Routing  | Kubernetes Gateway: `/api` → backend, `/` → frontend pods | CloudFront: `/api/*` → backend (NLB → Envoy), everything else → S3        |
| Admin    | none                                                      | Django admin at `/api/admin/`                                             |

Why Django + DRF: its built-in user model, password hashing, ORM, migrations and admin cover most
of what this app needs, with less code to own. Why S3 + CloudFront for the frontend: static files
need no pods; it is cheaper, scales by itself, and CloudFront gives HTTPS and one domain for the app
and the API.

### Data model: MongoDB → PostgreSQL

| MongoDB (Mongoose)                             | PostgreSQL (Django)                                                                                                                                                                   |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `users` (name, email, password, isAdmin)       | `accounts_user`: custom user model from the first migration, login with e-mail, `is_staff` / `is_superuser` instead of `isAdmin`, Django's password hashing instead of bcrypt by hand |
| `tickets` (user ref, product enum, ...)        | `tickets_ticket`: real foreign key (ON DELETE CASCADE), CHECK constraints for product and status, index `(user_id, created_at)`                                                       |
| `notes` (user, ticket, text, isStaff, staffId) | `tickets_note`: foreign keys (ticket CASCADE, user RESTRICT), index `(ticket_id, created_at)`; `staffId` removed (never used)                                                         |
| ObjectId `_id`                                 | UUIDv7 `id`                                                                                                                                                                           |
| no rules between documents                     | the database enforces the relations and the allowed values                                                                                                                            |

### API

- **`_id` → `id`** in every response (decision 2). The other field names stay (`createdAt`,
  `updatedAt`, `isStaff`); `__v` is gone.
- **Another user's ticket or its notes: 401 → 404** (decision 4; this was the open point of the
  MERN version). The answer does not reveal that the ticket exists.
- **One error format:** every error is `{"message": "..."}`. The old `stack` field is gone; an
  unexpected error answers `Internal server error` (the details go to the log; with
  `DJANGO_DEBUG=true` the real message).
- **Adding a note answers 201** (was 200), like creating a ticket.
- **Passwords** must pass Django's password validators (length, common, numeric, similarity); the
  message appears in a toast.
- **E-mail addresses are lower-cased** on register and login: `Elek@Example.com` and
  `elek@example.com` are the same account.
- **Invalid e-mail format** on register: 400 (`Enter a valid email address.`).
- **Inactive users** (`is_active = False`) cannot log in, and their tokens stop working (401).
- **Trailing slash:** `/api/x` and `/api/x/` both work, without redirect.
- **Auth stays a JWT** in `Authorization: Bearer <token>`, 30 days, no refresh (decision 3).

### Kept from the MERN version

The behaviour of the "Old bugs fixed" list is kept, each with a regression test:

1. An unexpected error answers **500**, never 200 (backend `test_regression.py`).
2. Deleting a ticket really deletes it.
3. Notes of a missing ticket: **404**, not a crash.
4. The token of a deleted user: **401**.
5. `PUT /api/tickets/<id>` changes only `product`, `description`, `status`, with validation; the
   owner cannot be changed.
6. Closing a ticket right after a reload of its page works (toast + redirect), and adding a note
   to a note list that failed to load works; `toastError` always shows text (frontend slice tests
   and `Ticket.test.tsx`).

Also kept: the frontend's 404 page for unknown routes, the health endpoints, the startup check of
the required variables, JSON logs with a request line, the real client IP only from trusted proxies,
graceful shutdown, a non-root numeric user in the image.

### Small frontend fixes found while porting

- The login page shows the spinner while logging in (the old `login.pending` set `isLoading` to
  `false`, unlike register).
- The ticket list shows an error toast if loading fails (it failed silently before).
- The "Customer Email" label of the new ticket form pointed to the name field (`htmlFor`).

### Decisions

1. **Django + DRF**, not FastAPI: built-in user model, password hashing, ORM, migrations, admin.
2. **`id` instead of `_id`** in every response; the TypeScript frontend uses `id`.
3. **Auth stays a JWT** in the `Authorization` header, stored in `localStorage`, one access token
   for 30 days, no refresh flow. Register and login answer `{ id, name, email, token }`.
4. **Another user's ticket answers 404**, not 401: it does not reveal that the ticket exists.
5. **Django admin for staff** at `/api/admin/`, static files at `/api/static/` (WhiteNoise), so the
   CloudFront rule `/api/*` reaches both.
6. **The folder structure of the template** (`apps/backend/`, `apps/frontend/`).
7. **Only the application now**: no Terraform, Kubernetes manifests or workflows yet.
8. **Staff users are deactivated, not deleted** (`is_active = False`). `tickets_note.user_id` is
   `ON DELETE RESTRICT`, so a staff user with notes on other people's tickets cannot be deleted;
   deactivation blocks the login and the tokens but keeps their notes. Deleting a customer still
   works: their tickets and notes go with them.
9. **`SECURE_PROXY_SSL_HEADER` is not set**: Envoy listens on HTTP and sets
   `X-Forwarded-Proto: http`, and other headers could be faked through the public NLB.
   `DJANGO_CSRF_TRUSTED_ORIGINS` covers the admin form; CloudFront does the HTTPS redirect and HSTS.
10. **Migrations never run at container start**: a separate command (compose: the `migrate`
    service; Kubernetes: a Job).
11. **uv** for the Python dependencies: one tool for the Python version, the virtual environment and
    a lock file with hashes; fast, cached Docker builds.
12. **TypeScript 6.0.3**, not 7: typescript-eslint does not support 7 yet.
