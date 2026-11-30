"""Browser acceptance test for the Streamlit workbench without model credentials."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture
def streamlit_url() -> Iterator[str]:
    hosted_url = os.getenv("FORGEAI_HOSTED_URL", "").strip().rstrip("/")
    if hosted_url:
        deadline = time.monotonic() + 120
        health_url = f"{hosted_url}/_stcore/health"
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(health_url, timeout=5) as response:
                    if response.status == 200:
                        yield hosted_url
                        return
            except (OSError, urllib.error.URLError):
                time.sleep(2)
        pytest.fail(f"Hosted Streamlit app did not become healthy: {health_url}")

    repository_root = Path(__file__).resolve().parents[2]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(repository_root / "app.py"),
            "--server.headless=true",
            f"--server.port={port}",
            "--browser.gatherUsageStats=false",
        ],
        cwd=repository_root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail("Streamlit exited before its health endpoint became ready.")
            try:
                with urllib.request.urlopen(f"{url}/_stcore/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except (OSError, urllib.error.URLError):
                time.sleep(0.25)
        else:
            pytest.fail("Streamlit did not become healthy within 60 seconds.")
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def test_workbench_initial_page_is_usable_in_a_real_browser(streamlit_url: str) -> None:
    repository_root = Path(__file__).resolve().parents[2]
    inventory_csv = repository_root / "examples" / "demo_inventory" / "inventory.csv"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_viewport_size({"width": 1280, "height": 800})
            heading = page.get_by_role("heading", name="ForgeAI Agent Compiler")
            for attempt in range(3):
                try:
                    page.goto(streamlit_url, wait_until="domcontentloaded", timeout=60_000)
                    heading.wait_for(state="visible", timeout=60_000)
                    break
                except Exception as exc:
                    if attempt == 2:
                        try:
                            body_text = page.locator("body").inner_text(timeout=5_000)
                        except Exception:
                            body_text = "<page body unavailable>"
                        pytest.fail(
                            "The hosted Streamlit workbench did not render its main heading "
                            f"after {attempt + 1} attempts. URL={page.url!r}; "
                            f"title={page.title()!r}; body={body_text[:2000]!r}; error={exc}"
                        )
                    time.sleep(5)
            tablist = page.get_by_role("tablist")
            tab_buttons = tablist.get_by_role("tab")
            tab_buttons.first.wait_for(state="visible", timeout=15_000)
            assert tab_buttons.count() == 4
            tab_buttons.nth(1).click()
            page.get_by_role("heading", name="Evaluation and Diff Audit").wait_for()
            tab_buttons.nth(0).click()
            upload_label = page.get_by_text(
                "Upload your corpus (PDF, CSV, TXT, Markdown)",
                exact=True,
            )
            upload_label.wait_for(state="visible", timeout=15_000)
            assert upload_label.is_visible()
            file_input = page.locator('[data-testid="stFileUploaderDropzone"] input[type="file"]')
            file_input.set_input_files(
                [
                    {
                        "name": inventory_csv.name,
                        "mimeType": "text/csv",
                        "buffer": inventory_csv.read_bytes(),
                    },
                    {
                        "name": "stock_notes.txt",
                        "mimeType": "text/plain",
                        "buffer": (
                            b"Inventory transfer requests require an approved receiving site.\n"
                            b"Damaged stock must be isolated before reconciliation.\n"
                            b"Cycle counts are recorded against the part identifier.\n"
                        ),
                    },
                ]
            )
            page.get_by_text("inventory.csv", exact=False).wait_for(timeout=30_000)
            page.get_by_text("stock_notes.txt", exact=False).wait_for(timeout=30_000)
            status_widget = page.locator('[data-testid="stStatusWidget"]')
            if status_widget.count():
                status_widget.wait_for(state="hidden", timeout=30_000)
            brief_input = page.get_by_role("textbox", name="Agent brief")
            brief_input.fill(
                "Build an inventory assistant that answers stock and price questions "
                "and calculates totals from the supplied inventory table."
            )
            brief_input.press("Control+Enter")
            profile_button = page.get_by_role("button", name="Profile corpus")
            try:
                profile_button.wait_for(timeout=30_000)
            except Exception as exc:
                pytest.fail(
                    "Upload and brief did not produce the profile action. "
                    f"Current Streamlit page: {page.locator('body').inner_text()[:1200]} "
                    f"Original error: {exc}"
                )
            profile_button.click()
            page.get_by_text("1 · Corpus profile", exact=True).wait_for(timeout=30_000)
            page.get_by_role("button", name="Confirm requirements").click()
            page.get_by_text("3 · Groundability guard", exact=True).wait_for(timeout=30_000)
            page.get_by_role("button", name="Run evidence coverage guard").click()
            page.get_by_role("button", name="Generate 24-case evaluation suite").click()
            page.get_by_text("Test cases generated", exact=True).wait_for(timeout=30_000)
            page.get_by_role("button", name="Compile agent specification").click()
            page.get_by_text("Agent specification compiled.", exact=True).wait_for(timeout=30_000)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
