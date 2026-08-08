from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import db, Book, Member, BookIssue, BookReturn
from datetime import datetime, timedelta
from sqlalchemy.orm import joinedload
import logging

transactions_bp = Blueprint('transactions', __name__)
audit_logger = logging.getLogger('lms.audit')


@transactions_bp.route('/transactions', methods=['GET'])
@login_required
def list_transactions():
    # Fix #5/#13: Paginate instead of loading every record into memory
    page_raw = request.args.get('page', '1')
    try:
        page = max(1, int(page_raw))
    except (ValueError, TypeError):
        page = 1
    per_page = 20

    # Fix #14: Eager-load book and member in a single JOIN — eliminates N+1 from template
    pagination = BookIssue.query\
        .options(joinedload(BookIssue.member), joinedload(BookIssue.book))\
        .order_by(BookIssue.issue_date.desc())\
        .paginate(page=page, per_page=per_page, error_out=False)

    issues = pagination.items

    # Fix #3: Only load BookReturn rows for the issue IDs on this page
    issue_ids = [i.id for i in issues]
    returns = {}
    if issue_ids:
        returns = {
            r.issue_id: r
            for r in BookReturn.query.filter(
                BookReturn.issue_id.in_(issue_ids)
            ).all()
        }

    # Calculate pending fines on-the-fly for view
    today = datetime.utcnow().date()
    fine_rate = 0.50  # $0.50 per day
    overdue_fines = {}
    for issue in issues:
        if issue.status == 'Issued' and issue.due_date < today:
            late_days = (today - issue.due_date).days
            overdue_fines[issue.id] = round(late_days * fine_rate, 2)
        else:
            overdue_fines[issue.id] = 0.00

    # For issuance forms
    active_members  = Member.query.filter_by(status='Active').all()
    available_books = Book.query.filter(Book.available_quantity > 0).all()

    return render_template(
        'transactions.html',
        issues=issues,
        pagination=pagination,
        returns=returns,
        overdue_fines=overdue_fines,
        active_members=active_members,
        available_books=available_books
    )


@transactions_bp.route('/issue-book', methods=['POST'])
@login_required
def issue_book():
    if current_user.role not in ['Admin', 'Librarian']:
        flash('Permission denied.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    # Validate all inputs
    member_id_raw  = request.form.get('member_id', '')
    book_id_raw    = request.form.get('book_id', '')
    days_to_due_raw = request.form.get('days_to_due', '14')

    try:
        member_id = int(member_id_raw)
    except (ValueError, TypeError):
        flash('Invalid member selection.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    try:
        book_id = int(book_id_raw)
    except (ValueError, TypeError):
        flash('Invalid book selection.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    try:
        days_to_due = int(days_to_due_raw)
        if days_to_due < 1 or days_to_due > 365:
            raise ValueError("days_to_due out of range")
    except (ValueError, TypeError):
        flash('Loan duration must be between 1 and 365 days.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    member = db.session.get(Member, member_id)
    book   = db.session.get(Book, book_id)

    if not member or member.status != 'Active':
        flash('Cannot issue book: Member is inactive or does not exist.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    if not book or book.available_quantity <= 0:
        flash('Cannot issue book: Book is out of stock.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    # Fix #10: Compute today once — avoids midnight edge-case date mismatch
    today = datetime.utcnow().date()

    # Fix #16: Atomic decrement — prevents race condition where two concurrent
    # requests both pass the availability check and both decrement to -1.
    updated_rows = db.session.execute(
        db.update(Book)
        .where(Book.id == book_id, Book.available_quantity > 0)
        .values(available_quantity=Book.available_quantity - 1)
    ).rowcount

    if updated_rows == 0:
        flash('Cannot issue book: Book is out of stock (race condition avoided).', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    # Create issue record
    issue = BookIssue(
        member_id=member.id,
        book_id=book.id,
        issue_date=today,
        due_date=today + timedelta(days=days_to_due),
        status='Issued'
    )
    db.session.add(issue)
    db.session.commit()
    audit_logger.info(
        f"Book issued: book_id={book.id} title='{book.title}' to member_id={member.id} "
        f"name='{member.name}' by user='{current_user.username}'"
    )
    flash(f'Book "{book.title}" successfully issued to {member.name}!', 'success')
    return redirect(url_for('transactions.list_transactions'))


@transactions_bp.route('/return-book/<int:issue_id>', methods=['POST'])
@login_required
def return_book(issue_id):
    if current_user.role not in ['Admin', 'Librarian']:
        flash('Permission denied.', 'danger')
        return redirect(url_for('transactions.list_transactions'))

    issue = BookIssue.query.get_or_404(issue_id)

    if issue.status == 'Returned':
        flash('This book is already returned.', 'warning')
        return redirect(url_for('transactions.list_transactions'))

    # Fix #10: Single datetime.utcnow() call
    today      = datetime.utcnow().date()
    fine_rate  = 0.50  # $0.50 per day
    fine_amount = 0.00

    if today > issue.due_date:
        late_days   = (today - issue.due_date).days
        fine_amount = round(late_days * fine_rate, 2)

    issue.status = 'Returned'

    # Atomic increment to keep count consistent
    db.session.execute(
        db.update(Book)
        .where(Book.id == issue.book_id)
        .values(available_quantity=Book.available_quantity + 1)
    )

    ret_record = BookReturn(
        issue_id=issue.id,
        return_date=today,
        fine=fine_amount
    )
    db.session.add(ret_record)
    db.session.commit()
    audit_logger.info(
        f"Book returned: issue_id={issue_id} fine=${fine_amount:.2f} "
        f"by user='{current_user.username}'"
    )

    if fine_amount > 0:
        flash(f'Book returned successfully. Late fine of ${fine_amount:.2f} applied.', 'warning')
    else:
        flash('Book returned successfully with zero fine!', 'success')

    return redirect(url_for('transactions.list_transactions'))
