"""Unit tests for models.py — password hashing, defaults, constraints, cascades."""

import pytest
from datetime import date, timedelta
from sqlalchemy.exc import IntegrityError

from models import db, User, Book, Member, BookIssue, BookReturn

pytestmark = pytest.mark.unit


# --------------------------------------------------------------------------
# User password hashing
# --------------------------------------------------------------------------

def test_set_password_does_not_store_plaintext():
    user = User(username='alice', role='Admin')
    user.set_password('SuperSecret1')
    assert user.password_hash != 'SuperSecret1'
    assert 'SuperSecret1' not in user.password_hash


def test_password_hash_is_salted():
    """Two users with the same password must not share a hash."""
    a, b = User(username='a'), User(username='b')
    a.set_password('same-password')
    b.set_password('same-password')
    assert a.password_hash != b.password_hash


@pytest.mark.parametrize('candidate,expected', [
    ('SuperSecret1', True),
    ('supersecret1', False),      # case sensitive
    ('SuperSecret',  False),      # truncated
    ('SuperSecret12', False),     # extra char
    ('',             False),
    (' SuperSecret1', False),     # leading whitespace is significant
])
def test_check_password(candidate, expected):
    user = User(username='alice')
    user.set_password('SuperSecret1')
    assert user.check_password(candidate) is expected


def test_user_default_role_is_librarian(app):
    user = User(username='newbie')
    user.set_password('pw123456')
    db.session.add(user)
    db.session.commit()
    assert user.role == 'Librarian'


def test_username_must_be_unique(app):
    for _ in range(2):
        u = User(username='duplicate')
        u.set_password('pw123456')
        db.session.add(u)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


# --------------------------------------------------------------------------
# Column defaults
# --------------------------------------------------------------------------

def test_book_defaults(app):
    b = Book(title='T', author='A', isbn='X-1', category='C')
    db.session.add(b)
    db.session.commit()
    assert b.quantity == 1
    assert b.available_quantity == 1
    assert b.publisher is None
    assert b.shelf_number is None


def test_member_default_status_is_active(app):
    m = Member(name='M', email='m@example.com')
    db.session.add(m)
    db.session.commit()
    assert m.status == 'Active'


def test_book_issue_default_status_is_issued(app, book, member):
    b, m = book(), member()
    issue = BookIssue(member_id=m.id, book_id=b.id, due_date=date.today())
    db.session.add(issue)
    db.session.commit()
    assert issue.status == 'Issued'


def test_book_return_default_fine_is_zero(app, issued):
    issue, _, _ = issued()
    ret = BookReturn(issue_id=issue.id, return_date=date.today())
    db.session.add(ret)
    db.session.commit()
    assert float(ret.fine) == 0.00


# --------------------------------------------------------------------------
# Uniqueness / NOT NULL
# --------------------------------------------------------------------------

def test_isbn_must_be_unique(app, book):
    book(isbn='978-DUPLICATE')
    with pytest.raises(IntegrityError):
        book(isbn='978-DUPLICATE')
    db.session.rollback()


def test_member_email_must_be_unique(app, member):
    member(email='clash@example.com')
    with pytest.raises(IntegrityError):
        member(email='clash@example.com')
    db.session.rollback()


@pytest.mark.parametrize('missing', ['title', 'author', 'isbn', 'category'])
def test_book_required_columns_reject_null(app, missing):
    fields = {'title': 'T', 'author': 'A', 'isbn': 'ISBN-NULL', 'category': 'C'}
    fields[missing] = None
    db.session.add(Book(**fields))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


# --------------------------------------------------------------------------
# CHECK constraint: available_quantity >= 0  (models.py:35-40)
# --------------------------------------------------------------------------

def test_available_quantity_cannot_go_negative(app, book):
    b = book(qty=1)
    b.available_quantity = -1
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_available_quantity_zero_is_allowed(app, book):
    b = book(qty=1)
    b.available_quantity = 0
    db.session.commit()
    assert b.available_quantity == 0


# --------------------------------------------------------------------------
# Cascade deletes (models.py:44-47, 62-65, 86-89)
# --------------------------------------------------------------------------

def test_deleting_book_cascades_to_issues_and_returns(app, returned):
    issue, b, _, ret = returned(overdue_days=2)
    issue_id, return_id = issue.id, ret.id

    db.session.delete(b)
    db.session.commit()

    assert db.session.get(BookIssue, issue_id) is None
    assert db.session.get(BookReturn, return_id) is None


def test_deleting_member_cascades_to_issues(app, issued):
    issue, _, m = issued()
    issue_id = issue.id
    db.session.delete(m)
    db.session.commit()
    assert db.session.get(BookIssue, issue_id) is None


def test_relationship_backrefs_resolve(app, issued):
    issue, b, m = issued()
    assert issue.book.id == b.id
    assert issue.member.id == m.id
    assert issue in b.issues
    assert issue in m.issues
