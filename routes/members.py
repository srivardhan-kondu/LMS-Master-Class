from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import db, Member, BookIssue
import re
import logging

members_bp = Blueprint('members', __name__)
audit_logger = logging.getLogger('lms.audit')

_EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
_PHONE_RE = re.compile(r'^[\d\s\-\+\(\)]{7,20}$')
_ALLOWED_STATUSES = {'Active', 'Inactive'}
_ALLOWED_MEMBERSHIP_TYPES = {'Regular', 'Premium'}


def _validate_email(email: str) -> tuple[str | None, str | None]:
    val = (email or '').strip().lower()
    if not val:
        return None, 'Email is required.'
    if len(val) > 100:
        return None, 'Email must be at most 100 characters.'
    if not _EMAIL_RE.match(val):
        return None, 'Please enter a valid email address.'
    return val, None


@members_bp.route('/members', methods=['GET'])
@login_required
def list_members():
    search_query = request.args.get('search', '')
    query = Member.query

    if search_query:
        query = query.filter(
            (Member.name.ilike(f'%{search_query}%')) |
            (Member.email.ilike(f'%{search_query}%')) |
            (Member.phone.ilike(f'%{search_query}%'))
        )

    page_raw = request.args.get('page', '1')
    try:
        page = max(1, int(page_raw))
    except (ValueError, TypeError):
        page = 1
    per_page = 10
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    members = pagination.items

    return render_template(
        'members.html',
        members=members,
        pagination=pagination,
        search_query=search_query
    )


@members_bp.route('/members/add', methods=['POST'])
@login_required
def add_member():
    if current_user.role not in ['Admin', 'Librarian']:
        flash('Permission denied.', 'danger')
        return redirect(url_for('members.list_members'))

    errors = []

    # Name validation
    name = (request.form.get('name') or '').strip()
    if not name or len(name) > 150:
        errors.append('Name is required and must be at most 150 characters.')

    # Fix #17: Email validation using regex
    email, err = _validate_email(request.form.get('email'))
    if err:
        errors.append(err)

    # Phone: optional but must match pattern if provided
    phone = (request.form.get('phone') or '').strip()
    if phone and not _PHONE_RE.match(phone):
        errors.append('Phone number format is invalid.')
    phone = phone[:20] or None

    # Address: optional text
    address = (request.form.get('address') or '').strip()[:500] or None

    # Membership type must be from allowed set
    membership_type = request.form.get('membership_type', 'Regular')
    if membership_type not in _ALLOWED_MEMBERSHIP_TYPES:
        membership_type = 'Regular'

    if errors:
        for e in errors:
            flash(e, 'danger')
        return redirect(url_for('members.list_members'))

    existing = Member.query.filter_by(email=email).first()
    if existing:
        flash('Member with this email already exists.', 'danger')
        return redirect(url_for('members.list_members'))

    member = Member(
        name=name,
        email=email,
        phone=phone,
        address=address,
        membership_type=membership_type,
        status='Active'
    )
    db.session.add(member)
    db.session.commit()
    audit_logger.info(
        f"Member added: id={member.id} email='{email}' by user='{current_user.username}'"
    )
    flash('Member added successfully!', 'success')
    return redirect(url_for('members.list_members'))


@members_bp.route('/members/edit/<int:id>', methods=['POST'])
@login_required
def edit_member(id):
    if current_user.role not in ['Admin', 'Librarian']:
        flash('Permission denied.', 'danger')
        return redirect(url_for('members.list_members'))

    member = Member.query.get_or_404(id)

    errors = []

    name = (request.form.get('name') or '').strip()
    if not name or len(name) > 150:
        errors.append('Name is required and must be at most 150 characters.')

    email, err = _validate_email(request.form.get('email'))
    if err:
        errors.append(err)

    phone = (request.form.get('phone') or '').strip()
    if phone and not _PHONE_RE.match(phone):
        errors.append('Phone number format is invalid.')
    phone = phone[:20] or None

    address = (request.form.get('address') or '').strip()[:500] or None

    membership_type = request.form.get('membership_type', member.membership_type)
    if membership_type not in _ALLOWED_MEMBERSHIP_TYPES:
        membership_type = member.membership_type

    status = request.form.get('status', 'Active')
    if status not in _ALLOWED_STATUSES:
        status = 'Active'

    if errors:
        for e in errors:
            flash(e, 'danger')
        return redirect(url_for('members.list_members'))

    member.name = name
    member.email = email
    member.phone = phone
    member.address = address
    member.membership_type = membership_type
    member.status = status

    db.session.commit()
    audit_logger.info(
        f"Member edited: id={id} email='{email}' by user='{current_user.username}'"
    )
    flash('Member updated successfully!', 'success')
    return redirect(url_for('members.list_members'))


@members_bp.route('/members/delete/<int:id>', methods=['POST'])
@login_required
def delete_member(id):
    if current_user.role != 'Admin':
        flash('Only admins can delete members.', 'danger')
        return redirect(url_for('members.list_members'))

    member = Member.query.get_or_404(id)

    # Check if they have active book issues
    active_issues = BookIssue.query.filter_by(member_id=id, status='Issued').count()
    if active_issues > 0:
        flash('Cannot delete member: active book issues exist.', 'danger')
        return redirect(url_for('members.list_members'))

    member_email = member.email
    db.session.delete(member)
    db.session.commit()
    audit_logger.warning(
        f"Member DELETED: id={id} email='{member_email}' by user='{current_user.username}'"
    )
    flash('Member deleted successfully!', 'success')
    return redirect(url_for('members.list_members'))
