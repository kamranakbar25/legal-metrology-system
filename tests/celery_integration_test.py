import requests, time, io
import numpy as np, cv2

BASE = "http://127.0.0.1:8000/api"

r = requests.post(f"{BASE}/auth/login/", json={"username": "celery_test_inspector", "password": "testpass123"})
assert r.status_code == 200, r.text
headers = {"Authorization": f"Bearer {r.json()['access']}"}
print("OK  logged in")

r = requests.post(f"{BASE}/inspections/", headers=headers, json={
    "date_time": "2026-09-04T10:00:00Z", "location": "Celery Test Market",
})
assert r.status_code == 201, r.text
inspection_id = r.json()["id"]
print("OK  inspection created:", inspection_id)

r = requests.post(f"{BASE}/products/", headers=headers, json={
    "inspection": inspection_id, "name": "Celery Test Product", "brand": "CT",
    "category": "FOOD", "source": "PHYSICAL", "is_imported": False,
})
assert r.status_code == 201, r.text
product_id = r.json()["id"]
print("OK  product created:", product_id)

img = np.full((300, 500, 3), 255, dtype=np.uint8)
ok, buf = cv2.imencode(".jpg", img)
files = {"original_file": ("front.jpg", io.BytesIO(buf.tobytes()), "image/jpeg")}
r = requests.post(f"{BASE}/products/{product_id}/images/", headers=headers, data={"image_type": "FRONT"}, files=files)
assert r.status_code == 201, r.text
print("OK  image uploaded")

# --- This is the key test: with SCAN_RUN_SYNC=False, the trigger response
# should come back QUEUED (not DONE), because the actual work happens in
# the separate Celery worker process, asynchronously. ---
t0 = time.time()
r = requests.post(f"{BASE}/scan/", headers=headers, json={"product_id": product_id})
assert r.status_code == 201, r.text
scan = r.json()
scan_id = scan["id"]
elapsed_trigger = time.time() - t0
print(f"OK  scan triggered: id={scan_id} stage={scan['stage']} (response took {elapsed_trigger:.3f}s)")

if scan["stage"] == "DONE":
    print("FAIL: scan came back DONE synchronously — SCAN_RUN_SYNC=False was not respected!")
    raise SystemExit(1)
elif scan["stage"] == "QUEUED":
    print("PASS: scan correctly queued for async execution rather than run synchronously")
else:
    print(f"NOTE: scan stage was '{scan['stage']}' immediately after trigger (worker may have raced ahead)")

# --- Now poll for the Celery worker to actually pick it up and finish it ---
print("Polling for the Celery worker to complete the scan...")
final_stage = None
for i in range(30):
    r = requests.get(f"{BASE}/scan/{scan_id}/", headers=headers)
    s = r.json()
    print(f"  t+{i}s: stage={s['stage']} progress={s['progress_pct']}%")
    if s["stage"] in ("DONE", "FAILED"):
        final_stage = s["stage"]
        break
    time.sleep(1)

if final_stage == "DONE":
    print("PASS: Celery worker picked up the task from Redis and completed the pipeline asynchronously")
elif final_stage == "FAILED":
    print("FAIL: scan failed:", s.get("error_message"))
    raise SystemExit(1)
else:
    print("FAIL: scan did not complete within timeout — worker may not have processed the task")
    raise SystemExit(1)

# Confirm actual pipeline output exists (not just a status flip)
r = requests.get(f"{BASE}/products/{product_id}/", headers=headers)
p = r.json()
print(f"OK  product has {len(p['images'])} image(s), compliance status={p['latest_compliance_status']}, score={p['latest_compliance_score']}")
assert p["latest_compliance_status"] is not None, "Expected compliance checks to have been created by the async worker"

print("\n" + "=" * 70)
print("ASYNC CELERY EXECUTION TEST PASSED")
