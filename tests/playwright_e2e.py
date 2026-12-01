import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FILE_TEXT = '<img src=x onerror="window.e2eInjected=true">'
MEMORY_TEXT = '<svg onload="window.e2eInjected=true">remembered text'


@pytest.fixture(scope="session")
def app_url(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("turnstone-e2e")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    env = os.environ.copy()
    env["DB_PATH"] = str(data_dir / "turnstone.sqlite3")
    env["CHROMA_PERSIST_DIR"] = str(data_dir / "chroma")
    log_path = data_dir / "uvicorn.log"
    log_file = log_path.open("w+", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"

    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                with urlopen(f"{base_url}/api/health", timeout=1) as response:
                    if response.status == 200:
                        yield base_url
                        return
            except (OSError, URLError):
                time.sleep(0.2)

        log_file.flush()
        raise RuntimeError(f"Turnstone failed to start. Server log:\n{log_path.read_text(encoding='utf-8')}")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        log_file.close()


@pytest.fixture
def browser_page(app_url: str):
    with sync_playwright() as playwright:
        browser: Browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(5000)
        yield page
        browser.close()


def test_main_user_workflows(app_url: str, browser_page: Page):
    page = browser_page
    page_errors = []
    console_errors = []
    failed_requests = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
    page.on("requestfailed", lambda request: failed_requests.append(f"{request.method} {request.url}: {request.failure}"))

    health = page.request.get(f"{app_url}/api/health")
    assert health.status == 200
    assert health.json() == {"status": "ok"}

    watched_folders = []
    files = [{"path": FILE_TEXT, "chunk_count": 2, "last_indexed": 1}]
    memories = [{"category": "fact", "content": MEMORY_TEXT, "created_at": 1}]

    def mock_api(route):
        request = route.request
        path = request.url.removeprefix(app_url)
        status = 200

        if path == "/api/roles":
            body = [{"id": "chief_of_staff", "name": "Chief of Staff"}, {"id": "researcher", "name": "Researcher"}]
        elif path.endswith("/history"):
            body = [{"speaker": "assistant", "content": "Welcome back"}]
        elif path == "/api/folders" and request.method == "GET":
            body = watched_folders
        elif path == "/api/folders" and request.method == "POST":
            folder = request.post_data_json["path"]
            watched_folders.append(folder)
            body = {"status": "watching", "path": folder}
        elif path == "/api/folders" and request.method == "DELETE":
            folder = request.post_data_json["path"]
            watched_folders.remove(folder)
            body = {"status": "removed", "path": folder}
        elif path == "/api/files":
            body = files
        elif path == "/api/reindex":
            body = {"indexed": 1, "skipped": 0, "failed": 0}
        elif path == "/api/memories" and request.method == "GET":
            body = memories
        elif path == "/api/memories/build":
            body = {"facts_added": 1}
        elif path == "/api/chat" and request.method == "POST":
            body = {"answer": "Here is the grounded answer."}
        else:
            status = 404
            body = {"detail": f"Unexpected test request: {request.method} {path}"}

        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    page.route("**/api/**", mock_api)
    page.goto(app_url, wait_until="networkidle")

    expect(page.locator("#role-select option")).to_have_count(2)
    expect(page.locator("#messages .assistant")).to_have_text("Welcome back")
    expect(page.locator("#file-list")).to_contain_text(FILE_TEXT)
    expect(page.locator("#file-list img")).to_have_count(0)
    expect(page.locator("#memory-list")).to_contain_text(MEMORY_TEXT)
    expect(page.locator("#memory-list svg")).to_have_count(0)

    folder_path = "C:\\Users\\O'Brien\\Notes"
    page.locator("#folder-input").fill(folder_path)
    page.locator("#add-folder-btn").click()
    expect(page.locator("#folder-list")).to_contain_text(folder_path)
    expect(page.locator("#reindex-status")).to_have_text("Indexed 1, skipped 0, failed 0")
    page.locator("#folder-list button").click()
    expect(page.locator("#folder-list")).to_have_text("No folders watched yet")

    page.locator("#role-select").select_option("researcher")
    expect(page.locator("#messages .assistant")).to_have_text("Welcome back")
    page.locator("#message-input").fill("Summarize my notes")
    page.locator("#send-btn").click()
    expect(page.locator("#messages .user")).to_have_text("Summarize my notes")
    expect(page.locator("#messages .assistant").last).to_have_text("Here is the grounded answer.")

    assert page.evaluate("window.e2eInjected === true") is False
    assert page_errors == []
    assert console_errors == []
    assert failed_requests == []