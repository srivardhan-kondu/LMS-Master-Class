"""Selenium UI tests for the Library Management System.

Deliberately small. tests/ already covers the logic with 496 fast in-process
tests; these cover only what exists ONLY in a browser: real form posts,
Bootstrap modals, client-side validation and multi-page workflows.

Forms are submitted with the RETURN key rather than by clicking the submit
button. That is how users actually submit a form, and it avoids the trigger-click
problem documented in conftest.open_modal.
"""

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC

from conftest import (BASE_URL, LIBRARIAN, MEMBER, TIMEOUT, do_login,
                      wait_for_flash, wait_for_flash_containing, open_modal,
                      fill, submit_form)


# --------------------------------------------------------------------------
# Authentication — these use a fresh, logged-out browser
# --------------------------------------------------------------------------

def test_login_with_valid_credentials(browser):
    """Asserts against the shared session's login rather than performing another
    one — logins are a rationed resource here (see do_login's 429 note)."""
    browser.get(f'{BASE_URL}/dashboard')
    assert '/dashboard' in browser.current_url
    assert 'Dashboard Analytics' in browser.page_source


def test_login_with_invalid_credentials_shows_error(driver):
    driver.get(f'{BASE_URL}/login')
    driver.find_element(By.ID, 'username').send_keys('librarian')
    driver.find_element(By.ID, 'password').send_keys('WrongPassword' + Keys.RETURN)

    assert 'Invalid username or password' in wait_for_flash(driver)
    assert '/login' in driver.current_url          # stayed put


def test_protected_page_redirects_to_login(driver):
    driver.get(f'{BASE_URL}/books')
    WebDriverWait(driver, TIMEOUT).until(EC.url_contains('/login'))
    assert 'Please log in' in driver.page_source


def test_logout_ends_the_session(driver):
    do_login(driver, LIBRARIAN)

    # Logout is POST-only (base.html:59), so it cannot be reached with a GET
    submit_form(driver, driver.find_element(
        By.CSS_SELECTOR, "form[action*='logout'] button[type='submit']"))
    WebDriverWait(driver, TIMEOUT).until(EC.url_contains('/login'))

    driver.get(f'{BASE_URL}/books')
    WebDriverWait(driver, TIMEOUT).until(EC.url_contains('/login'))


def test_member_role_cannot_reach_the_json_reports(driver):
    do_login(driver, MEMBER)
    driver.get(f'{BASE_URL}/reports/books/json')
    body = driver.page_source
    assert 'Forbidden' in body or '403' in body


# --------------------------------------------------------------------------
# Books — the modal workflow, using the shared logged-in browser
# --------------------------------------------------------------------------

def test_add_book_through_the_modal(browser, unique_isbn):
    browser.get(f'{BASE_URL}/books')
    modal = open_modal(browser, "[data-bs-target='#addBookModal']", 'addBookModal')

    title = f'Selenium Book {unique_isbn}'
    fill(browser, modal, 'title', title)
    fill(browser, modal, 'author', 'Test Author')
    fill(browser, modal, 'isbn', unique_isbn)
    fill(browser, modal, 'category', 'Testing')
    submit_form(browser, fill(browser, modal, 'quantity', '3'))

    assert 'Book added successfully' in wait_for_flash(browser)

    # Do NOT assert `unique_isbn in page_source` on the redirected page: the
    # catalogue paginates at 10 per page and new books sort last, so that
    # assertion only holds while the database is small. Search for it instead.
    submit_form(browser, fill(browser, browser, 'search', unique_isbn))
    WebDriverWait(browser, TIMEOUT).until(EC.url_contains('search='))
    assert unique_isbn in browser.find_element(By.CSS_SELECTOR, 'table').text


def test_duplicate_isbn_is_rejected(browser, unique_isbn):
    def add():
        browser.get(f'{BASE_URL}/books')
        modal = open_modal(browser, "[data-bs-target='#addBookModal']", 'addBookModal')
        fill(browser, modal, 'title', 'Duplicate Probe')
        fill(browser, modal, 'author', 'Test Author')
        fill(browser, modal, 'isbn', unique_isbn)
        submit_form(browser, fill(browser, modal, 'category', 'Testing'))

    add()
    assert 'Book added successfully' in wait_for_flash(browser)

    add()
    assert 'already exists' in wait_for_flash(browser)


def test_search_filters_the_table(browser):
    browser.get(f'{BASE_URL}/books')

    submit_form(browser, fill(browser, browser, 'search', 'Gatsby'))

    # Wait for the SEARCH to land, not merely for a table to exist — the old
    # page has a table too, so waiting on the table is not a wait at all.
    WebDriverWait(browser, TIMEOUT).until(EC.url_contains('search=Gatsby'))

    table = browser.find_element(By.CSS_SELECTOR, 'table').text
    assert 'The Great Gatsby' in table          # seeded book
    assert '1984' not in table                  # filtered out


def test_search_with_no_matches_shows_an_empty_table(browser):
    browser.get(f'{BASE_URL}/books')
    submit_form(browser, fill(browser, browser, 'search', 'zzz-no-such-book'))
    WebDriverWait(browser, TIMEOUT).until(EC.url_contains('search=zzz'))

    assert 'The Great Gatsby' not in browser.find_element(By.CSS_SELECTOR, 'table').text


# --------------------------------------------------------------------------
# Circulation — the multi-page journey
# --------------------------------------------------------------------------

def test_issue_and_return_journey(browser):
    browser.get(f'{BASE_URL}/transactions')
    modal = open_modal(browser, "[data-bs-target='#issueBookModal']", 'issueBookModal')

    # Index 0 is the "-- Choose --" placeholder (transactions.html:157, 166)
    Select(modal.find_element(By.NAME, 'member_id')).select_by_index(1)
    Select(modal.find_element(By.NAME, 'book_id')).select_by_index(1)
    submit_form(browser, fill(browser, modal, 'days_to_due', '14'))

    assert 'successfully issued' in wait_for_flash(browser)

    # Newest loan sorts first (ordered by issue_date desc), so its Return form
    # is the first one in the table. Returning redirects back to the SAME url,
    # so wait for the RETURN message specifically — a plain flash read here
    # picks up the previous "successfully issued" alert.
    submit_form(browser, browser.find_element(
        By.CSS_SELECTOR, "form[action*='return-book'] button[type='submit']"))
    assert 'returned successfully' in wait_for_flash_containing(browser, 'returned').lower()


def test_issue_form_only_offers_available_books(browser):
    browser.get(f'{BASE_URL}/transactions')
    modal = open_modal(browser, "[data-bs-target='#issueBookModal']", 'issueBookModal')

    for option in Select(modal.find_element(By.NAME, 'book_id')).options[1:]:
        assert 'Available: 0' not in option.text


def test_issue_form_only_offers_active_members(browser):
    """Alice Williams is seeded with status='Inactive' and must not appear."""
    browser.get(f'{BASE_URL}/transactions')
    modal = open_modal(browser, "[data-bs-target='#issueBookModal']", 'issueBookModal')

    names = [o.text for o in Select(modal.find_element(By.NAME, 'member_id')).options]
    assert not any('Alice Williams' in name for name in names)


# --------------------------------------------------------------------------
# Client-side validation vs server-side rules
# --------------------------------------------------------------------------

def test_loan_duration_field_caps_at_90_in_the_browser(browser):
    """FINDING: transactions.html:174 sets max="90", but the server accepts up
    to 365 (transactions.py:94). The browser and the API disagree about the
    business rule — exactly the class of defect only UI testing surfaces."""
    browser.get(f'{BASE_URL}/transactions')
    modal = open_modal(browser, "[data-bs-target='#issueBookModal']", 'issueBookModal')

    days = modal.find_element(By.NAME, 'days_to_due')
    assert days.get_attribute('min') == '1'
    assert days.get_attribute('max') == '90', 'UI cap changed — recheck the server range'


def test_book_quantity_field_enforces_a_minimum_of_one(browser):
    browser.get(f'{BASE_URL}/books')
    modal = open_modal(browser, "[data-bs-target='#addBookModal']", 'addBookModal')
    quantity = modal.find_element(By.CSS_SELECTOR, "input[name='quantity']")
    assert quantity.get_attribute('min') == '1'
    assert quantity.get_attribute('type') == 'number'


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

@pytest.mark.parametrize('tile', [
    'Total Books', 'Available Books', 'Issued Books', 'Total Members',
])
def test_dashboard_shows_every_metric_tile(browser, tile):
    browser.get(f'{BASE_URL}/dashboard')
    assert tile in browser.page_source


def test_sidebar_links_to_every_section(browser):
    browser.get(f'{BASE_URL}/dashboard')
    sidebar = browser.find_element(By.ID, 'sidebar').text
    for section in ('Dashboard', 'Books', 'Members', 'Transactions', 'Reports'):
        assert section in sidebar
