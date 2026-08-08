"""Integration tests for routes/reports.py — aggregations, JSON APIs, dashboard.

Includes the cross-implementation consistency check for the fine rule, which is
coded three separate times (transactions list view, return handler, reports SQL).
"""

import pytest
from datetime import date, timedelta

from models import db, Book, Member, BookIssue, BookReturn

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------
# /reports aggregate figures
# --------------------------------------------------------------------------

def test_report_totals_on_empty_database(client, login, captured):
    login('Librarian')
    client.get('/reports')
    ctx = captured[-1][1]

    assert ctx['total_books'] == 0
    assert ctx['total_copies'] == 0
    assert ctx['available_copies'] == 0
    assert ctx['issued_copies'] == 0
    assert ctx['total_members'] == 0
    assert float(ctx['total_fine_collected']) == 0.00
    assert ctx['outstanding_fine'] == 0.00


def test_book_copy_totals(client, login, book, captured):
    login('Librarian')
    book(qty=5, available=3, isbn='R-1')
    book(qty=2, available=2, isbn='R-2')

    client.get('/reports')
    ctx = captured[-1][1]

    assert ctx['total_books'] == 2          # distinct titles
    assert ctx['total_copies'] == 7
    assert ctx['available_copies'] == 5
    assert ctx['issued_copies'] == 2        # derived: total - available


def test_member_status_breakdown(client, login, member, captured):
    login('Librarian')
    member(email='a@example.com', status='Active')
    member(email='b@example.com', status='Active')
    member(email='c@example.com', status='Inactive')

    client.get('/reports')
    ctx = captured[-1][1]

    assert ctx['total_members'] == 3
    assert ctx['active_members'] == 2
    assert ctx['inactive_members'] == 1


def test_collected_fines_sum_recorded_returns(client, login, returned, captured):
    login('Librarian')
    returned(overdue_days=4)                # 2.00 collected
    client.get('/reports')
    assert float(captured[-1][1]['total_fine_collected']) == 2.00


@pytest.mark.parametrize('overdue_days,expected', [
    (0, 0.00),      # due today, not yet overdue
    (1, 0.50),
    (3, 1.50),
    (10, 5.00),
])
def test_outstanding_fine_computed_in_sql(client, login, issued, captured,
                                          overdue_days, expected):
    """reports.py:50-57 does the arithmetic with SQLite julianday()."""
    login('Librarian')
    issued(overdue_days=overdue_days)
    client.get('/reports')
    assert captured[-1][1]['outstanding_fine'] == expected


def test_outstanding_fine_excludes_returned_loans(client, login, returned, captured):
    login('Librarian')
    returned(overdue_days=10)
    client.get('/reports')
    assert captured[-1][1]['outstanding_fine'] == 0.00


def test_outstanding_fine_sums_multiple_overdue_loans(client, login, book,
                                                      member, captured):
    login('Librarian')
    m = member()
    for i, days in enumerate([2, 3, 5]):
        b = book(qty=1, available=0, isbn=f'OD-{i}')
        db.session.add(BookIssue(member_id=m.id, book_id=b.id,
                                 issue_date=date.today() - timedelta(days=days + 14),
                                 due_date=date.today() - timedelta(days=days),
                                 status='Issued'))
    db.session.commit()

    client.get('/reports')
    assert captured[-1][1]['outstanding_fine'] == 5.00      # (2+3+5) * 0.50


# --------------------------------------------------------------------------
# Cross-implementation consistency of the fine rule
# --------------------------------------------------------------------------

@pytest.mark.parametrize('overdue_days', [1, 2, 7, 30])
def test_all_three_fine_implementations_agree(client, login, issued, captured,
                                              refresh, overdue_days):
    """The same overdue loan must produce the same figure in:
       1. the transactions list view   (transactions.py:47-49)
       2. the reports SQL aggregate    (reports.py:50-57)
       3. the fine persisted on return (transactions.py:162-164)
    Divergence here is a real defect, not a flaky test."""
    login('Librarian')
    issue, _, _ = issued(overdue_days=overdue_days)
    expected = round(overdue_days * 0.50, 2)

    client.get('/transactions')
    from_list_view = captured[-1][1]['overdue_fines'][issue.id]

    client.get('/reports')
    from_reports = captured[-1][1]['outstanding_fine']

    client.post(f'/return-book/{issue.id}', follow_redirects=True)
    refresh()
    from_return = float(BookReturn.query.one().fine)

    assert from_list_view == from_reports == from_return == expected


# --------------------------------------------------------------------------
# JSON endpoints
# --------------------------------------------------------------------------

def test_book_report_json_shape(client, login, book):
    login('Librarian')
    book(qty=4, available=1, isbn='JSON-1', title='Deep Work', author='Cal Newport')

    response = client.get('/reports/books/json')
    assert response.status_code == 200
    assert response.is_json

    payload = response.get_json()
    assert len(payload) == 1
    assert payload[0] == {
        'id': payload[0]['id'], 'title': 'Deep Work', 'author': 'Cal Newport',
        'isbn': 'JSON-1', 'category': 'Programming', 'quantity': 4, 'available': 1,
    }


def test_member_report_json_counts_issues_per_member(client, login, book, member):
    login('Librarian')
    borrower = member(email='borrower@example.com')
    member(email='idle@example.com')

    for i in range(3):
        b = book(qty=1, isbn=f'MJ-{i}')
        db.session.add(BookIssue(member_id=borrower.id, book_id=b.id,
                                 issue_date=date.today(),
                                 due_date=date.today() + timedelta(days=14)))
    db.session.commit()

    payload = client.get('/reports/members/json').get_json()
    counts = {row['email']: row['total_issues'] for row in payload}

    assert counts['borrower@example.com'] == 3
    assert counts['idle@example.com'] == 0      # outer join keeps zero-issue members


def test_fines_report_json_lists_only_nonzero_fines(client, login, returned):
    login('Librarian')
    returned(overdue_days=0, qty=1)                       # fine 0.00 -> excluded
    issue, b, m, ret = returned(overdue_days=6, qty=2)    # fine 3.00 -> included

    payload = client.get('/reports/fines/json').get_json()

    assert len(payload) == 1
    assert payload[0]['fine'] == 3.00
    assert payload[0]['member'] == m.name
    assert payload[0]['book'] == b.title
    assert payload[0]['return_date'] == date.today().strftime('%Y-%m-%d')


def test_json_endpoints_return_empty_lists_when_no_data(client, login):
    login('Librarian')
    for url in ('/reports/books/json', '/reports/members/json', '/reports/fines/json'):
        response = client.get(url)
        assert response.status_code == 200
        assert response.get_json() == []


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def test_dashboard_counters(client, login, book, member, captured):
    login('Librarian')
    m = member()
    b1 = book(qty=3, available=1, isbn='D-1', category='Programming')
    book(qty=2, available=2, isbn='D-2', category='Fiction')

    db.session.add(BookIssue(member_id=m.id, book_id=b1.id,
                             issue_date=date.today() - timedelta(days=20),
                             due_date=date.today() - timedelta(days=6),
                             status='Issued'))          # overdue
    db.session.add(BookIssue(member_id=m.id, book_id=b1.id,
                             issue_date=date.today(),
                             due_date=date.today() + timedelta(days=14),
                             status='Issued'))          # not due
    db.session.commit()

    client.get('/dashboard')
    ctx = captured[-1][1]

    assert ctx['total_books'] == 2
    assert ctx['total_members'] == 1
    assert ctx['available_books'] == 3       # 1 + 2
    assert ctx['issued_books'] == 2          # open loans
    assert ctx['pending_returns'] == 1       # only the overdue one


def test_dashboard_category_chart_data(client, login, book, captured):
    login('Librarian')
    book(qty=1, isbn='CAT-1', category='Programming')
    book(qty=1, isbn='CAT-2', category='Programming')
    book(qty=1, isbn='CAT-3', category='Fiction')

    client.get('/dashboard')
    ctx = captured[-1][1]
    distribution = dict(zip(ctx['categories_labels'], ctx['categories_counts']))

    assert distribution == {'Programming': 2, 'Fiction': 1}


def test_dashboard_handles_empty_database(client, login, captured):
    login('Librarian')
    response = client.get('/dashboard')
    ctx = captured[-1][1]

    assert response.status_code == 200
    assert ctx['issued_books'] == 0
    assert ctx['pending_returns'] == 0
    assert ctx['available_books'] == 0
    assert ctx['categories_labels'] == []
