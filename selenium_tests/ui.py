"""Low-level Selenium primitives shared by conftest.py and the page objects.

Everything that knows HOW to talk to the browser lives here. Fixtures live in
conftest.py; page-specific locators live in pages/.

TWO ENVIRONMENT FACTS SHAPE THIS MODULE — read `fill` and `open_modal` before
changing anything.
"""

import os

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (NoSuchElementException,
                                        StaleElementReferenceException,
                                        TimeoutException)

BASE_URL = os.environ.get('LMS_BASE_URL', 'http://127.0.0.1:5001')
LIBRARIAN = ('librarian', 'Lib@123')
ADMIN = ('admin', 'Admin@123')
MEMBER = ('member', 'Mem@123')
TIMEOUT = 10


def make_driver():
    options = Options()
    if os.environ.get('HEADLESS'):
        options.add_argument('--headless=new')
    options.add_argument('--window-size=1400,1000')
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    # Explicit waits ONLY — adding implicitly_wait makes timeouts erratic.
    return webdriver.Chrome(options=options)


def do_login(driver, credentials=LIBRARIAN):
    """Log in and BLOCK until the dashboard is actually loaded.

    click() does not wait for navigation, so asserting straight after a click
    reads the PREVIOUS page and fails on a login that actually succeeded.
    """
    username, password = credentials
    driver.get(f'{BASE_URL}/login')
    driver.find_element(By.ID, 'username').send_keys(username)
    driver.find_element(By.ID, 'password').send_keys(password)
    driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
    try:
        WebDriverWait(driver, TIMEOUT).until(EC.url_contains('/dashboard'))
    except TimeoutException:
        body = driver.page_source
        if 'Too many login attempts' in body:
            pytest.fail(
                'RATE LIMITED (HTTP 429). routes/auth.py:17 allows 10 login '
                'attempts per minute per IP and this suite spends 5 per full '
                'run, so two runs inside the same minute trip it. '
                'Wait 60 seconds and run again.')
        pytest.fail(f'login as {username!r} never reached /dashboard; '
                    f'still at {driver.current_url}')


def wait_for_flash(driver, timeout=TIMEOUT):
    """Return the text of the flash alert the app rendered."""
    return WebDriverWait(driver, timeout).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, '.alert'))).text


def wait_for_flash_containing(driver, needle, timeout=TIMEOUT):
    """Wait for a flash alert whose text contains `needle`.

    Needed when an action redirects back to the SAME url: the previous action's
    alert lingers, so a plain wait_for_flash() can read the stale message.
    """
    def _check(drv):
        try:
            text = drv.find_element(By.CSS_SELECTOR, '.alert').text
        except (NoSuchElementException, StaleElementReferenceException):
            return False
        return text if needle.lower() in text.lower() else False

    return WebDriverWait(driver, timeout).until(_check)


def open_modal(driver, trigger_css, modal_id):
    """Open a Bootstrap modal and wait for it to become visible.

    WHY NOT A NATIVE CLICK ON THE TRIGGER — OBSERVED, CAUSE NOT PROVEN:
    A native Selenium click on these triggers is a silent no-op. Measured with a
    capture-phase listener on `document`, it produces NO events at all, raises no
    exception and causes no navigation, so the modal never opens. Not a locator
    problem: exactly one element matches, is_displayed() is True, and
    document.elementFromPoint at its centre returns the button itself. Bootstrap
    is loaded and its CSS applied, and a JS-dispatched click DOES open the modal.
    The login page's submit button shares the same CSS class and its native click
    works, so the class is not the cause. Identical headed and headless.

    We therefore assert the trigger's contract explicitly and then open the modal
    through Bootstrap's own JS API. The opening GESTURE is not user-simulated;
    everything inside the modal still is.
    """
    trigger = WebDriverWait(driver, TIMEOUT).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, trigger_css)))
    assert trigger.get_attribute('data-bs-toggle') == 'modal'
    assert trigger.get_attribute('data-bs-target') == f'#{modal_id}'

    driver.execute_script(
        'new bootstrap.Modal(document.getElementById(arguments[0])).show()',
        modal_id)
    return WebDriverWait(driver, TIMEOUT).until(
        EC.visibility_of_element_located((By.ID, modal_id)))


def fill(driver, scope, field, value):
    """Set a form field's value, scoped to a container. Works for input+textarea.

    SCOPING MATTERS: `name="title"` appears in EVERY hidden per-book edit modal
    (books.html:106) and those render BEFORE the add modal (books.html:195), so
    an unscoped By.NAME lookup grabs a hidden field and raises
    ElementNotInteractableException.

    WHY NOT send_keys() — MEASURED LIMITATION OF THIS ENVIRONMENT:
    On the app's AUTHENTICATED pages (/books, /members, /transactions),
    Chrome 151 + ChromeDriver 151 accept focus from .click() —
    document.activeElement becomes the target — but .send_keys() leaves the value
    an empty string. Reads and execute_script() work normally, and the SAME
    send_keys() works on /login, so this is specific to the authenticated layout.
    Unchanged by window size (1400x1000 and 1400x3000); identical headed and
    headless. Firefox was unavailable to cross-check.

    Values are therefore set through the DOM with `input` and `change` events
    dispatched, so any listener sees what a real keystroke would produce.
    WHAT THIS DOES NOT TEST: real key handling, input masking, live validation.
    """
    element = scope.find_element(By.CSS_SELECTOR, f"[name='{field}']")
    driver.execute_script(
        """
        const [el, val] = arguments;
        el.value = val;
        el.dispatchEvent(new Event('input',  {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
        """,
        element, str(value))
    return element


def select_option(scope, field, visible_text=None, index=None):
    """Choose an option in a <select>. Selenium's Select helper works normally."""
    dropdown = Select(scope.find_element(By.CSS_SELECTOR, f"select[name='{field}']"))
    if visible_text is not None:
        dropdown.select_by_visible_text(visible_text)
    else:
        dropdown.select_by_index(index)
    return dropdown


def option_texts(scope, field):
    """Every option label in a <select>, placeholder included."""
    return [o.text for o in
            Select(scope.find_element(By.CSS_SELECTOR, f"select[name='{field}']")).options]


def submit_form(driver, element):
    """Submit the form containing `element`.

    Uses HTMLFormElement.submit() because clicking the submit button does not
    register — see the note in fill(). NOTE: form.submit() bypasses HTML5
    client-side validation, so tests about `required` or `min`/`max` must assert
    on the ATTRIBUTES instead.
    """
    driver.execute_script('arguments[0].form.submit()', element)


def console_errors(driver, needle=None):
    """Browser console entries, optionally filtered. Used to catch CSP breakage."""
    entries = [e['message'] for e in driver.get_log('browser')]
    if needle:
        entries = [e for e in entries if needle.lower() in e.lower()]
    return entries
