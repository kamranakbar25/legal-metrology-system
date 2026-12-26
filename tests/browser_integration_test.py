import asyncio
import sys
from playwright.async_api import async_playwright

FRONTEND = "http://127.0.0.1:8080"


async def main():
    failures = []

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        page.on("console", lambda msg: print("  [console]", msg.type, msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda exc: failures.append(f"JS error: {exc}"))

        # ---- 1. Login page ----
        await page.goto(f"{FRONTEND}/login.html")
        await page.fill("#username", "inspector1")
        await page.fill("#password", "testpass123")
        await page.click("#login-btn")
        await page.wait_for_url("**/dashboard.html", timeout=10000)
        print("OK  Login redirected to dashboard")

        # ---- 2. Dashboard loaded real data ----
        await page.wait_for_selector(".stat-card", timeout=10000)
        await page.wait_for_function(
            "document.querySelector('.stat-grid').innerText.includes('Total Inspections')", timeout=10000
        )
        stat_text = await page.inner_text(".stat-grid")
        print("OK  Dashboard stats rendered:", stat_text.replace("\n", " | ")[:120])

        # ---- 3. New Inspection ----
        await page.click("text=New Inspection")
        await page.wait_for_url("**/inspection.html")
        await page.fill("#location", "Playwright Test Market, Sector 9")
        await page.fill("#market_name", "Playwright Test Market")
        await page.fill("#seller_name", "Test Seller Co.")
        await page.click("#submit-btn")
        await page.wait_for_url("**/scanner.html*", timeout=10000)
        print("OK  Inspection created, redirected to scanner")

        # ---- 4. Create product ----
        await page.fill("#p_name", "")  # deliberately blank, same as API smoke test
        await page.fill("#p_brand", "PlaywrightBrand")
        await page.select_option("#p_category", "FOOD")
        await page.fill("#p_batch", "PW-001")
        await page.click("#create-product-btn")
        await page.wait_for_selector("#upload-card", state="visible", timeout=10000)
        print("OK  Product created, upload card visible")

        # ---- 5. Upload an image via the hidden file input ----
        import numpy as np
        import cv2
        img = np.full((400, 700, 3), 255, dtype=np.uint8)
        cv2.putText(img, "label", (30, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
        cv2.imwrite("/tmp/pw_test_image.jpg", img)

        file_input = await page.query_selector("#file-input")
        await file_input.set_input_files("/tmp/pw_test_image.jpg")
        await page.wait_for_selector(".thumb-item", timeout=5000)
        print("OK  Image thumbnail rendered after upload selection")

        # ---- 6. Start analysis (uploads + triggers scan synchronously server-side) ----
        await page.click("#start-analysis-btn")
        await page.wait_for_selector("#processing-card", state="visible", timeout=5000)
        print("OK  Processing stepper visible")

        await page.wait_for_url("**/results.html*", timeout=30000)
        print("OK  Redirected to results page after scan completed")

        # ---- 7. Results page shows real compliance data ----
        await page.wait_for_selector(".product-block", timeout=15000)
        block_text = await page.inner_text(".product-block")
        print("OK  Product compliance block rendered")
        assert "MRP" in block_text or "Net Quantity" in block_text, "Expected declaration fields not found"

        violation_rows = await page.query_selector_all(".violation-row")
        print(f"OK  {len(violation_rows)} violation row(s) rendered")
        if not violation_rows:
            failures.append("Expected at least one violation (blank product name) but found none")
        else:
            # ---- 8. Click a violation to open the evidence panel ----
            await violation_rows[0].click()
            await page.wait_for_selector("#violation-panel:not(.hidden)", timeout=5000)
            await page.wait_for_function(
                "!document.querySelector('#violation-panel-content').innerText.includes('Loading')", timeout=10000
            )
            panel_text = await page.inner_text("#violation-panel-content")
            print("OK  Violation panel opened:", panel_text.split("\n")[0])
            has_canvas = await page.query_selector("#violation-panel-content canvas")
            print("OK  Evidence canvas present:" if has_canvas else "WARN no canvas (no evidence for this violation)")
            await page.click("#close-panel-btn")

        # ---- 9. Generate report ----
        await page.click("#generate-report-btn")
        await page.wait_for_url("**/reports.html*", timeout=20000)
        await page.wait_for_function(
            "!document.querySelector('#report-card').innerText.includes('Loading report')", timeout=15000
        )
        report_card_text = await page.inner_text("#report-card")
        print("OK  Report page loaded:", report_card_text.split("\n")[0][:100])
        has_iframe = await page.query_selector("iframe")
        if not has_iframe:
            failures.append("Report PDF iframe not found — report generation may have failed")
        else:
            print("OK  PDF iframe present (report actually generated)")

        # ---- 10. History page ----
        await page.goto(f"{FRONTEND}/history.html")
        await page.wait_for_selector("#history-table tbody tr", timeout=10000)
        await page.wait_for_function(
            "!document.querySelector('#history-table tbody').innerText.includes('Loading')", timeout=10000
        )
        history_text = await page.inner_text("#history-table tbody")
        print("OK  History page loaded:", history_text.split("\n")[0][:100])

        # ---- 11. Role-gated pages: inspector should NOT see admin links ----
        sidebar_text = await page.inner_text(".sidebar nav")
        if "User Management" in sidebar_text or "Rule Management" in sidebar_text:
            failures.append("Inspector sidebar incorrectly shows admin-only links")
        else:
            print("OK  Inspector sidebar correctly hides admin-only links")

        await browser.close()

    if failures:
        print("\n" + "=" * 70)
        print("FAILURES:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    else:
        print("\n" + "=" * 70)
        print("ALL BROWSER INTEGRATION TESTS PASSED")


asyncio.run(main())
