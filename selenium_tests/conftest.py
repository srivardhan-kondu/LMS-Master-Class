"""Fixtures for the Selenium UI suite.

These tests drive a REAL browser against a RUNNING app, unlike tests/ which
imports the app in-process. See STUDENT_GUIDE.md for setup, or in short:

    # terminal A (once)
    CONFIRM_SEED=yes SEED_ADMIN_PASSWORD=Admin@123 \
      SEED_LIBRARIAN_PASSWORD=Lib@123 SEED_MEMBER_PASSWORD=Mem@123 \
      ./venv/bin/python seed.py

    # terminal B
    SECRET_KEY=demo-secret ./venv/bin/python app.py

    # terminal C
    HEADLESS=1 ./venv/bin/python -m pytest selenium_tests/ --no-cov

Browser primitives live in ui.py; page locators live in pages/.
"""

import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest

# Re-exported so tests may import either from `ui` or from `conftest`.
from ui import (BASE_URL, LIBRARIAN, ADMIN, MEMBER, TIMEOUT,  # noqa: F401
                make_driver, do_login, wait_for_flash, wait_for_flash_containing,
                open_modal, fill, submit_form, select_option, option_texts,
                console_errors)

SCREENSHOT_DIR = Path(__file__).parent / 'screenshots'


@pytest.fixture(scope='session', autouse=True)
def require_running_app():
    """Fail fast with one clear message instead of a screenful of timeouts."""
    try:
        urllib.request.urlopen(f'{BASE_URL}/login', timeout=5)
    except (urllib.error.URLError, OSError) as exc:
        pytest.exit(
            f'\nThe app is not reachable at {BASE_URL} ({exc}).\n'
            f'Start it in another terminal:\n'
            f'    SECRET_KEY=demo-secret ./venv/bin/python app.py\n',
            returncode=1,
        )


# --------------------------------------------------------------------------
# Logged-in browsers, ONE PER ROLE, shared for the whole session
#
# WHY SESSION-SCOPED: routes/auth.py:17 rate-limits logins to 10 per minute per
# IP. Logging in afresh in every test trips the limiter partway through the run
# and later tests fail with 429s that look nothing like their actual subject.
# One login per role keeps the whole suite at 5 attempts, and roughly halves the
# runtime as a bonus. Never log out of these browsers.
# --------------------------------------------------------------------------

def _role_browser(credentials):
    driver = make_driver()
    do_login(driver, credentials)
    yield driver
    driver.quit()


@pytest.fixture(scope='session')
def browser():
    """Librarian session — the default for most tests."""
    yield from _role_browser(LIBRARIAN)


@pytest.fixture(scope='session')
def admin_browser():
    """Admin session — needed for delete permissions."""
    yield from _role_browser(ADMIN)


@pytest.fixture(scope='session')
def member_browser():
    """Member session — the lowest-privilege role."""
    yield from _role_browser(MEMBER)


@pytest.fixture()
def driver():
    """A fresh, logged-OUT browser for auth tests.

    Each test using this spends one login against the rate limiter, so keep the
    number of them small.
    """
    drv = make_driver()
    yield drv
    drv.quit()


# --------------------------------------------------------------------------
# Unique test data
# --------------------------------------------------------------------------

@pytest.fixture()
def unique_isbn():
    """UNIQUE isbn is enforced (books.py:113), so a hardcoded value passes once
    and then silently fails on every rerun."""
    return f'SEL-{uuid.uuid4().hex[:10].upper()}'


@pytest.fixture()
def unique_email():
    """UNIQUE email is enforced (members.py:95)."""
    return f'sel-{uuid.uuid4().hex[:8]}@example.com'


# --------------------------------------------------------------------------
# Failure diagnostics
# --------------------------------------------------------------------------

@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """Screenshot every failure — a UI failure with no picture is guesswork."""
    outcome = yield
    report = outcome.get_result()
    if report.when != 'call' or not report.failed:
        return

    for name in ('browser', 'admin_browser', 'member_browser', 'driver'):
        drv = item.funcargs.get(name)
        if drv is None:
            continue
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        path = SCREENSHOT_DIR / f'{item.name}.png'
        try:
            drv.save_screenshot(str(path))
            print(f'\nScreenshot saved: {path}')
        except Exception:        # a dead session cannot be photographed
            pass
        return
