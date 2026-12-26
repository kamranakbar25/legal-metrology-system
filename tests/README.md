# Verification tests

These are the actual scripts used to verify this project end-to-end during
development — included so you can re-run them yourself.

- `api_smoke_test.py` — full HTTP API flow (login → inspection → product →
  image upload → scan → violations → review → dashboard → report generation).
  Requires: `pip install requests opencv-python-headless numpy`, backend
  running on `http://127.0.0.1:8000`, and `inspector1`/`admin1`/`reviewer1`
  test users (password `testpass123`) already created.

- `browser_integration_test.py` — the same flow driven through the real
  rendered frontend UI via Playwright. Requires: `pip install playwright
  opencv-python-headless numpy && playwright install chromium`, backend on
  `:8000`, frontend on `:8080` (`python -m http.server 8080` from `frontend/`).

- `celery_integration_test.py` — verifies async scan execution actually
  goes through Redis + a separate Celery worker process rather than running
  synchronously. Requires Redis running, a Celery worker started with
  `SCAN_RUN_SYNC=False celery -A config worker --loglevel=info` (run from
  `backend/`), and Django also started with `SCAN_RUN_SYNC=False`.
