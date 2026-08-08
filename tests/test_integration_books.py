"""Integration tests for routes/books.py — full request + database cycle."""

import pytest
from sqlalchemy.exc import IntegrityError

from models import db, Book, BookIssue

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------
# Create
# --------------------------------------------------------------------------

def test_add_book_persists_all_fields(client, login, valid_book_form):
    login('Librarian')
    response = client.post('/books/add', data=valid_book_form, follow_redirects=True)

    assert response.status_code == 200
    b = Book.query.one()
    assert b.title == 'Test Driven Development'
    assert b.author == 'Kent Beck'
    assert b.isbn == '978-0321146533'
    assert b.category == 'Programming'
    assert b.quantity == 5
    assert b.available_quantity == 5
    assert b.publisher == 'Addison-Wesley'
    assert b.shelf_number == 'A-12'


def test_add_book_strips_surrounding_whitespace(client, login, valid_book_form):
    login('Librarian')
    form = dict(valid_book_form, title='   Refactoring   ', author='  Fowler  ')
    client.post('/books/add', data=form, follow_redirects=True)
    b = Book.query.one()
    assert b.title == 'Refactoring'
    assert b.author == 'Fowler'


def test_add_book_rejects_duplicate_isbn(client, login, valid_book_form):
    login('Librarian')
    client.post('/books/add', data=valid_book_form, follow_redirects=True)
    response = client.post('/books/add', data=valid_book_form, follow_redirects=True)

    assert Book.query.count() == 1
    assert b'already exists' in response.data


def test_add_book_reports_every_validation_error_at_once(client, login):
    login('Librarian')
    response = client.post('/books/add',
                           data={'title': '', 'author': '', 'isbn': '',
                                 'category': '', 'quantity': '0'},
                           follow_redirects=True)
    assert Book.query.count() == 0
    for field in (b'Title', b'Author', b'ISBN', b'Category', b'Quantity'):
        assert field in response.data


# --------------------------------------------------------------------------
# Read / search / filter
# --------------------------------------------------------------------------

@pytest.fixture()
def catalogue(book):
    book(isbn='C-1', title='Clean Code', author='Robert Martin', category='Programming')
    book(isbn='C-2', title='Clean Architecture', author='Robert Martin', category='Programming')
    book(isbn='C-3', title='Dune', author='Frank Herbert', category='Fiction')
    book(isbn='C-4', title='Sapiens', author='Yuval Harari', category='History')


@pytest.mark.parametrize('term,expected_isbns', [
    ('Clean',    {'C-1', 'C-2'}),          # matches title
    ('clean',    {'C-1', 'C-2'}),          # ilike -> case insensitive
    ('Martin',   {'C-1', 'C-2'}),          # matches author
    ('C-3',      {'C-3'}),                 # matches isbn
    ('Dune',     {'C-3'}),
    ('zzz',      set()),                   # no match
    ('',         {'C-1', 'C-2', 'C-3', 'C-4'}),   # empty search -> no filter
])
def test_search_matches_title_author_and_isbn(client, login, catalogue, captured,
                                              term, expected_isbns):
    login('Librarian')
    client.get(f'/books?search={term}')
    found = {b.isbn for b in captured[-1][1]['books']}
    assert found == expected_isbns


def test_category_filter_is_exact_match(client, login, catalogue, captured):
    login('Librarian')
    client.get('/books?category=Programming')
    assert {b.isbn for b in captured[-1][1]['books']} == {'C-1', 'C-2'}

    client.get('/books?category=program')          # partial -> no rows
    assert captured[-1][1]['books'] == []


def test_author_filter_is_partial_match(client, login, catalogue, captured):
    login('Librarian')
    client.get('/books?author=herbert')
    assert {b.isbn for b in captured[-1][1]['books']} == {'C-3'}


def test_filters_combine(client, login, catalogue, captured):
    login('Librarian')
    client.get('/books?search=Clean&category=Programming&author=Martin')
    assert {b.isbn for b in captured[-1][1]['books']} == {'C-1', 'C-2'}


def test_category_dropdown_lists_distinct_categories(client, login, catalogue, captured):
    login('Librarian')
    client.get('/books')
    assert sorted(captured[-1][1]['categories']) == ['Fiction', 'History', 'Programming']


# --------------------------------------------------------------------------
# Update
# --------------------------------------------------------------------------

def test_edit_book_updates_fields(client, login, book, refresh, valid_book_form):
    login('Librarian')
    b = book(qty=5, isbn='EDIT-1')
    client.post(f'/books/edit/{b.id}',
                data=dict(valid_book_form, isbn='EDIT-1', title='Renamed'),
                follow_redirects=True)
    refresh()
    assert b.title == 'Renamed'
    assert b.author == 'Kent Beck'


@pytest.mark.parametrize('old_qty,available,new_qty,expected_available', [
    (5, 5, 8, 8),     # +3 copies added, all shelf-available
    (5, 2, 8, 5),     # +3 while 3 are on loan
    (5, 5, 3, 3),     # -2 copies withdrawn
    (5, 1, 2, 0),     # -3 while 4 on loan: 1 + (-3) = -2, clamped to 0
    (5, 0, 1, 0),     # already at zero, stays at zero
])
def test_edit_book_adjusts_available_by_quantity_delta(client, login, book, refresh,
                                                       valid_book_form, old_qty,
                                                       available, new_qty,
                                                       expected_available):
    """available_quantity moves by the same delta as quantity, floored at 0
    (routes/books.py:170-181)."""
    login('Librarian')
    b = book(qty=old_qty, available=available, isbn='DELTA-1')

    client.post(f'/books/edit/{b.id}',
                data=dict(valid_book_form, isbn='DELTA-1', quantity=str(new_qty)),
                follow_redirects=True)
    refresh()

    assert b.quantity == new_qty
    assert b.available_quantity == max(0, available + (new_qty - old_qty))
    assert b.available_quantity >= 0


def test_edit_book_rejects_invalid_quantity(client, login, book, refresh,
                                            valid_book_form):
    login('Librarian')
    b = book(qty=5, isbn='EDIT-2')
    client.post(f'/books/edit/{b.id}',
                data=dict(valid_book_form, isbn='EDIT-2', quantity='0'),
                follow_redirects=True)
    refresh()
    assert b.quantity == 5          # unchanged


def test_edit_nonexistent_book_returns_404(client, login, valid_book_form):
    login('Librarian')
    response = client.post('/books/edit/99999', data=valid_book_form)
    assert response.status_code == 404


@pytest.mark.xfail(raises=IntegrityError, strict=True,
                   reason='DEFECT LMS-001: routes/books.py:138-188 never checks ISBN '
                          'uniqueness on edit (add does, at books.py:113). Editing a '
                          'book to an ISBN already held by another book escapes the '
                          'validation layer and dies on the DB UNIQUE constraint with '
                          'an unhandled 500 instead of a flash message.')
def test_edit_book_should_reject_duplicate_isbn(client, login, book, valid_book_form):
    login('Librarian')
    book(isbn='TAKEN-999', qty=1)
    target = book(isbn='OWN-111', qty=1)

    response = client.post(f'/books/edit/{target.id}',
                           data=dict(valid_book_form, isbn='TAKEN-999'),
                           follow_redirects=True)

    assert b'already exists' in response.data
    assert Book.query.filter_by(isbn='TAKEN-999').count() == 1


# --------------------------------------------------------------------------
# Delete
# --------------------------------------------------------------------------

def test_admin_can_delete_book(client, login, book):
    login('Admin')
    b = book(qty=1, isbn='DEL-1')
    client.post(f'/books/delete/{b.id}', follow_redirects=True)
    assert Book.query.count() == 0


def test_librarian_cannot_delete_book(client, login, book):
    login('Librarian')
    b = book(qty=1, isbn='DEL-2')
    response = client.post(f'/books/delete/{b.id}', follow_redirects=True)
    assert Book.query.count() == 1
    assert b'Only admins can delete books' in response.data


def test_cannot_delete_book_with_active_issue(client, login, issued):
    login('Admin')
    _, b, _ = issued()
    response = client.post(f'/books/delete/{b.id}', follow_redirects=True)
    assert Book.query.count() == 1
    assert b'currently issued' in response.data


def test_can_delete_book_once_all_copies_returned(client, login, returned):
    login('Admin')
    _, b, _, _ = returned(overdue_days=2)
    client.post(f'/books/delete/{b.id}', follow_redirects=True)
    assert Book.query.count() == 0
    assert BookIssue.query.count() == 0      # cascade


def test_delete_nonexistent_book_returns_404(client, login):
    login('Admin')
    assert client.post('/books/delete/99999').status_code == 404
