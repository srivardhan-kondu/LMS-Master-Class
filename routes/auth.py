from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from models import db, User, Book, Member, BookIssue, BookReturn
from datetime import datetime
from urllib.parse import urlparse, urljoin
from sqlalchemy import func, case
import logging
import time

auth_bp = Blueprint('auth', __name__)
audit_logger = logging.getLogger('lms.audit')

# --- Fix #11/#16: Bounded in-memory rate limiter ---
_login_attempts: dict[str, list[float]] = {}
_MAX_TRACKED_IPS = 10_000
_WINDOW_SECONDS  = 60
_MAX_ATTEMPTS    = 10
_CLEANUP_INTERVAL = 300  # Run cleanup every 5 minutes
_last_cleanup: float = 0.0


def _cleanup_old_attempts() -> None:
    """Evict stale IPs to prevent unbounded memory growth (Fix #11)."""
    global _last_cleanup
    now = time.time()
    if now - _last_cleanup < _CLEANUP_INTERVAL:
        return
    _last_cleanup = now

    stale = [ip for ip, times in _login_attempts.items()
             if not any(now - t < 3600 for t in times)]
    for ip in stale:
        del _login_attempts[ip]

    # Cap total size: evict the oldest-activity IPs first
    if len(_login_attempts) > _MAX_TRACKED_IPS:
        sorted_ips = sorted(_login_attempts, key=lambda ip: max(_login_attempts[ip]))
        for ip in sorted_ips[:len(_login_attempts) - _MAX_TRACKED_IPS // 2]:
            del _login_attempts[ip]


def _is_rate_limited(ip: str) -> bool:
    """Block IP if > MAX_ATTEMPTS login attempts within WINDOW_SECONDS."""
    _cleanup_old_attempts()
    now = time.time()
    attempts = _login_attempts.get(ip, [])
    # Slide window: discard attempts older than window
    attempts = [t for t in attempts if now - t < _WINDOW_SECONDS]
    _login_attempts[ip] = attempts
    return len(attempts) >= _MAX_ATTEMPTS


def _record_attempt(ip: str) -> None:
    attempts = _login_attempts.get(ip, [])
    attempts.append(time.time())
    _login_attempts[ip] = attempts


def _is_safe_url(target: str) -> bool:
    """Validate redirect URL is same-host (Fix #2)."""
    ref_url  = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ('http', 'https') and ref_url.netloc == test_url.netloc


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('auth.dashboard'))

    if request.method == 'POST':
        client_ip = request.remote_addr

        if _is_rate_limited(client_ip):
            audit_logger.warning(f"Rate limit hit on login from IP={client_ip}")
            flash('Too many login attempts. Please wait a minute before trying again.', 'danger')
            return render_template('login.html'), 429

        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        if not username or len(username) > 80 or not password:
            flash('Invalid username or password.', 'danger')
            return render_template('login.html')

        _record_attempt(client_ip)
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            audit_logger.info(
                f"Successful login: user='{username}' role='{user.role}' ip={client_ip}"
            )
            flash('Successfully logged in!', 'success')

            next_page = request.args.get('next')
            if next_page and not _is_safe_url(next_page):
                audit_logger.warning(
                    f"Open redirect blocked: user='{username}' target='{next_page}'"
                )
                next_page = None
            return redirect(next_page or url_for('auth.dashboard'))
        else:
            audit_logger.warning(f"Failed login: user='{username}' ip={client_ip}")
            flash('Invalid username or password.', 'danger')

    return render_template('login.html')


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    audit_logger.info(
        f"User logged out: user='{current_user.username}' ip={request.remote_addr}"
    )
    logout_user()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/dashboard')
@login_required
def dashboard():
    # Fix #4: Reduce 6 queries → 4 queries by combining BookIssue counts in one pass
    today = datetime.utcnow().date()

    total_books   = Book.query.count()                                          # Q1
    total_members = Member.query.count()                                        # Q2

    # Combine issued_books + pending_returns into a single aggregated query (Q3)
    issue_stats = db.session.query(
        func.count(BookIssue.id).label('total_issued'),
        func.sum(
            case(
                (BookIssue.due_date < today, 1),
                else_=0
            )
        ).label('pending_returns')
    ).filter(BookIssue.status == 'Issued').one()

    issued_books    = issue_stats.total_issued or 0
    pending_returns = issue_stats.pending_returns or 0

    # available_books sum (Q4)
    available_books = db.session.query(
        func.sum(Book.available_quantity)
    ).scalar() or 0

    # Category distribution for Chart.js (Q5)
    categories_data   = db.session.query(
        Book.category, func.count(Book.id)
    ).group_by(Book.category).all()
    categories_labels = [c[0] for c in categories_data]
    categories_counts = [c[1] for c in categories_data]

    return render_template(
        'dashboard.html',
        total_books=total_books,
        available_books=available_books,
        issued_books=issued_books,
        total_members=total_members,
        pending_returns=pending_returns,
        categories_labels=categories_labels,
        categories_counts=categories_counts
    )
