"""Integration tests for routes/transactions.py — the core business workflow.

Covers issue, return, stock conservation, the atomic-decrement guard and the
invalid-input partitions of POST /issue-book.
"""

import pytest
from datetime import date, timedelta

from models import db, Book, Member, BookIssue, BookReturn

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------
# Issue
# --------------------------------------------------------------------------

def test_issue_book_creates_record_and_decrements_stock(client, login, book,
                                                        member, refresh):
    login('Librarian')
    b, m = book(qty=3), member()

    response = client.post('/issue-book',
                           data={'member_id': m.id, 'book_id': b.id,
                                 'days_to_due': '14'},
                           follow_redirects=True)
    refresh()

    assert response.status_code == 200
    issue = BookIssue.query.one()
    assert issue.member_id == m.id
    assert issue.book_id == b.id
    assert issue.status == 'Issued'
    assert issue.issue_date == date.today()
    assert issue.due_date == date.today() + timedelta(days=14)
    assert b.available_quantity == 2
    assert b.quantity == 3               # total stock is untouched


def test_issue_to_inactive_member_is_refused(client, login, book, member, refresh):
    login('Librarian')
    b, m = book(qty=3), member(status='Inactive')

    response = client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                           follow_redirects=True)
    refresh()

    assert BookIssue.query.count() == 0
    assert b.available_quantity == 3
    assert b'Member is inactive' in response.data


def test_issue_out_of_stock_book_is_refused(client, login, book, member):
    login('Librarian')
    b, m = book(qty=2, available=0), member()

    response = client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                           follow_redirects=True)

    assert BookIssue.query.count() == 0
    assert b'out of stock' in response.data


@pytest.mark.parametrize('member_id,book_id', [
    ('abc', 1), (1, 'xyz'), ('', 1), (1, ''), (None, None),
])
def test_issue_with_unparseable_ids_is_refused(client, login, book, member,
                                               member_id, book_id):
    login('Librarian')
    book(qty=3)
    member()
    data = {}
    if member_id is not None:
        data['member_id'] = member_id
    if book_id is not None:
        data['book_id'] = book_id

    client.post('/issue-book', data=data, follow_redirects=True)
    assert BookIssue.query.count() == 0


@pytest.mark.parametrize('member_id,book_id', [(99999, 1), (1, 99999)])
def test_issue_with_nonexistent_ids_is_refused(client, login, book, member,
                                               member_id, book_id):
    login('Librarian')
    b, m = book(qty=3), member()
    client.post('/issue-book',
                data={'member_id': member_id if member_id != 1 else m.id,
                      'book_id': book_id if book_id != 1 else b.id},
                follow_redirects=True)
    assert BookIssue.query.count() == 0


def test_multiple_issues_of_same_title_decrement_cumulatively(client, login, book,
                                                              member, refresh):
    login('Librarian')
    b = book(qty=3)
    members = [member(email=f'm{i}@example.com') for i in range(3)]

    for m in members:
        client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                    follow_redirects=True)
    refresh()

    assert BookIssue.query.count() == 3
    assert b.available_quantity == 0

    extra = member(email='extra@example.com')
    client.post('/issue-book', data={'member_id': extra.id, 'book_id': b.id},
                follow_redirects=True)
    refresh()
    assert BookIssue.query.count() == 3       # fourth request refused
    assert b.available_quantity == 0


def test_same_member_may_borrow_several_titles(client, login, book, member, refresh):
    """No per-member borrowing cap exists in the current implementation."""
    login('Librarian')
    m = member()
    for i in range(5):
        b = book(qty=1, isbn=f'MULTI-{i}')
        client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                    follow_redirects=True)
    assert BookIssue.query.filter_by(member_id=m.id).count() == 5


# --------------------------------------------------------------------------
# Return
# --------------------------------------------------------------------------

def test_return_marks_issue_returned_and_restores_stock(client, login, issued, refresh):
    login('Librarian')
    issue, b, _ = issued(qty=3)

    response = client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()

    assert issue.status == 'Returned'
    assert b.available_quantity == 3
    assert BookReturn.query.count() == 1
    assert b'returned successfully' in response.data


def test_on_time_return_records_zero_fine(client, login, issued, refresh):
    login('Librarian')
    issue, _, _ = issued(overdue_days=0)
    response = client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()
    assert float(BookReturn.query.one().fine) == 0.00
    assert b'zero fine' in response.data


def test_late_return_records_fine_and_warns(client, login, issued, refresh):
    login('Librarian')
    issue, _, _ = issued(overdue_days=4)
    response = client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()
    assert float(BookReturn.query.one().fine) == 2.00
    assert b'Late fine of $2.00 applied' in response.data


def test_double_return_is_idempotent(client, login, issued, refresh):
    """The second return must not create a row or inflate stock (transactions.py:153)."""
    login('Librarian')
    issue, b, _ = issued(qty=2)

    client.post(f'/return-book/{issue.id}', follow_redirects=True)
    second = client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()

    assert BookReturn.query.count() == 1
    assert b.available_quantity == 2
    assert b'already returned' in second.data


def test_return_nonexistent_issue_returns_404(client, login):
    login('Librarian')
    assert client.post('/return-book/99999').status_code == 404


# --------------------------------------------------------------------------
# End-to-end stock conservation
# --------------------------------------------------------------------------

def test_full_round_trip_conserves_stock(client, login, book, member, refresh):
    login('Librarian')
    b, m = book(qty=4), member()

    client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                follow_redirects=True)
    refresh()
    assert b.available_quantity == 3

    issue = BookIssue.query.one()
    client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()
    assert b.available_quantity == b.quantity == 4


def test_stock_invariant_across_mixed_operations(client, login, book, member, refresh):
    """INVARIANT: available_quantity + open issues == quantity, always."""
    login('Librarian')
    b = book(qty=5)
    members = [member(email=f'inv{i}@example.com') for i in range(4)]

    for m in members:
        client.post('/issue-book', data={'member_id': m.id, 'book_id': b.id},
                    follow_redirects=True)

    open_issues = BookIssue.query.filter_by(book_id=b.id, status='Issued').all()
    for issue in open_issues[:2]:
        client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()

    still_out = BookIssue.query.filter_by(book_id=b.id, status='Issued').count()
    assert b.available_quantity + still_out == b.quantity


# --------------------------------------------------------------------------
# List view
# --------------------------------------------------------------------------

def test_list_view_exposes_returns_and_forms(client, login, returned, captured):
    login('Librarian')
    issue, _, _, _ = returned(overdue_days=3)

    client.get('/transactions')
    context = captured[-1][1]

    assert issue.id in context['returns']
    assert float(context['returns'][issue.id].fine) == 1.50
    assert context['overdue_fines'][issue.id] == 0.00   # already returned


def test_list_view_offers_only_active_members_and_stocked_books(client, login,
                                                                book, member,
                                                                captured):
    login('Librarian')
    member(email='active@example.com', status='Active')
    member(email='inactive@example.com', status='Inactive')
    book(qty=1, isbn='INSTOCK-1')
    book(qty=1, available=0, isbn='OUTOFSTOCK-1')

    client.get('/transactions')
    context = captured[-1][1]

    assert {m.email for m in context['active_members']} == {'active@example.com'}
    assert {b.isbn for b in context['available_books']} == {'INSTOCK-1'}


@pytest.mark.parametrize('page_param', ['abc', '', '2.5', '-1'])
def test_transactions_page_parameter_falls_back_to_one(client, login, captured,
                                                       page_param):
    login('Librarian')
    client.get(f'/transactions?page={page_param}')
    assert captured[-1][1]['pagination'].page == 1


def test_concurrent_issue_loses_the_race_gracefully(client, login, book, member,
                                                    mocker):
    """Simulates the interleaving the atomic UPDATE guards against: stock passes
    the availability check, then another request drains it before the decrement.
    The guarded UPDATE matches zero rows and the request must abort cleanly
    without creating an issue record (transactions.py:122-124)."""
    login('Librarian')
    b, m = book(qty=1), member()

    mocker.patch('routes.transactions.db.session.execute',
                 return_value=mocker.Mock(rowcount=0))

    response = client.post('/issue-book',
                           data={'member_id': m.id, 'book_id': b.id},
                           follow_redirects=True)

    assert response.status_code == 200
    assert b'race condition avoided' in response.data
    assert BookIssue.query.count() == 0


def test_list_view_orders_by_issue_date_descending(client, login, book, member,
                                                   captured):
    login('Librarian')
    m = member()
    for offset in (1, 10, 5):
        b = book(qty=1, isbn=f'ORDER-{offset}')
        db.session.add(BookIssue(member_id=m.id, book_id=b.id,
                                 issue_date=date.today() - timedelta(days=offset),
                                 due_date=date.today() + timedelta(days=14)))
    db.session.commit()

    client.get('/transactions')
    dates = [i.issue_date for i in captured[-1][1]['issues']]
    assert dates == sorted(dates, reverse=True)
