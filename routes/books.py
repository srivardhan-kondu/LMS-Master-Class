from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import db, Book, BookIssue
import logging

books_bp = Blueprint('books', __name__)
audit_logger = logging.getLogger('lms.audit')


def _validate_str(value, field_name: str, max_len: int = 200) -> tuple[str | None, str | None]:
    """Strip and validate a string field. Returns (value, error_message)."""
    val = (value or '').strip()
    if not val:
        return None, f'{field_name} is required.'
    if len(val) > max_len:
        return None, f'{field_name} must be at most {max_len} characters.'
    return val, None


def _validate_int(value, field_name: str, min_val: int = 1, max_val: int = 10000) -> tuple[int | None, str | None]:
    """Parse and validate an integer field. Returns (value, error_message)."""
    try:
        val = int(value)
    except (TypeError, ValueError):
        return None, f'{field_name} must be a valid integer.'
    if val < min_val or val > max_val:
        return None, f'{field_name} must be between {min_val} and {max_val}.'
    return val, None


@books_bp.route('/books', methods=['GET'])
@login_required
def list_books():
    search_query = request.args.get('search', '')
    category_filter = request.args.get('category', '')
    author_filter = request.args.get('author', '')

    query = Book.query

    if search_query:
        query = query.filter(
            (Book.title.ilike(f'%{search_query}%')) |
            (Book.author.ilike(f'%{search_query}%')) |
            (Book.isbn.ilike(f'%{search_query}%'))
        )

    if category_filter:
        query = query.filter(Book.category == category_filter)

    if author_filter:
        query = query.filter(Book.author.ilike(f'%{author_filter}%'))

    # Get distinct categories for filters
    all_categories = db.session.query(Book.category).distinct().all()
    categories = [c[0] for c in all_categories if c[0]]

    # Pagination — Fix #5: validate page param
    page_raw = request.args.get('page', '1')
    try:
        page = max(1, int(page_raw))
    except (ValueError, TypeError):
        page = 1
    per_page = 10
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    books = pagination.items

    return render_template(
        'books.html',
        books=books,
        pagination=pagination,
        search_query=search_query,
        category_filter=category_filter,
        author_filter=author_filter,
        categories=categories
    )


@books_bp.route('/books/add', methods=['POST'])
@login_required
def add_book():
    if current_user.role not in ['Admin', 'Librarian']:
        flash('Permission denied.', 'danger')
        return redirect(url_for('books.list_books'))

    # Fix #5: Validate all inputs before use
    errors = []

    title, err = _validate_str(request.form.get('title'), 'Title', 200)
    if err: errors.append(err)

    author, err = _validate_str(request.form.get('author'), 'Author', 150)
    if err: errors.append(err)

    isbn, err = _validate_str(request.form.get('isbn'), 'ISBN', 50)
    if err: errors.append(err)

    category, err = _validate_str(request.form.get('category'), 'Category', 100)
    if err: errors.append(err)

    quantity, err = _validate_int(request.form.get('quantity', '1'), 'Quantity')
    if err: errors.append(err)

    # Optional fields — just truncate to safe length
    publisher = (request.form.get('publisher') or '').strip()[:150] or None
    shelf_number = (request.form.get('shelf_number') or '').strip()[:50] or None

    if errors:
        for e in errors:
            flash(e, 'danger')
        return redirect(url_for('books.list_books'))

    # Check if ISBN already exists
    existing = Book.query.filter_by(isbn=isbn).first()
    if existing:
        flash(f'A book with ISBN {isbn} already exists.', 'danger')
        return redirect(url_for('books.list_books'))

    book = Book(
        title=title,
        author=author,
        isbn=isbn,
        category=category,
        quantity=quantity,
        available_quantity=quantity,
        publisher=publisher,
        shelf_number=shelf_number
    )
    db.session.add(book)
    db.session.commit()
    audit_logger.info(
        f"Book added: id={book.id} title='{title}' isbn='{isbn}' "
        f"by user='{current_user.username}'"
    )
    flash('Book added successfully!', 'success')
    return redirect(url_for('books.list_books'))


@books_bp.route('/books/edit/<int:id>', methods=['POST'])
@login_required
def edit_book(id):
    if current_user.role not in ['Admin', 'Librarian']:
        flash('Permission denied.', 'danger')
        return redirect(url_for('books.list_books'))

    book = Book.query.get_or_404(id)

    # Fix #5: Validate inputs
    errors = []

    title, err = _validate_str(request.form.get('title'), 'Title', 200)
    if err: errors.append(err)

    author, err = _validate_str(request.form.get('author'), 'Author', 150)
    if err: errors.append(err)

    isbn, err = _validate_str(request.form.get('isbn'), 'ISBN', 50)
    if err: errors.append(err)

    category, err = _validate_str(request.form.get('category'), 'Category', 100)
    if err: errors.append(err)

    new_quantity, err = _validate_int(request.form.get('quantity', '1'), 'Quantity')
    if err: errors.append(err)

    if errors:
        for e in errors:
            flash(e, 'danger')
        return redirect(url_for('books.list_books'))

    # Calculate quantity diff to update available_quantity safely
    old_quantity = book.quantity
    diff = new_quantity - old_quantity

    book.title = title
    book.author = author
    book.isbn = isbn
    book.category = category
    book.publisher = (request.form.get('publisher') or '').strip()[:150] or None
    book.shelf_number = (request.form.get('shelf_number') or '').strip()[:50] or None
    book.quantity = new_quantity
    book.available_quantity = max(0, book.available_quantity + diff)

    db.session.commit()
    audit_logger.info(
        f"Book edited: id={id} title='{title}' by user='{current_user.username}'"
    )
    flash('Book updated successfully!', 'success')
    return redirect(url_for('books.list_books'))


@books_bp.route('/books/delete/<int:id>', methods=['POST'])
@login_required
def delete_book(id):
    if current_user.role != 'Admin':
        flash('Only admins can delete books.', 'danger')
        return redirect(url_for('books.list_books'))

    book = Book.query.get_or_404(id)

    # Verify not currently issued
    active_issues = BookIssue.query.filter_by(book_id=id, status='Issued').count()
    if active_issues > 0:
        flash('Cannot delete book: some copies are currently issued.', 'danger')
        return redirect(url_for('books.list_books'))

    book_title = book.title
    db.session.delete(book)
    db.session.commit()
    audit_logger.warning(
        f"Book DELETED: id={id} title='{book_title}' by user='{current_user.username}'"
    )
    flash('Book deleted successfully!', 'success')
    return redirect(url_for('books.list_books'))
