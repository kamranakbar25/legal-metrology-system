import requests
import numpy as np
import cv2
import io
import sys

BASE = "http://127.0.0.1:8000/api"


def check(label, resp, expect=200):
    ok = resp.status_code == expect
    print(f"{'OK ' if ok else 'FAIL'} [{resp.status_code}] {label}")
    if not ok:
        print("   ", resp.text[:500])
        sys.exit(1)
    return resp


# 1. Login as inspector
r = check("login", requests.post(f"{BASE}/auth/login/", json={"username": "inspector1", "password": "testpass123"}))
data = r.json()
access = data["access"]
print("   logged in as:", data["user"]["username"], data["user"]["role"])
headers = {"Authorization": f"Bearer {access}"}

# 2. /auth/me/
check("auth/me", requests.get(f"{BASE}/auth/me/", headers=headers))

# 3. Create inspection
r = check("create inspection", requests.post(f"{BASE}/inspections/", headers=headers, json={
    "date_time": "2026-09-03T10:00:00Z",
    "location": "Test Market, Ludhiana",
    "market_name": "Test Market",
    "seller_name": "Test Seller",
    "notes": "API smoke test inspection",
}), expect=201)
inspection_id = r.json()["id"]
print("   inspection id:", inspection_id)

# 4. Create product under inspection
r = check("create product", requests.post(f"{BASE}/products/", headers=headers, json={
    "inspection": inspection_id,
    "name": "",  # deliberately blank to test NON_COMPLIANT product-name rule
    "brand": "XYZ",
    "category": "FOOD",
    "batch_number": "B123",
    "source": "PHYSICAL",
    "is_imported": False,
}), expect=201)
product_id = r.json()["id"]
print("   product id:", product_id)

# 5. Upload an image
img = np.full((400, 700, 3), 255, dtype=np.uint8)
cv2.putText(img, "label", (30, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
ok, buf = cv2.imencode(".jpg", img)
files = {"original_file": ("front.jpg", io.BytesIO(buf.tobytes()), "image/jpeg")}
r = check("upload image", requests.post(
    f"{BASE}/products/{product_id}/images/", headers=headers,
    data={"image_type": "FRONT"}, files=files,
), expect=201)
print("   image id:", r.json()["id"])

# 6. Trigger scan (runs synchronously per SCAN_RUN_SYNC=True)
r = check("trigger scan", requests.post(f"{BASE}/scan/", headers=headers, json={"product_id": product_id}), expect=201)
scan = r.json()
print("   scan stage:", scan["stage"], scan["progress_pct"], "%")
scan_id = scan["id"]

# 7. Poll scan status
check("scan status", requests.get(f"{BASE}/scan/{scan_id}/", headers=headers))

# 8. Product detail — check compliance status/score got computed
r = check("product detail", requests.get(f"{BASE}/products/{product_id}/", headers=headers))
p = r.json()
print("   compliance status:", p["latest_compliance_status"], "score:", p["latest_compliance_score"])
print("   images:", len(p["images"]))

# 9. List violations for this product
r = check("list violations", requests.get(f"{BASE}/violations/?product={product_id}", headers=headers))
# our viewset doesn't filter by product directly, so filter client-side for the check
violations = [v for v in r.json()["results"] if v["product_id"] == product_id]
print(f"   violations found: {len(violations)}")
for v in violations:
    print(f"     [{v['severity']}] {v['field']}: {v['description'][:70]}")

if not violations:
    print("FAIL: expected at least one violation (blank product name)")
    sys.exit(1)
violation_id = violations[0]["id"]

# 10. Review the violation as a reviewer
r = check("reviewer login", requests.post(f"{BASE}/auth/login/", json={"username": "reviewer1", "password": "testpass123"}))
reviewer_headers = {"Authorization": f"Bearer {r.json()['access']}"}
r = check("create review", requests.post(f"{BASE}/reviews/", headers=reviewer_headers, json={
    "violation": violation_id, "decision": "ACCEPTED", "remarks": "Confirmed via smoke test.",
}), expect=201)
print("   review decision:", r.json()["decision"])

# 11. Confirm violation's human_review_status updated
r = check("violation detail after review", requests.get(f"{BASE}/violations/{violation_id}/", headers=headers))
print("   human_review_status:", r.json()["human_review_status"])
assert r.json()["human_review_status"] == "ACCEPTED"

# 12. Dashboard
r = check("dashboard", requests.get(f"{BASE}/dashboard/", headers=headers))
d = r.json()
print("   dashboard totals:", {k: d[k] for k in ["total_inspections", "products_scanned", "high_severity_violations"]})

# 13. Generate report (PDF)
r = check("generate report", requests.post(f"{BASE}/reports/generate/", headers=headers, json={
    "inspection_id": inspection_id, "format": "both",
}), expect=201)
report = r.json()
print("   report pdf:", report["pdf_file"])
print("   report docx:", report["docx_file"])

# 14. Fetch the actual PDF bytes
pdf_url = f"http://127.0.0.1:8000{report['pdf_file']}"
r = check("fetch pdf file", requests.get(pdf_url))
print(f"   pdf size: {len(r.content)} bytes, starts with: {r.content[:5]}")
assert r.content[:4] == b"%PDF"

# 15. Rule management (admin only) — check inspector is forbidden
r = requests.post(f"{BASE}/rules/", headers=headers, json={"rule_id": "TEST"})
print(f"{'OK ' if r.status_code == 403 else 'FAIL'} [inspector blocked from rule mgmt] status={r.status_code}")
assert r.status_code == 403

# 16. Admin CAN access rule management
r = check("admin login", requests.post(f"{BASE}/auth/login/", json={"username": "admin1", "password": "testpass123"}))
admin_headers = {"Authorization": f"Bearer {r.json()['access']}"}
r = check("admin list rules", requests.get(f"{BASE}/rules/", headers=admin_headers))
print(f"   {len(r.json()['results'])} rules visible to admin")

print("\n" + "=" * 70)
print("ALL API SMOKE TESTS PASSED")
