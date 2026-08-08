"""Role-based access control AS THE USER SEES IT.

tests/test_security_rbac.py already proves the SERVER refuses unauthorised
writes. These tests prove the UI does not offer buttons the user cannot use —
a different defect class: a visible-but-forbidden control is a bug even when the
server correctly rejects the request.

Template gates under test:
    books.html:11        Add Book        Admin, Librarian
    books.html:93        Delete book     Admin only
    members.html:11      Add Member      Admin, Librarian
    members.html:84      Delete member   Admin only
    transactions.html:11 Issue Book      Admin, Librarian
    transactions.html:89 Return          Admin, Librarian
"""

import pytest

from ui import BASE_URL
from pages import BooksPage, MembersPage, TransactionsPage, ReportsPage

pytestmark = pytest.mark.security


# --------------------------------------------------------------------------
# Books
# --------------------------------------------------------------------------

def test_librarian_sees_add_but_not_delete(browser):
    page = BooksPage(browser).open()
    assert page.can_add() is True
    assert page.can_delete() is False


def test_admin_sees_add_and_delete(admin_browser):
    page = BooksPage(admin_browser).open()
    assert page.can_add() is True
    assert page.can_delete() is True


def test_member_sees_neither_add_nor_delete(member_browser):
    page = BooksPage(member_browser).open()
    assert page.can_add() is False
    assert page.can_delete() is False


# --------------------------------------------------------------------------
# Members
# --------------------------------------------------------------------------

def test_librarian_cannot_see_member_delete(browser):
    page = MembersPage(browser).open()
    assert page.can_add() is True
    assert page.can_delete() is False


def test_admin_can_see_member_delete(admin_browser):
    page = MembersPage(admin_browser).open()
    assert page.can_delete() is True


def test_member_role_sees_no_member_controls(member_browser):
    page = MembersPage(member_browser).open()
    assert page.can_add() is False
    assert page.can_delete() is False


# --------------------------------------------------------------------------
# Circulation
# --------------------------------------------------------------------------

def test_staff_can_see_circulation_controls(browser):
    page = TransactionsPage(browser).open()
    assert page.can_issue() is True


def test_member_role_cannot_see_circulation_controls(member_browser):
    page = TransactionsPage(member_browser).open()
    assert page.can_issue() is False
    assert page.can_return() is False


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

def test_member_role_is_refused_the_json_endpoints(member_browser):
    """reports.py:11-14 aborts with a real 403 here, unlike the flash+redirect
    used elsewhere."""
    for name in ('books', 'members', 'fines'):
        member_browser.get(f'{BASE_URL}/reports/{name}/json')
        body = member_browser.page_source
        assert 'Forbidden' in body or '403' in body, f'{name} was not refused'


def test_staff_can_read_the_json_endpoints(browser):
    for name in ('books', 'members', 'fines'):
        browser.get(f'{BASE_URL}/reports/{name}/json')
        assert 'Forbidden' not in browser.page_source


def test_reports_page_itself_is_open_to_the_member_role(member_browser):
    """OBSERVATION, not a pass: /reports has no role guard (only its JSON
    endpoints do), so a Member can read the aggregate financial figures.
    Confirm against the SRS — if that is unintended it is a real defect."""
    page = ReportsPage(member_browser).open()
    assert 'Fines Overview' in page.stat_headings()


# --------------------------------------------------------------------------
# Role badge
# --------------------------------------------------------------------------

@pytest.mark.parametrize('fixture_name,expected_role', [
    ('browser', 'Librarian'),
    ('admin_browser', 'Admin'),
    ('member_browser', 'Member'),
])
def test_navbar_shows_the_signed_in_role(request, fixture_name, expected_role):
    """base.html:54 renders the role in a badge."""
    drv = request.getfixturevalue(fixture_name)
    drv.get(f'{BASE_URL}/dashboard')
    assert expected_role in drv.page_source
