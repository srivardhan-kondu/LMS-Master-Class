"""Role-based access control matrix.

Roles: Admin | Librarian | Member | anonymous

Note the two different denial styles in this codebase:
  * books/members/transactions -> flash + 302 redirect (NOT 403)
  * reports JSON endpoints     -> abort(403)
A denial test therefore asserts the DATABASE IS UNCHANGED, not just the
status code — checking the status alone would pass vacuously.
"""

import pytest

from models import db, Book, Member, BookIssue, BookReturn

pytestmark = [pytest.mark.security, pytest.mark.integration]

WRITE_ROLES = ['Admin', 'Librarian']
ALL_ROLES = ['Admin', 'Librarian', 'Member']


# --------------------------------------------------------------------------
# Unauthenticated access
# --------------------------------------------------------------------------

@pytest.mark.parametrize('url', [
    '/dashboard', '/books', '/members', '/transactions', '/reports',
    '/reports/books/json', '/reports/members/json', '/reports/fines/json',
])
def test_get_endpoints_require_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert '/login' in response.headers['Location']


@pytest.mark.parametrize('url', [
    '/books/add', '/books/edit/1', '/books/delete/1',
    '/members/add', '/members/edit/1', '/members/delete/1',
    '/issue-book', '/return-book/1', '/logout',
])
def test_post_endpoints_require_login(client, url):
    response = client.post(url)
    assert response.status_code == 302
    assert '/login' in response.headers['Location']


def test_anonymous_write_attempt_changes_nothing(client, valid_book_form):
    client.post('/books/add', data=valid_book_form, follow_redirects=True)
    assert Book.query.count() == 0


def test_root_redirects_to_dashboard_then_login(client):
    response = client.get('/')
    assert response.status_code == 302
    assert '/dashboard' in response.headers['Location']

    followed = client.get('/', follow_redirects=True)
    assert b'login' in followed.data.lower()


# --------------------------------------------------------------------------
# Book management
# --------------------------------------------------------------------------

@pytest.mark.parametrize('role', ALL_ROLES)
def test_add_book_permitted_for_staff_only(client, login, valid_book_form, role):
    login(role)
    client.post('/books/add', data=valid_book_form, follow_redirects=True)
    assert Book.query.count() == (1 if role in WRITE_ROLES else 0)


@pytest.mark.parametrize('role', ALL_ROLES)
def test_edit_book_permitted_for_staff_only(client, login, book, refresh,
                                            valid_book_form, role):
    b = book(qty=5, isbn='RBAC-E1', title='Original Title')
    login(role)
    client.post(f'/books/edit/{b.id}',
                data=dict(valid_book_form, isbn='RBAC-E1', title='Changed'),
                follow_redirects=True)
    refresh()
    assert b.title == ('Changed' if role in WRITE_ROLES else 'Original Title')


@pytest.mark.parametrize('role,allowed', [
    ('Admin', True), ('Librarian', False), ('Member', False),
])
def test_delete_book_is_admin_only(client, login, book, role, allowed):
    b = book(qty=1, isbn='RBAC-D1')
    login(role)
    client.post(f'/books/delete/{b.id}', follow_redirects=True)
    assert Book.query.count() == (0 if allowed else 1)


# --------------------------------------------------------------------------
# Member management
# --------------------------------------------------------------------------

@pytest.mark.parametrize('role', ALL_ROLES)
def test_add_member_permitted_for_staff_only(client, login, valid_member_form, role):
    login(role)
    client.post('/members/add', data=valid_member_form, follow_redirects=True)
    assert Member.query.count() == (1 if role in WRITE_ROLES else 0)


@pytest.mark.parametrize('role', ALL_ROLES)
def test_edit_member_permitted_for_staff_only(client, login, member, refresh,
                                              valid_member_form, role):
    m = member(email='rbac@example.com', name='Original Name')
    login(role)
    client.post(f'/members/edit/{m.id}',
                data=dict(valid_member_form, email='rbac@example.com',
                          name='Changed Name'),
                follow_redirects=True)
    refresh()
    assert m.name == ('Changed Name' if role in WRITE_ROLES else 'Original Name')


@pytest.mark.parametrize('role,allowed', [
    ('Admin', True), ('Librarian', False), ('Member', False),
])
def test_delete_member_is_admin_only(client, login, member, role, allowed):
    m = member(email='rbacdel@example.com')
    login(role)
    client.post(f'/members/delete/{m.id}', follow_redirects=True)
    assert Member.query.count() == (0 if allowed else 1)


# --------------------------------------------------------------------------
# Circulation
# --------------------------------------------------------------------------

@pytest.mark.parametrize('role', ALL_ROLES)
def test_issue_book_permitted_for_staff_only(client, login, book, member, role):
    b, m = book(qty=3), member()
    login(role)
    client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                follow_redirects=True)
    assert BookIssue.query.count() == (1 if role in WRITE_ROLES else 0)


@pytest.mark.parametrize('role', ALL_ROLES)
def test_return_book_permitted_for_staff_only(client, login, issued, refresh, role):
    issue, b, _ = issued(qty=3)
    login(role)
    client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()

    if role in WRITE_ROLES:
        assert issue.status == 'Returned'
        assert BookReturn.query.count() == 1
    else:
        assert issue.status == 'Issued'
        assert BookReturn.query.count() == 0
        assert b.available_quantity == 2      # stock untouched by the refusal


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

@pytest.mark.parametrize('url', [
    '/reports/books/json', '/reports/members/json', '/reports/fines/json',
])
@pytest.mark.parametrize('role,expected_status', [
    ('Admin', 200), ('Librarian', 200), ('Member', 403),
])
def test_report_json_endpoints_enforce_403(client, login, url, role, expected_status):
    """These are the only endpoints that answer with a real 403 (reports.py:11-14)."""
    login(role)
    assert client.get(url).status_code == expected_status


@pytest.mark.parametrize('role', ALL_ROLES)
def test_reports_page_is_open_to_any_authenticated_user(client, login, role):
    """OBSERVATION: /reports itself has no role guard — only the JSON APIs do.
    Aggregate financial figures are therefore visible to the Member role."""
    login(role)
    assert client.get('/reports').status_code == 200


@pytest.mark.parametrize('role', ALL_ROLES)
@pytest.mark.parametrize('url', ['/dashboard', '/books', '/members', '/transactions'])
def test_read_pages_open_to_any_authenticated_user(client, login, role, url):
    login(role)
    assert client.get(url).status_code == 200


# --------------------------------------------------------------------------
# Privilege boundaries
# --------------------------------------------------------------------------

def test_role_is_not_settable_through_the_login_form(client, make_user, refresh):
    """Posting a role field must not escalate an existing account."""
    from models import User
    make_user(username='lowly', password='pw123456', role='Member')

    client.post('/login', data={'username': 'lowly', 'password': 'pw123456',
                                'role': 'Admin'}, follow_redirects=True)
    refresh()
    assert User.query.filter_by(username='lowly').one().role == 'Member'


def test_logout_terminates_the_session(client, login):
    login('Admin')
    assert client.get('/books').status_code == 200

    client.post('/logout', follow_redirects=True)

    after = client.get('/books')
    assert after.status_code == 302
    assert '/login' in after.headers['Location']


def test_logout_rejects_get_requests(client, login):
    """Logout is POST-only, so a stray <img src="/logout"> cannot sign users out."""
    login('Admin')
    assert client.get('/logout').status_code == 405
