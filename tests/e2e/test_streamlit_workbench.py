"""Browser acceptance test for the Streamlit workbench without model credentials."""

from __future__ import annotations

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


def test_workbench_initial_page_is_usable_in_a_real_browser(
    streamlit_url: str,
    tmp_path: Path,
) -> None:
    repository_root = Path(__file__).resolve().parents[2]
    inventory_csv = repository_root / "examples" / "demo_inventory" / "inventory.csv"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(streamlit_url, wait_until="domcontentloaded", timeout=30_000)
            page.get_by_role("heading", name="ForgeAI Agent Compiler").wait_for(
                state="visible",
                timeout=30_000,
            )
            page.get_by_text("Upload your corpus", exact=False).wait_for(
                state="visible", timeout=30_000
            )
            page.locator('input[type="file"]').first.set_input_files(str(inventory_csv))
            page.get_by_text("inventory.csv", exact=False).wait_for(timeout=30_000)
            page.get_by_role("textbox", name="Agent brief").fill(
                "Build an inventory assistant that answers stock and price questions "
                "and calculates totals from the supplied inventory table."
            )
            page.get_by_role("textbox", name="Agent brief").press("Control+Enter")
            profile_button = page.get_by_role("button", name="Profile corpus")
            try:
                profile_button.wait_for(state="visible", timeout=15_000)
            except Exception as exc:
                raise AssertionError(
                    "Profile action did not appear after upload and brief entry. "
                    f"Visible page text: {page.locator('body').inner_text()[:2500]}"
                ) from exc
            profile_button.click()
            page.get_by_text("1 · Corpus profile", exact=True).wait_for(timeout=30_000)
            console_errors: list[str] = []
            page.on("pageerror", lambda error: console_errors.append(str(error)))
            page.on(
                "console",
                lambda message: (
                    console_errors.append(message.text) if message.type == "error" else None
                ),
            )
            page.get_by_role("button", name="Confirm requirements").click()
            try:
                page.get_by_text("3 · Groundability guard", exact=True).wait_for(timeout=15_000)
            except Exception as exc:
                visible_text = page.locator("body").inner_text()
                raise AssertionError(
                    "Requirements confirmation did not reach the groundability stage. "
                    f"Visible page suffix: {visible_text[-6000:]} "
                    f"Browser errors: {console_errors}"
                ) from exc
            page.get_by_role("button", name="Run evidence coverage guard").click()
            page.get_by_role("button", name="Generate 24-case evaluation suite").click()
            page.get_by_text("Test cases generated", exact=True).wait_for(timeout=30_000)
            assert page.get_by_text("24", exact=True).is_visible()
            page.get_by_role("button", name="Compile agent specification").click()
            page.get_by_text("Agent specification compiled.", exact=True).wait_for(timeout=30_000)
        finally:
            browser.close()
