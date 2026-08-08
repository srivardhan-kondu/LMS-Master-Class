"""
Shared pytest fixtures for the Library Management System test suite.

THREE ENVIRONMENT GOTCHAS ARE HANDLED HERE — read before editing:

1. config.py:11 deliberately leaves SECRET_KEY = None when 'pytest' is in
   sys.modules. Flask sessions, flash() and Flask-Login all fail without it,
   so we export SECRET_KEY before importing the app.

2. Flask-SQLAlchemy 3.x builds the engine inside init_app(), so DATABASE_URL
   must be set BEFORE `from app import create_app` — setting it afterwards
   has no effect and the tests would silently hit instance/library.db.

3. CSRFProtect is enabled globally (app.py:26). It is turned off for most
   tests; test_security_misc.py builds a separate CSRF-enabled app to prove
   the protection actually works.
"""

import itertools
import os
import sys
from datetime import date, timedelta

os.environ.setdefault('SECRET_KEY', 'test-secret-key-do-not-use-in-production')
os.environ.setdefault('DATABASE_URL', 'sqlite:///:memory:')
os.environ.setdefault('FLASK_ENV', 'testing')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from app import create_app  # noqa: E402
from models import db, User, Book, Member, BookIssue, BookReturn  # noqa: E402


# --------------------------------------------------------------------------
# Application / database
# --------------------------------------------------------------------------

@pytest.fixture()
def app():
    """A fresh Flask app backed by an empty in-memory database per test."""
    application = create_app()
    application.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,      # re-enabled explicitly in CSRF tests
        SERVER_NAME='localhost',
    )
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """routes/auth.py keeps login attempts in module-level globals, which leak
    between tests. Clear them before and after every test."""
    from routes import auth
    auth._login_attempts.clear()
    auth._last_cleanup = 0.0
    yield
    auth._login_attempts.clear()
    auth._last_cleanup = 0.0


# --------------------------------------------------------------------------
# Data builders
# --------------------------------------------------------------------------

@pytest.fixture()
def make_user(app):
    def _make(username='admin', password='pw123456', role='Admin'):
        user = User(username=username, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user
    return _make


@pytest.fixture()
def login(client, make_user):
    """Create a user with the given role and log them in. Returns the response."""
    def _login(role='Admin', username=None, password='pw123456'):
        username = username or role.lower()
        make_user(username=username, password=password, role=role)
        return client.post(
            '/login',
            data={'username': username, 'password': password},
            follow_redirects=True,
        )
    return _login


@pytest.fixture()
def book(app):
    def _book(qty=3, isbn='978-0000000001', available=None, **kw):
        b = Book(
            title=kw.get('title', 'Clean Code'),
            author=kw.get('author', 'Robert Martin'),
            isbn=isbn,
            category=kw.get('category', 'Programming'),
            quantity=qty,
            available_quantity=qty if available is None else available,
            publisher=kw.get('publisher'),
            shelf_number=kw.get('shelf_number'),
        )
        db.session.add(b)
        db.session.commit()
        return b
    return _book


@pytest.fixture()
def member(app):
    def _member(status='Active', email='member@example.com', **kw):
        m = Member(
            name=kw.get('name', 'Alice Smith'),
            email=email,
            phone=kw.get('phone', '9876543210'),
            address=kw.get('address'),
            status=status,
            membership_type=kw.get('membership_type', 'Regular'),
        )
        db.session.add(m)
        db.session.commit()
        return m
    return _member


@pytest.fixture()
def issued(app, book, member):
    """An open BookIssue whose due_date sits `overdue_days` in the PAST.

    overdue_days = 0  -> due today          (boundary: no fine)
    overdue_days = 1  -> one day late       (boundary: first fine)
    overdue_days = -1 -> due tomorrow       (not yet due)

    Returns (issue, book, member).
    """
    counter = itertools.count()

    def _issued(overdue_days=0, qty=3):
        # Unique keys so a test may build several loans without colliding on
        # the UNIQUE constraints on books.isbn / members.email.
        n = next(counter)
        b = book(qty=qty, isbn=f'LOAN-{n:04d}')
        m = member(email=f'loan{n:04d}@example.com')
        due = date.today() - timedelta(days=overdue_days)
        issue = BookIssue(
            member_id=m.id,
            book_id=b.id,
            issue_date=due - timedelta(days=14),
            due_date=due,
            status='Issued',
        )
        b.available_quantity = qty - 1          # one copy is out on loan
        db.session.add(issue)
        db.session.commit()
        return issue, b, m
    return _issued


@pytest.fixture()
def returned(app, issued):
    """A completed loan with a recorded fine. Returns (issue, book, member, ret)."""
    def _returned(overdue_days=0, qty=3):
        issue, b, m = issued(overdue_days=overdue_days, qty=qty)
        fine = round(max(0, overdue_days) * 0.50, 2)
        ret = BookReturn(issue_id=issue.id, return_date=date.today(), fine=fine)
        issue.status = 'Returned'
        b.available_quantity = qty
        db.session.add(ret)
        db.session.commit()
        return issue, b, m, ret
    return _returned


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

@pytest.fixture()
def refresh(app):
    """Drop cached state so the outer session sees what a request committed.

    Each test-client request runs in its own app context and therefore its own
    scoped session; without expiring, the fixture-held objects show stale
    attribute values.
    """
    def _refresh():
        db.session.expire_all()
    return _refresh


@pytest.fixture()
def captured(app):
    """Record every (template, context) rendered during a test.

    Lets tests assert on what the view actually passed to Jinja — e.g.
    `captured[-1][1]['pagination'].total` — instead of scraping HTML.
    """
    from flask import template_rendered

    recorded = []

    def _record(sender, template, context, **extra):
        recorded.append((template, context))

    template_rendered.connect(_record, app)
    try:
        yield recorded
    finally:
        template_rendered.disconnect(_record, app)


@pytest.fixture()
def valid_book_form():
    """Minimum valid payload for POST /books/add."""
    return {
        'title': 'Test Driven Development',
        'author': 'Kent Beck',
        'isbn': '978-0321146533',
        'category': 'Programming',
        'quantity': '5',
        'publisher': 'Addison-Wesley',
        'shelf_number': 'A-12',
    }


@pytest.fixture()
def valid_member_form():
    """Minimum valid payload for POST /members/add."""
    return {
        'name': 'Bob Jones',
        'email': 'bob.jones@example.com',
        'phone': '9876543210',
        'address': '221B Baker Street',
        'membership_type': 'Regular',
    }
