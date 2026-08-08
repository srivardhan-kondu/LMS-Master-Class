"""Boundary Value Analysis (BVA) and equivalence partitioning.

Every numeric or length limit in the system is probed at
    min-1 | min | min+1 ... max-1 | max | max+1

Boundary IDs (B1..B15) match the test plan and the traceability matrix.
"""

import pytest
from datetime import date, timedelta

from models import db, Book, Member, BookIssue, BookReturn
from routes.books import _validate_int, _validate_str
from routes.members import _validate_email, _PHONE_RE

pytestmark = pytest.mark.boundary


# ==========================================================================
# B1 — loan duration `days_to_due`, valid range 1..365
#      routes/transactions.py:92-98
# ==========================================================================

@pytest.mark.parametrize('days,should_issue', [
    ('-1',   False),   # below range
    ('0',    False),   # min - 1
    ('1',    True),    # min
    ('2',    True),    # min + 1
    ('364',  True),    # max - 1
    ('365',  True),    # max
    ('366',  False),   # max + 1
    ('9999', False),
    ('abc',  False),   # non-numeric partition
    ('',     False),
])
def test_b1_loan_duration_boundaries(client, login, book, member, days, should_issue):
    login('Librarian')
    b, m = book(qty=5), member()

    client.post('/issue-book',
                data={'member_id': m.id, 'book_id': b.id, 'days_to_due': days},
                follow_redirects=True)

    issues = BookIssue.query.all()
    assert len(issues) == (1 if should_issue else 0)
    if should_issue:
        assert issues[0].due_date == date.today() + timedelta(days=int(days))


def test_b1_due_date_defaults_to_14_days_when_omitted(client, login, book, member):
    login('Librarian')
    b, m = book(qty=5), member()
    client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                follow_redirects=True)
    issue = BookIssue.query.one()
    assert issue.due_date == date.today() + timedelta(days=14)


# ==========================================================================
# B2 — book quantity, valid range 1..10000  (routes/books.py:20)
# ==========================================================================

@pytest.mark.parametrize('qty,valid', [
    (-1, False), (0, False),          # min - 1
    (1, True), (2, True),             # min, min + 1
    (9999, True), (10000, True),      # max - 1, max
    (10001, False), (99999, False),   # max + 1
])
def test_b2_quantity_boundaries_unit(qty, valid):
    value, error = _validate_int(str(qty), 'Quantity')
    assert (error is None) is valid
    if valid:
        assert value == qty


@pytest.mark.parametrize('qty,valid', [
    ('0', False), ('1', True), ('10000', True), ('10001', False),
])
def test_b2_quantity_boundaries_via_http(client, login, valid_book_form, qty, valid):
    login('Librarian')
    form = dict(valid_book_form, quantity=qty)
    client.post('/books/add', data=form, follow_redirects=True)

    assert Book.query.count() == (1 if valid else 0)
    if valid:
        b = Book.query.one()
        assert b.quantity == int(qty)
        assert b.available_quantity == int(qty)   # all copies start on the shelf


# ==========================================================================
# B3..B6 — book string field lengths
#          Title 200 / Author 150 / ISBN 50 / Category 100
# ==========================================================================

@pytest.mark.parametrize('field,limit', [
    ('title', 200),      # B3
    ('author', 150),     # B4
    ('isbn', 50),        # B5
    ('category', 100),   # B6
])
@pytest.mark.parametrize('delta,valid', [(-1, True), (0, True), (1, False)])
def test_b3_b6_book_field_length_boundaries(client, login, valid_book_form,
                                            field, limit, delta, valid):
    login('Librarian')
    form = dict(valid_book_form)
    form[field] = 'x' * (limit + delta)

    client.post('/books/add', data=form, follow_redirects=True)
    assert Book.query.count() == (1 if valid else 0)


@pytest.mark.parametrize('field', ['title', 'author', 'isbn', 'category'])
@pytest.mark.parametrize('blank', ['', '   ', '\t'])
def test_b3_b6_required_fields_reject_blank(client, login, valid_book_form, field, blank):
    login('Librarian')
    form = dict(valid_book_form)
    form[field] = blank
    client.post('/books/add', data=form, follow_redirects=True)
    assert Book.query.count() == 0


# ==========================================================================
# B7 — member name, 1..150  (routes/members.py:67-69)
# ==========================================================================

@pytest.mark.parametrize('length,valid', [
    (0, False), (1, True), (2, True), (149, True), (150, True), (151, False),
])
def test_b7_member_name_boundaries(client, login, valid_member_form, length, valid):
    login('Librarian')
    form = dict(valid_member_form, name='n' * length)
    client.post('/members/add', data=form, follow_redirects=True)
    assert Member.query.count() == (1 if valid else 0)


# ==========================================================================
# B8 — member email, max 100 chars  (routes/members.py:20)
# ==========================================================================

@pytest.mark.parametrize('local_len,valid', [
    (90, True),    # 99 chars total
    (91, True),    # 100 chars total — the maximum
    (92, False),   # 101 chars total — one over
])
def test_b8_email_length_boundaries_unit(local_len, valid):
    address = 'a' * local_len + '@test.com'
    assert len(address) == local_len + 9
    value, error = _validate_email(address)
    assert (error is None) is valid


@pytest.mark.parametrize('local_len,valid', [(91, True), (92, False)])
def test_b8_email_length_boundaries_via_http(client, login, valid_member_form,
                                             local_len, valid):
    login('Librarian')
    form = dict(valid_member_form, email='a' * local_len + '@test.com')
    client.post('/members/add', data=form, follow_redirects=True)
    assert Member.query.count() == (1 if valid else 0)


# ==========================================================================
# B9 — phone pattern, 7..20 chars from [0-9 space - + ( )]
# ==========================================================================

@pytest.mark.parametrize('length,valid', [
    (6, False),    # min - 1
    (7, True),     # min
    (8, True),     # min + 1
    (19, True),    # max - 1
    (20, True),    # max
    (21, False),   # max + 1
])
def test_b9_phone_length_boundaries_unit(length, valid):
    assert (_PHONE_RE.match('1' * length) is not None) is valid


@pytest.mark.parametrize('phone,valid', [
    ('123456', False), ('1234567', True), ('1' * 20, True), ('1' * 21, False),
])
def test_b9_phone_boundaries_via_http(client, login, valid_member_form, phone, valid):
    login('Librarian')
    form = dict(valid_member_form, phone=phone)
    client.post('/members/add', data=form, follow_redirects=True)
    assert Member.query.count() == (1 if valid else 0)


def test_b9_phone_is_optional(client, login, valid_member_form):
    """Empty phone skips the pattern check entirely and stores NULL."""
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form, phone=''),
                follow_redirects=True)
    assert Member.query.one().phone is None


# ==========================================================================
# B10 — login username length, max 80  (routes/auth.py:82)
# ==========================================================================

@pytest.mark.parametrize('length,reaches_lookup', [
    (0, False),     # empty — rejected before any attempt is recorded
    (1, True),
    (79, True),
    (80, True),     # maximum accepted
    (81, False),    # one over — short-circuits before _record_attempt
])
def test_b10_username_length_boundaries(client, length, reaches_lookup):
    from routes import auth

    response = client.post('/login', data={'username': 'u' * length,
                                           'password': 'whatever'})
    assert response.status_code == 200

    # Attempts are only recorded once the length check passes (auth.py:82-86),
    # which is the only externally observable difference between 80 and 81.
    recorded = len(auth._login_attempts.get('127.0.0.1', []))
    assert recorded == (1 if reaches_lookup else 0)


@pytest.mark.parametrize('password', ['', None])
def test_b10_empty_password_short_circuits(client, password):
    from routes import auth
    data = {'username': 'admin'}
    if password is not None:
        data['password'] = password
    client.post('/login', data=data)
    assert auth._login_attempts.get('127.0.0.1', []) == []


# ==========================================================================
# B11 — THE FINE BOUNDARY: fine starts the day AFTER due_date
#       routes/transactions.py:162-164
# ==========================================================================

@pytest.mark.parametrize('overdue_days,expected_fine', [
    (-5, 0.00),    # due in five days
    (-1, 0.00),    # due tomorrow
    (0,  0.00),    # due TODAY — boundary, no fine
    (1,  0.50),    # first chargeable day
    (2,  1.00),
    (7,  3.50),
    (30, 15.00),
])
def test_b11_fine_boundaries_on_return(client, login, issued, refresh,
                                       overdue_days, expected_fine):
    login('Librarian')
    issue, _, _ = issued(overdue_days=overdue_days)

    client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()

    ret = BookReturn.query.filter_by(issue_id=issue.id).one()
    assert float(ret.fine) == expected_fine
    assert ret.return_date == date.today()


@pytest.mark.parametrize('overdue_days,expected_fine', [
    (-1, 0.00), (0, 0.00), (1, 0.50), (3, 1.50),
])
def test_b11_pending_fine_matches_in_list_view(client, login, issued, captured,
                                               overdue_days, expected_fine):
    """The list view computes the same boundary independently (transactions.py:47)."""
    login('Librarian')
    issue, _, _ = issued(overdue_days=overdue_days)

    client.get('/transactions')
    context = captured[-1][1]
    assert context['overdue_fines'][issue.id] == expected_fine


# ==========================================================================
# B12 — stock levels: available_quantity floor of 0
# ==========================================================================

def test_b12_last_copy_can_be_issued(client, login, book, member, refresh):
    login('Librarian')
    b, m = book(qty=1), member()
    client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                follow_redirects=True)
    refresh()
    assert b.available_quantity == 0
    assert BookIssue.query.count() == 1


def test_b12_issuing_at_zero_stock_is_refused(client, login, book, member, refresh):
    login('Librarian')
    b, m = book(qty=1, available=0), member()
    client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                follow_redirects=True)
    refresh()
    assert b.available_quantity == 0
    assert BookIssue.query.count() == 0


def test_b12_atomic_decrement_guard_holds_at_zero(app, book):
    """The UPDATE ... WHERE available_quantity > 0 guard (transactions.py:116-120)
    must match zero rows once stock is exhausted."""
    b = book(qty=1, available=0)
    rows = db.session.execute(
        db.update(Book)
        .where(Book.id == b.id, Book.available_quantity > 0)
        .values(available_quantity=Book.available_quantity - 1)
    ).rowcount
    db.session.rollback()
    assert rows == 0


def test_b12_return_restores_stock_exactly_once(client, login, issued, refresh):
    login('Librarian')
    issue, b, _ = issued(qty=3)
    assert b.available_quantity == 2

    client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()
    assert b.available_quantity == 3

    client.post(f'/return-book/{issue.id}', follow_redirects=True)   # double return
    refresh()
    assert b.available_quantity == 3
    assert BookReturn.query.count() == 1


# ==========================================================================
# B13 — pagination `page` parameter (books 10/page, transactions 20/page)
# ==========================================================================

@pytest.mark.parametrize('page_param,expected_page', [
    ('1', 1), ('2', 2), ('3', 3),
    ('0', 1), ('-5', 1),        # clamped by max(1, ...)
    ('abc', 1), ('', 1), ('1.5', 1), (None, 1),   # unparseable -> default
])
def test_b13_page_parameter_partitions(client, login, book, captured,
                                       page_param, expected_page):
    login('Librarian')
    for i in range(25):
        book(qty=1, isbn=f'ISBN-{i:04d}', title=f'Book {i:04d}')

    url = '/books' if page_param is None else f'/books?page={page_param}'
    response = client.get(url)

    assert response.status_code == 200
    assert captured[-1][1]['pagination'].page == expected_page


@pytest.mark.parametrize('page,expected_count', [
    (1, 10), (2, 10), (3, 5), (4, 0), (999, 0),
])
def test_b13_page_contents_at_boundaries(client, login, book, captured,
                                         page, expected_count):
    """25 books at 10/page: last page is partial, beyond-last is empty, never 404."""
    login('Librarian')
    for i in range(25):
        book(qty=1, isbn=f'ISBN-{i:04d}', title=f'Book {i:04d}')

    response = client.get(f'/books?page={page}')
    assert response.status_code == 200          # error_out=False, so no 404
    assert len(captured[-1][1]['books']) == expected_count


def test_b13_transactions_page_size_is_20(client, login, book, member, captured):
    login('Librarian')
    m = member()
    for i in range(25):
        b = book(qty=1, isbn=f'TXN-{i:04d}')
        db.session.add(BookIssue(member_id=m.id, book_id=b.id,
                                 issue_date=date.today(),
                                 due_date=date.today() + timedelta(days=14)))
    db.session.commit()

    client.get('/transactions')
    assert len(captured[-1][1]['issues']) == 20


def test_b13_empty_dataset_renders_cleanly(client, login, captured):
    login('Librarian')
    response = client.get('/books')
    assert response.status_code == 200
    assert captured[-1][1]['books'] == []
    assert captured[-1][1]['pagination'].total == 0


# ==========================================================================
# B14 — login rate limit: 10 attempts / 60s window (routes/auth.py:16-17)
# ==========================================================================

def test_b14_rate_limit_triggers_on_eleventh_attempt(client, make_user):
    make_user(username='victim', password='correct-password')

    for attempt in range(1, 11):
        response = client.post('/login', data={'username': 'victim',
                                               'password': 'wrong'})
        assert response.status_code == 200, f'attempt {attempt} blocked too early'

    blocked = client.post('/login', data={'username': 'victim',
                                          'password': 'wrong'})
    assert blocked.status_code == 429
    assert b'Too many login attempts' in blocked.data


def test_b14_rate_limit_blocks_even_correct_credentials(client, make_user):
    """Once throttled, a valid password must still be refused."""
    make_user(username='victim', password='correct-password')
    for _ in range(10):
        client.post('/login', data={'username': 'victim', 'password': 'wrong'})

    response = client.post('/login', data={'username': 'victim',
                                           'password': 'correct-password'})
    assert response.status_code == 429


def test_b14_successful_logins_also_count_towards_the_window(client, make_user):
    from routes import auth
    make_user(username='victim', password='correct-password')
    client.post('/login', data={'username': 'victim', 'password': 'correct-password'})
    assert len(auth._login_attempts['127.0.0.1']) == 1


# ==========================================================================
# B15 — silent truncation of optional fields
# ==========================================================================

@pytest.mark.parametrize('field,limit', [('publisher', 150), ('shelf_number', 50)])
@pytest.mark.parametrize('delta', [-1, 0, 1, 50])
def test_b15_optional_book_fields_truncate_without_error(client, login,
                                                         valid_book_form,
                                                         field, limit, delta):
    login('Librarian')
    form = dict(valid_book_form)
    form[field] = 'y' * (limit + delta)

    client.post('/books/add', data=form, follow_redirects=True)

    b = Book.query.one()          # never rejected — always saved
    assert len(getattr(b, field)) == min(limit + delta, limit)


def test_b15_member_address_truncates_at_500(client, login, valid_member_form):
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form, address='z' * 600),
                follow_redirects=True)
    assert len(Member.query.one().address) == 500


@pytest.mark.parametrize('value', ['', '   '])
def test_b15_blank_optional_fields_become_null(client, login, valid_book_form, value):
    login('Librarian')
    form = dict(valid_book_form, publisher=value, shelf_number=value)
    client.post('/books/add', data=form, follow_redirects=True)
    b = Book.query.one()
    assert b.publisher is None and b.shelf_number is None
