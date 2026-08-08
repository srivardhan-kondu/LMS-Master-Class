"""Members CRUD through the UI, written with page objects.

Contrast with test_lms_ui.py, which uses raw locators. Same app, same browser —
this style is what survives a UI redesign, because every locator lives in
pages/members_page.py.
"""

import pytest

from pages import MembersPage, TransactionsPage

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------
# Create
# --------------------------------------------------------------------------

def test_add_member(browser, unique_email):
    page = MembersPage(browser).open()
    page.add_member(name='Richard Hendricks', email=unique_email)

    assert 'Member added successfully' in page.flash()

    page.open().search(unique_email)
    assert unique_email in page.table_text()


def test_added_member_defaults_to_active_and_regular(browser, unique_email):
    page = MembersPage(browser).open()
    page.add_member(name='Default Probe', email=unique_email)
    page.flash()

    row = page.open().search(unique_email).table_text()
    assert 'Active' in row
    assert 'Regular' in row


def test_premium_membership_type_is_stored(browser, unique_email):
    page = MembersPage(browser).open()
    page.add_member(name='Premium Probe', email=unique_email,
                    membership_type='Premium')
    page.flash()

    assert 'Premium' in page.open().search(unique_email).table_text()


def test_duplicate_email_is_rejected(browser, unique_email):
    page = MembersPage(browser).open()
    page.add_member(name='First', email=unique_email)
    assert 'Member added successfully' in page.flash()

    page.open().add_member(name='Second', email=unique_email)
    assert 'already exists' in page.flash()


def test_email_is_normalised_to_lowercase(browser, unique_email):
    page = MembersPage(browser).open()
    page.add_member(name='Case Probe', email=unique_email.upper())
    page.flash()

    assert unique_email.lower() in page.open().search(unique_email).table_text()


@pytest.mark.parametrize('bad_email', ['not-an-email', 'missing@tld', '@example.com'])
def test_server_rejects_malformed_email(browser, bad_email):
    """The email input is type="email", but form.submit() bypasses HTML5
    validation — which is exactly how a scripted client would post. This proves
    the SERVER validates too (members.py:10) rather than trusting the browser."""
    page = MembersPage(browser).open()
    page.add_member(name='Bad Email Probe', email=bad_email)

    assert 'valid email' in page.flash().lower()


@pytest.mark.parametrize('bad_phone', ['123', 'abcdefgh'])
def test_server_rejects_malformed_phone(browser, unique_email, bad_phone):
    page = MembersPage(browser).open()
    page.add_member(name='Bad Phone Probe', email=unique_email, phone=bad_phone)

    assert 'phone' in page.flash().lower()


# --------------------------------------------------------------------------
# Read / search
# --------------------------------------------------------------------------

@pytest.mark.parametrize('term,expected', [
    ('John Doe', 'john@example.com'),        # by name
    ('jane@example.com', 'Jane Smith'),      # by email
    ('5551234567', 'Bob Johnson'),           # by phone
])
def test_search_matches_name_email_and_phone(browser, term, expected):
    """Against the seeded members from seed.py:70-75."""
    page = MembersPage(browser).open().search(term)
    assert expected in page.table_text()


def test_search_with_no_matches_returns_nothing(browser):
    page = MembersPage(browser).open().search('zzz-no-such-member')
    assert 'John Doe' not in page.table_text()


# --------------------------------------------------------------------------
# Update
# --------------------------------------------------------------------------

def test_edit_member_name(browser, unique_email):
    page = MembersPage(browser).open()
    page.add_member(name='Before Rename', email=unique_email)
    page.flash()

    page.open().search(unique_email)
    page.edit_member(unique_email, name='After Rename')
    assert 'Member updated successfully' in page.flash()

    assert 'After Rename' in page.open().search(unique_email).table_text()


def test_deactivating_a_member_removes_them_from_the_issue_dropdown(browser,
                                                                   unique_email):
    """A cross-page consequence: only Active members are offered for issuing
    (transactions.py:54). This is the kind of flow UI tests exist for."""
    members = MembersPage(browser).open()
    members.add_member(name='Soon Inactive', email=unique_email)
    members.flash()

    transactions = TransactionsPage(browser).open()
    assert any('Soon Inactive' in option for option in transactions.member_options())

    members.open().search(unique_email)
    members.edit_member(unique_email, status='Inactive')
    members.flash()

    transactions = TransactionsPage(browser).open()
    assert not any('Soon Inactive' in option
                   for option in transactions.member_options())


# --------------------------------------------------------------------------
# Delete
# --------------------------------------------------------------------------

def test_admin_can_delete_a_member(admin_browser, unique_email):
    page = MembersPage(admin_browser).open()
    page.add_member(name='Delete Me', email=unique_email)
    page.flash()

    page.open().search(unique_email)
    page.delete_member(unique_email)
    assert 'Member deleted successfully' in page.flash()

    assert unique_email not in page.open().search(unique_email).table_text()


def test_member_with_an_active_loan_cannot_be_deleted(admin_browser):
    """John Doe holds a seeded open loan (seed.py:82), so deletion must be
    refused rather than orphaning the transaction."""
    page = MembersPage(admin_browser).open().search('john@example.com')
    page.delete_member('john@example.com')

    assert 'active book issues' in page.flash().lower()
    assert 'john@example.com' in page.open().search('john@example.com').table_text()
