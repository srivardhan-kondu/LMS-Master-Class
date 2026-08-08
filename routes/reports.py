from datetime import datetime

from flask import Blueprint, render_template, jsonify, abort
from flask_login import login_required, current_user
from sqlalchemy import func, case
from models import db, Book, Member, BookIssue, BookReturn

reports_bp = Blueprint('reports', __name__)


def _require_admin_or_librarian():
    """Return 403 if caller is not Admin or Librarian."""
    if current_user.role not in ['Admin', 'Librarian']:
        abort(403)


@reports_bp.route('/reports', methods=['GET'])
@login_required
def show_reports():
    # Fix #15: datetime imported at module level (not inside function)
    today = datetime.utcnow().date()

    # 1. Book report stats — 2 queries
    total_books   = Book.query.count()
    book_agg = db.session.query(
        func.sum(Book.quantity).label('total_copies'),
        func.sum(Book.available_quantity).label('available_copies')
    ).one()
    total_copies     = book_agg.total_copies or 0
    available_copies = book_agg.available_copies or 0
    issued_copies    = total_copies - available_copies

    # 2. Member report stats — 1 query (count all + active + inactive together)
    member_agg = db.session.query(
        func.count(Member.id).label('total'),
        func.sum(case((Member.status == 'Active', 1), else_=0)).label('active'),
        func.sum(case((Member.status == 'Inactive', 1), else_=0)).label('inactive')
    ).one()
    total_members    = member_agg.total or 0
    active_members   = member_agg.active or 0
    inactive_members = member_agg.inactive or 0

    # 3. Fine report stats — 1 query for collected fines
    total_fine_collected = db.session.query(
        func.sum(BookReturn.fine)
    ).scalar() or 0.00

    # Fix #9: Push outstanding fine arithmetic into SQL — no Python loop over rows
    # julianday() is SQLite-specific; for Postgres use EXTRACT(EPOCH)/86400
    outstanding_fine_result = db.session.query(
        func.sum(
            (func.julianday(str(today)) - func.julianday(BookIssue.due_date)) * 0.50
        )
    ).filter(
        BookIssue.status == 'Issued',
        BookIssue.due_date < today
    ).scalar()
    outstanding_fine = round(float(outstanding_fine_result or 0.0), 2)

    return render_template(
        'reports.html',
        total_books=total_books,
        total_copies=total_copies,
        available_copies=available_copies,
        issued_copies=issued_copies,
        total_members=total_members,
        active_members=active_members,
        inactive_members=inactive_members,
        total_fine_collected=total_fine_collected,
        outstanding_fine=outstanding_fine
    )


@reports_bp.route('/reports/books/json')
@login_required
def book_report_json():
    _require_admin_or_librarian()
    books = Book.query.all()
    return jsonify([{
        'id':        b.id,
        'title':     b.title,
        'author':    b.author,
        'isbn':      b.isbn,
        'category':  b.category,
        'quantity':  b.quantity,
        'available': b.available_quantity
    } for b in books])


@reports_bp.route('/reports/members/json')
@login_required
def member_report_json():
    _require_admin_or_librarian()

    # Fix #1: Single aggregated JOIN query instead of N+1 COUNT queries
    results = db.session.query(
        Member,
        func.count(BookIssue.id).label('total_issues')
    ).outerjoin(BookIssue, Member.id == BookIssue.member_id)\
     .group_by(Member.id)\
     .all()

    return jsonify([{
        'id':              m.id,
        'name':            m.name,
        'email':           m.email,
        'phone':           m.phone,
        'status':          m.status,
        'membership_type': m.membership_type,
        'total_issues':    total_issues
    } for m, total_issues in results])


@reports_bp.route('/reports/fines/json')
@login_required
def fines_report_json():
    _require_admin_or_librarian()

    # Fix #2/#12: Single 4-table JOIN instead of N×3 individual queries
    results = db.session.query(BookReturn, BookIssue, Member, Book)\
        .join(BookIssue, BookReturn.issue_id == BookIssue.id)\
        .join(Member, BookIssue.member_id == Member.id)\
        .join(Book, BookIssue.book_id == Book.id)\
        .filter(BookReturn.fine > 0)\
        .all()

    return jsonify([{
        'return_id':   ret.id,
        'member':      member.name,
        'book':        book.title,
        'return_date': ret.return_date.strftime('%Y-%m-%d'),
        'fine':        float(ret.fine)
    } for ret, issue, member, book in results])
