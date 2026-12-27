"""Measure warm navigation only on the Render image in disposable agora-e2e.

From the repository root, after starting the Render e2e overlay:
    frontend/.venv/bin/python deploy/render/benchmark_navigation.py
"""

import json
import statistics
import subprocess
import time

from check_e2e import COMPOSE, ROOT
from playwright.sync_api import expect, sync_playwright


def main():
    port = subprocess.check_output(
        [*COMPOSE, "port", "render-demo", "10000"], cwd=ROOT, text=True
    ).strip()
    filesystem = subprocess.check_output(
        [*COMPOSE, "exec", "-T", "render-demo", "stat", "-f", "-c", "%T", "/app/data"],
        cwd=ROOT,
        text=True,
    ).strip()
    if port != "127.0.0.1:8602" or filesystem != "tmpfs":
        raise SystemExit("Use only the disposable Render image in agora-e2e")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto("http://localhost:8602/")
        expect(
            page.get_by_text("What do you want to practise?", exact=True)
        ).to_be_visible(timeout=90000)
        app = page.get_by_test_id("stApp")
        expect(app).to_have_attribute(
            "data-test-script-state", "notRunning", timeout=90000
        )
        results = []
        for _cycle in range(3):
            for name in ("My negotiations", "How it works", "Home"):
                started = time.perf_counter()
                page.locator(".st-key-top-nav-links").get_by_role(
                    "button", name=name, exact=True
                ).click()
                if name == "Home":
                    expect(
                        page.get_by_text("What do you want to practise?", exact=True)
                    ).to_be_visible(timeout=60000)
                else:
                    expect(
                        page.get_by_role("heading", name=name, exact=True)
                    ).to_be_visible(timeout=60000)
                expect(app).to_have_attribute(
                    "data-test-script-state", "notRunning", timeout=60000
                )
                results.append(
                    {"screen": name, "seconds": round(time.perf_counter() - started, 3)}
                )
                print(json.dumps(results[-1]), flush=True)
        browser.close()
    print(
        json.dumps(
            {
                "median_seconds": round(
                    statistics.median(row["seconds"] for row in results), 3
                )
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
