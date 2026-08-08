"""Property-based tests (Hypothesis) — the AI-adjacent half of the strategy.

Instead of hand-picking inputs, Hypothesis searches the input space for a
counterexample and then SHRINKS it to the smallest failing case. Where the BVA
suite asserts specific known boundaries, these assert invariants that must hold
for EVERY input.

Note: @given is incompatible with function-scoped pytest fixtures, so the
stateful test builds its own app inline.
"""

import pytest
from datetime import date, timedelta
from hypothesis import given, settings, strategies as st, HealthCheck

from routes.books import _validate_int, _validate_str
from routes.members import _validate_email, _PHONE_RE

pytestmark = pytest.mark.property


# ==========================================================================
# _validate_int — invariants
# ==========================================================================

@given(st.integers())
def test_validate_int_never_returns_out_of_range(n):
    """A value is returned ONLY if it is inside the declared range."""
    value, error = _validate_int(str(n), 'Quantity', 1, 10000)
    assert (value is None) != (error is None)        # exactly one of the two
    if value is not None:
        assert 1 <= value <= 10000


@given(st.integers(min_value=1, max_value=10000))
def test_validate_int_accepts_everything_inside_the_range(n):
    assert _validate_int(str(n), 'Quantity', 1, 10000) == (n, None)


@given(st.integers(), st.integers(min_value=0, max_value=1000))
def test_validate_int_respects_arbitrary_bounds(n, span):
    low, high = 0, span
    value, error = _validate_int(str(n), 'Field', low, high)
    assert (error is None) == (low <= n <= high)


@given(st.text(alphabet=st.characters(blacklist_categories=('Nd',)), min_size=1))
def test_validate_int_rejects_text_without_digits(text):
    value, error = _validate_int(text, 'Quantity')
    assert value is None and error is not None


# ==========================================================================
# _validate_str — invariants
# ==========================================================================

@given(st.text(), st.integers(min_value=1, max_value=500))
def test_validate_str_output_is_always_stripped_and_bounded(raw, max_len):
    value, error = _validate_str(raw, 'Field', max_len)
    assert (value is None) != (error is None)
    if value is not None:
        assert value == value.strip()
        assert 1 <= len(value) <= max_len


@given(st.text(min_size=1, max_size=200).filter(lambda s: s.strip()))
def test_validate_str_accepts_any_nonblank_text_within_limit(raw):
    value, error = _validate_str(raw, 'Title', 200)
    assert error is None
    assert value == raw.strip()


@given(st.text(alphabet=' \t\n\r\x0b\x0c'))
def test_validate_str_rejects_all_whitespace(raw):
    value, error = _validate_str(raw, 'Title', 200)
    assert value is None and error == 'Title is required.'


# ==========================================================================
# _validate_email — invariants
# ==========================================================================

@given(st.text())
def test_validate_email_output_is_always_normalised(raw):
    value, error = _validate_email(raw)
    assert (value is None) != (error is None)
    if value is not None:
        assert value == value.strip().lower()
        assert len(value) <= 100
        assert '@' in value


@given(
    local=st.text(alphabet='abcdefghijklmnopqrstuvwxyz0123456789._%+-',
                  min_size=1, max_size=30).filter(lambda s: s.strip()),
    domain=st.text(alphabet='abcdefghijklmnopqrstuvwxyz0123456789-',
                   min_size=1, max_size=20),
    tld=st.text(alphabet='abcdefghijklmnopqrstuvwxyz', min_size=2, max_size=6),
)
def test_wellformed_addresses_are_accepted(local, domain, tld):
    value, error = _validate_email(f'{local}@{domain}.{tld}')
    assert error is None
    assert value == f'{local}@{domain}.{tld}'.lower()


@given(st.text(alphabet=st.characters(blacklist_characters='@'), max_size=50))
def test_addresses_without_an_at_sign_are_always_rejected(raw):
    value, _ = _validate_email(raw)
    assert value is None


# ==========================================================================
# Phone pattern — invariant
# ==========================================================================

@given(st.text(alphabet='0123456789 -+()', min_size=0, max_size=40))
def test_phone_pattern_accepts_exactly_the_documented_length_window(phone):
    assert (_PHONE_RE.match(phone) is not None) == (7 <= len(phone) <= 20)


# ==========================================================================
# Fine rule — invariants
# ==========================================================================

FINE_RATE = 0.50


def fine_for(due, today):
    return round((today - due).days * FINE_RATE, 2) if today > due else 0.00


@given(st.integers(min_value=-3650, max_value=3650))
def test_fine_is_never_negative(offset):
    due = date(2026, 6, 15)
    assert fine_for(due, due + timedelta(days=offset)) >= 0


@given(st.integers(min_value=0, max_value=3650),
       st.integers(min_value=0, max_value=3650))
def test_fine_is_monotonic_in_lateness(a, b):
    due = date(2026, 6, 15)
    later, earlier = max(a, b), min(a, b)
    assert fine_for(due, due + timedelta(days=later)) >= \
           fine_for(due, due + timedelta(days=earlier))


@given(st.integers(min_value=0, max_value=3650))
def test_fine_is_always_a_multiple_of_the_daily_rate(days):
    due = date(2026, 6, 15)
    fine = fine_for(due, due + timedelta(days=days))
    assert round(fine / FINE_RATE, 6) == int(round(fine / FINE_RATE, 6))


@given(st.dates(min_value=date(2000, 1, 1), max_value=date(2050, 12, 31)),
       st.integers(min_value=1, max_value=1000))
def test_fine_formula_holds_for_any_due_date(due, days_late):
    assert fine_for(due, due + timedelta(days=days_late)) == \
           round(days_late * FINE_RATE, 2)


# ==========================================================================
# Stateful: stock conservation under arbitrary issue/return sequences
# ==========================================================================

@settings(max_examples=25, deadline=None,
          suppress_health_check=[HealthCheck.too_slow])
@given(
    quantity=st.integers(min_value=1, max_value=4),
    operations=st.lists(st.sampled_from(['issue', 'return']),
                        min_size=0, max_size=12),
)
def test_stock_invariant_holds_under_any_operation_sequence(quantity, operations):
    """INVARIANT: available_quantity + open loans == quantity, and
    available_quantity never leaves [0, quantity] — whatever order the
    librarian issues and returns in.

    Driven through the real HTTP routes, so this exercises the actual
    availability guard rather than a reimplementation of it.
    """
    from app import create_app
    from models import db, User, Book, Member, BookIssue

    application = create_app()
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    with application.app_context():
        db.create_all()
        try:
            staff = User(username='prop', role='Librarian')
            staff.set_password('pw123456')
            book = Book(title='T', author='A', isbn='PROP-1',
                        category='C', quantity=quantity,
                        available_quantity=quantity)
            db.session.add_all([staff, book])
            db.session.commit()

            members = [Member(name=f'M{i}', email=f'p{i}@example.com',
                              status='Active') for i in range(6)]
            db.session.add_all(members)
            db.session.commit()
            member_ids = [m.id for m in members]
            book_id = book.id

            client = application.test_client()
            client.post('/login', data={'username': 'prop', 'password': 'pw123456'},
                        follow_redirects=True)

            cursor = 0
            for op in operations:
                if op == 'issue':
                    client.post('/issue-book',
                                data={'member_id': member_ids[cursor % len(member_ids)],
                                      'book_id': book_id},
                                follow_redirects=True)
                    cursor += 1
                else:
                    open_loan = BookIssue.query.filter_by(book_id=book_id,
                                                          status='Issued').first()
                    if open_loan:
                        client.post(f'/return-book/{open_loan.id}',
                                    follow_redirects=True)

                db.session.expire_all()
                current = db.session.get(Book, book_id)
                open_loans = BookIssue.query.filter_by(book_id=book_id,
                                                       status='Issued').count()

                assert 0 <= current.available_quantity <= quantity
                assert current.available_quantity + open_loans == quantity
        finally:
            db.session.remove()
            db.drop_all()
