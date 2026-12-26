# Deployment Framework

This document describes how to deploy the Legal Metrology Compliance System,
from local development through to a production-style multi-container setup.

## Architecture recap

```
                        ┌─────────────────────┐
   Browser  ────────►   │ Nginx (static files)│  :5500
                        └─────────────────────┘
                                  │  fetch() calls
                                  ▼
                        ┌─────────────────────┐
                        │  Django + Gunicorn  │  :5500
                        │  (REST API)         │
                        └──────────┬──────────┘
                                   │
                 ┌─────────────────┼─────────────────┐
                 ▼                 ▼                 ▼
          ┌────────────┐   ┌─────────────┐   ┌───────────────┐
          │ PostgreSQL │   │    Redis    │   │ Celery worker │
          │  (data)    │   │  (broker)   │◄──┤ (OCR/rules)   │
          └────────────┘   └─────────────┘   └───────────────┘
```

- **Frontend**: static HTML/CSS/JS, servable by any static file host (Nginx,
  S3+CloudFront, Netlify, etc.) — it only needs to reach the backend's API
  over HTTPS/CORS.
- **Backend**: stateless Django/DRF process — horizontally scalable behind a
  load balancer since all state lives in Postgres/Redis/media storage, not
  in-process.
- **Celery worker(s)**: run the OCR + rule-engine pipeline asynchronously,
  scale independently of the API (e.g. more workers during peak inspection
  hours). Verified in development with a real worker consuming from a real
  Redis broker — see `tests/celery_integration_test.py`.
- **Media storage**: local disk by default (`media/` volume); swap
  `DEFAULT_FILE_STORAGE` to an S3-compatible backend (`django-storages`) for
  multi-instance deployments so all API/worker instances see the same files.

## Environments

### A. Local development (no containers)

Covered in the top-level `README.md`'s Quick Start. SQLite, synchronous scan
execution (`SCAN_RUN_SYNC=True`), no Redis/Celery/Postgres required.

### B. Docker Compose (single-host, demo/staging)

```bash
cp backend/.env.example backend/.env   # edit as needed
docker compose up --build
```

This brings up Postgres, Redis, the Django API (Gunicorn, 3 workers), a
Celery worker, and Nginx serving the frontend — see `docker-compose.yml` at
the repo root and `backend/Dockerfile`.

**Note on this repository's verification**: the Dockerfile and Compose file
are written to the standard Docker/Compose spec and have been YAML/syntax-
validated, but Docker itself was not available in the sandboxed environment
this project was built and tested in, so the containers were not build-
tested end-to-end. Before relying on this in production, run
`docker compose up --build` yourself and confirm all services start cleanly
— the individual pieces (Django, Celery, Postgres, Redis, Nginx) were each
verified independently outside containers (see the main README's "verified
end-to-end flows" section).

Services:
| Service | Purpose | Port |
|---|---|---|
| `db` | PostgreSQL 16 | internal only |
| `redis` | Celery broker/backend | internal only |
| `backend` | Django API via Gunicorn (runs migrate + seed_rules on start) | 8000 |
| `celery_worker` | Async OCR/rule-engine execution | — |
| `frontend` | Nginx serving the static frontend | 8080 |

### C. Production considerations beyond Compose

For a real production deployment, additionally:

1. **Secrets**: never ship `.env` with real values in an image; inject via
   your platform's secret manager (not committed to version control).
2. **`DEBUG=False`**, set a real `DJANGO_SECRET_KEY`, restrict
   `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` to your real domains.
3. **HTTPS**: terminate TLS at a load balancer/reverse proxy in front of both
   Nginx (frontend) and Gunicorn (backend) — this project does not configure
   TLS itself.
4. **Media storage**: move off local disk to S3/GCS/Azure Blob via
   `django-storages` so backend/worker instances share files and survive
   container restarts.
5. **Static files**: run `python manage.py collectstatic` and serve
   `staticfiles/` (Django admin's CSS/JS) via Nginx or a CDN, not Gunicorn.
6. **Database backups**: enable automated Postgres backups (managed DB
   service, or `pg_dump` on a schedule) — inspection/violation history is
   the system's core value and must not be lost.
7. **Horizontal scaling**: `backend` and `celery_worker` are both stateless
   and can be scaled to multiple replicas independently; `redis`/`db` should
   use managed/clustered services at scale rather than the single containers
   in the demo Compose file.
8. **Monitoring**: add Celery task monitoring (Flower or equivalent) and
   Django error tracking (Sentry or equivalent) — not included in this MVP.
9. **Migrations on deploy**: run `python manage.py migrate` as a release
   step (already automated in the Compose `backend` command) before new
   application code starts serving traffic.

## Environment variables reference

See `backend/.env.example` for the full list. Key ones for deployment:

| Variable | Purpose | Production guidance |
|---|---|---|
| `DJANGO_SECRET_KEY` | Django cryptographic signing | Generate a real random value; never reuse the dev default |
| `DJANGO_DEBUG` | Debug mode | `False` in production |
| `DJANGO_ALLOWED_HOSTS` | Valid `Host` headers | Your real domain(s) only |
| `DB_ENGINE`/`DB_*` | Database connection | Point at managed Postgres in production |
| `CELERY_BROKER_URL`/`CELERY_RESULT_BACKEND` | Redis connection | Point at managed Redis in production |
| `SCAN_RUN_SYNC` | Sync vs. async scan execution | `False` in production (use Celery) |
| `CORS_ALLOWED_ORIGINS` | Which frontends may call the API | Your real frontend domain(s) only |

## Where to go next

For the full system architecture (data flow, DB design, rule engine
internals, OCR pipeline design) see the original architecture blueprint
produced during planning, and the module-by-module `README.md` notes
throughout `backend/*/` — most non-trivial modules carry a docstring
explaining the design rationale, not just what the code does.
