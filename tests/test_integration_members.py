"""Integration tests for routes/members.py."""

import pytest

from models import db, Member, BookIssue

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------
# Create
# --------------------------------------------------------------------------

def test_add_member_persists_all_fields(client, login, valid_member_form):
    login('Librarian')
    client.post('/members/add', data=valid_member_form, follow_redirects=True)

    m = Member.query.one()
    assert m.name == 'Bob Jones'
    assert m.email == 'bob.jones@example.com'
    assert m.phone == '9876543210'
    assert m.address == '221B Baker Street'
    assert m.membership_type == 'Regular'
    assert m.status == 'Active'          # always Active on creation


def test_add_member_normalises_email_to_lowercase(client, login, valid_member_form):
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form, email='BOB@EXAMPLE.COM'),
                follow_redirects=True)
    assert Member.query.one().email == 'bob@example.com'


def test_duplicate_email_is_rejected_case_insensitively(client, login, valid_member_form):
    """Normalisation happens before the uniqueness check, so casing cannot bypass it."""
    login('Librarian')
    client.post('/members/add', data=valid_member_form, follow_redirects=True)
    response = client.post('/members/add',
                           data=dict(valid_member_form, email='BOB.JONES@EXAMPLE.COM'),
                           follow_redirects=True)
    assert Member.query.count() == 1
    assert b'already exists' in response.data


@pytest.mark.parametrize('bad_email', ['notanemail', 'a@b', '@example.com', 'a b@c.com'])
def test_add_member_rejects_malformed_email(client, login, valid_member_form, bad_email):
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form, email=bad_email),
                follow_redirects=True)
    assert Member.query.count() == 0


@pytest.mark.parametrize('submitted,stored', [
    ('Regular', 'Regular'),
    ('Premium', 'Premium'),
    ('Platinum', 'Regular'),     # not in the allow-list -> silently defaulted
    ('', 'Regular'),
    ('admin', 'Regular'),
])
def test_membership_type_allow_list(client, login, valid_member_form, submitted, stored):
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form,
                                          membership_type=submitted),
                follow_redirects=True)
    assert Member.query.one().membership_type == stored


def test_status_cannot_be_injected_at_creation(client, login, valid_member_form):
    """The add route hardcodes status='Active' (members.py:106) and ignores the form."""
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form, status='Inactive'),
                follow_redirects=True)
    assert Member.query.one().status == 'Active'


# --------------------------------------------------------------------------
# Read / search
# --------------------------------------------------------------------------

@pytest.fixture()
def roster(member):
    member(email='alice@example.com', name='Alice Smith', phone='9990001111')
    member(email='bob@example.com', name='Bob Jones', phone='8880002222')
    member(email='carol@test.org', name='Carol White', phone='7770003333',
           status='Inactive')


@pytest.mark.parametrize('term,expected_emails', [
    ('Alice',   {'alice@example.com'}),          # by name
    ('alice',   {'alice@example.com'}),          # case insensitive
    ('test.org', {'carol@test.org'}),            # by email
    ('8880',    {'bob@example.com'}),            # by phone
    ('example.com', {'alice@example.com', 'bob@example.com'}),
    ('nobody',  set()),
])
def test_member_search(client, login, roster, captured, term, expected_emails):
    login('Librarian')
    client.get(f'/members?search={term}')
    assert {m.email for m in captured[-1][1]['members']} == expected_emails


def test_search_handles_members_with_null_phone(client, login, member, captured):
    """A NULL phone must not break the OR-ed ILIKE filter."""
    member(email='nophone@example.com', phone=None)
    login('Librarian')
    response = client.get('/members?search=nophone')
    assert response.status_code == 200
    assert len(captured[-1][1]['members']) == 1


# --------------------------------------------------------------------------
# Update
# --------------------------------------------------------------------------

def test_edit_member_updates_fields(client, login, member, refresh, valid_member_form):
    login('Librarian')
    m = member(email='old@example.com')
    client.post(f'/members/edit/{m.id}',
                data=dict(valid_member_form, name='New Name',
                          email='new@example.com'),
                follow_redirects=True)
    refresh()
    assert m.name == 'New Name'
    assert m.email == 'new@example.com'


@pytest.mark.parametrize('submitted,stored', [
    ('Active', 'Active'),
    ('Inactive', 'Inactive'),
    ('Banned', 'Active'),        # outside the allow-list -> defaults to Active
    ('', 'Active'),
])
def test_edit_member_status_allow_list(client, login, member, refresh,
                                       valid_member_form, submitted, stored):
    login('Librarian')
    m = member(email='status@example.com')
    client.post(f'/members/edit/{m.id}',
                data=dict(valid_member_form, email='status@example.com',
                          status=submitted),
                follow_redirects=True)
    refresh()
    assert m.status == stored


def test_deactivating_member_blocks_future_issues(client, login, member, book, refresh):
    login('Librarian')
    m = member(email='deact@example.com')
    b = book(qty=3)

    m.status = 'Inactive'
    db.session.commit()

    client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                follow_redirects=True)
    assert BookIssue.query.count() == 0


@pytest.mark.parametrize('field,bad_value', [
    ('name', ''),
    ('name', 'n' * 151),
    ('email', 'not-an-email'),
    ('email', 'a' * 92 + '@test.com'),
    ('phone', '123'),
    ('phone', 'abcdefgh'),
])
def test_edit_member_rejects_invalid_input(client, login, member, refresh,
                                           valid_member_form, field, bad_value):
    """Invalid edits must leave the stored record completely untouched."""
    login('Librarian')
    m = member(email='keep@example.com', name='Keep Me')

    payload = dict(valid_member_form, email='keep@example.com')
    payload[field] = bad_value

    client.post(f'/members/edit/{m.id}', data=payload, follow_redirects=True)
    refresh()

    assert m.name == 'Keep Me'
    assert m.email == 'keep@example.com'


def test_edit_member_keeps_current_membership_type_when_invalid(client, login,
                                                                member, refresh,
                                                                valid_member_form):
    """Unlike add (which defaults to Regular), edit falls back to the EXISTING
    value when the submitted type is not in the allow-list (members.py:143-145)."""
    login('Librarian')
    m = member(email='prem@example.com', membership_type='Premium')

    client.post(f'/members/edit/{m.id}',
                data=dict(valid_member_form, email='prem@example.com',
                          membership_type='Platinum'),
                follow_redirects=True)
    refresh()
    assert m.membership_type == 'Premium'


@pytest.mark.parametrize('page_param', ['abc', '', '0', '-3'])
def test_members_page_parameter_falls_back_to_one(client, login, captured, page_param):
    login('Librarian')
    client.get(f'/members?page={page_param}')
    assert captured[-1][1]['pagination'].page == 1


def test_edit_nonexistent_member_returns_404(client, login, valid_member_form):
    login('Librarian')
    assert client.post('/members/edit/99999', data=valid_member_form).status_code == 404


# --------------------------------------------------------------------------
# Delete
# --------------------------------------------------------------------------

def test_admin_can_delete_member(client, login, member):
    login('Admin')
    m = member(email='del@example.com')
    client.post(f'/members/delete/{m.id}', follow_redirects=True)
    assert Member.query.count() == 0


def test_librarian_cannot_delete_member(client, login, member):
    login('Librarian')
    m = member(email='del2@example.com')
    response = client.post(f'/members/delete/{m.id}', follow_redirects=True)
    assert Member.query.count() == 1
    assert b'Only admins can delete members' in response.data


def test_cannot_delete_member_with_active_issue(client, login, issued):
    login('Admin')
    _, _, m = issued()
    response = client.post(f'/members/delete/{m.id}', follow_redirects=True)
    assert Member.query.count() == 1
    assert b'active book issues' in response.data


def test_can_delete_member_after_return(client, login, returned):
    login('Admin')
    _, _, m, _ = returned(overdue_days=1)
    client.post(f'/members/delete/{m.id}', follow_redirects=True)
    assert Member.query.count() == 0
    assert BookIssue.query.count() == 0      # cascade
