"""Security tests: CSRF, injection, XSS, open redirect, headers, cookies,
session hygiene and information leakage.
"""

import re
import pytest

from models import db, Book, Member, User

pytestmark = [pytest.mark.security, pytest.mark.integration]


# ==========================================================================
# CSRF — proven against a SEPARATE app with protection left switched ON
# ==========================================================================

@pytest.fixture()
def csrf_app():
    """Same app, but WITHOUT the WTF_CSRF_ENABLED=False override used elsewhere."""
    from app import create_app
    application = create_app()
    application.config.update(TESTING=True, SERVER_NAME='localhost')
    assert application.config['WTF_CSRF_ENABLED'] is True
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def csrf_client(csrf_app):
    return csrf_app.test_client()


def _token_from(html: bytes) -> str:
    match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, 'no csrf_token field rendered'
    return match.group(1).decode()


def test_login_form_renders_a_csrf_token(csrf_client):
    assert _token_from(csrf_client.get('/login').data)


def test_post_without_csrf_token_is_rejected(csrf_client, csrf_app):
    user = User(username='admin', role='Admin')
    user.set_password('pw123456')
    db.session.add(user)
    db.session.commit()

    response = csrf_client.post('/login', data={'username': 'admin',
                                                'password': 'pw123456'})
    assert response.status_code == 400
    assert b'CSRF' in response.data


def test_post_with_a_forged_csrf_token_is_rejected(csrf_client):
    csrf_client.get('/login')
    response = csrf_client.post('/login', data={'username': 'admin',
                                                'password': 'pw123456',
                                                'csrf_token': 'clearly-not-valid'})
    assert response.status_code == 400


def test_post_with_a_valid_csrf_token_succeeds(csrf_client, csrf_app):
    user = User(username='admin', role='Admin')
    user.set_password('pw123456')
    db.session.add(user)
    db.session.commit()

    token = _token_from(csrf_client.get('/login').data)
    response = csrf_client.post('/login',
                                data={'username': 'admin', 'password': 'pw123456',
                                      'csrf_token': token},
                                follow_redirects=True)
    assert response.status_code == 200
    assert b'Successfully logged in' in response.data


def test_state_changing_route_rejects_missing_token(csrf_client, csrf_app,
                                                    valid_book_form):
    user = User(username='admin', role='Admin')
    user.set_password('pw123456')
    db.session.add(user)
    db.session.commit()

    token = _token_from(csrf_client.get('/login').data)
    csrf_client.post('/login', data={'username': 'admin', 'password': 'pw123456',
                                     'csrf_token': token}, follow_redirects=True)

    response = csrf_client.post('/books/add', data=valid_book_form)
    assert response.status_code == 400
    assert Book.query.count() == 0


# ==========================================================================
# Open redirect (routes/auth.py:96-102)
# ==========================================================================

@pytest.mark.parametrize('malicious', [
    'http://evil.com',
    'https://evil.com/phish',
    '//evil.com',
    'http://localhost.evil.com',
])
def test_login_ignores_offsite_next_parameter(client, make_user, malicious):
    make_user(username='admin', password='pw123456')
    response = client.post(f'/login?next={malicious}',
                           data={'username': 'admin', 'password': 'pw123456'})
    assert response.status_code == 302
    assert 'evil.com' not in response.headers['Location']
    assert '/dashboard' in response.headers['Location']


def test_login_honours_a_safe_next_parameter(client, make_user):
    make_user(username='admin', password='pw123456')
    response = client.post('/login?next=/books',
                           data={'username': 'admin', 'password': 'pw123456'})
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/books')


# ==========================================================================
# SQL injection — all queries go through the ORM, so these must be inert
# ==========================================================================

SQLI_PAYLOADS = [
    "' OR '1'='1",
    "'; DROP TABLE books;--",
    "1' UNION SELECT username, password_hash FROM users--",
    "admin'--",
    "%' OR 1=1--",
]


@pytest.mark.parametrize('payload', SQLI_PAYLOADS)
def test_book_search_is_injection_safe(client, login, book, captured, payload):
    login('Librarian')
    book(qty=1, isbn='SAFE-1', title='Legitimate Book')

    response = client.get('/books', query_string={'search': payload})

    assert response.status_code == 200
    assert captured[-1][1]['books'] == []        # treated as a literal, matches nothing
    assert Book.query.count() == 1               # table still there


@pytest.mark.parametrize('payload', SQLI_PAYLOADS)
def test_member_search_is_injection_safe(client, login, member, captured, payload):
    login('Librarian')
    member(email='safe@example.com')
    response = client.get('/members', query_string={'search': payload})
    assert response.status_code == 200
    assert captured[-1][1]['members'] == []
    assert Member.query.count() == 1


@pytest.mark.parametrize('payload', ["admin'--", "' OR '1'='1"])
def test_login_is_injection_safe(client, make_user, payload):
    make_user(username='admin', password='pw123456')
    response = client.post('/login', data={'username': payload,
                                           'password': payload},
                           follow_redirects=True)
    assert b'Invalid username or password' in response.data


# ==========================================================================
# Cross-site scripting — Jinja autoescaping must neutralise stored payloads
# ==========================================================================

XSS_PAYLOADS = [
    "<script>alert('xss')</script>",
    "<img src=x onerror=alert(1)>",
    "<svg/onload=alert(1)>",
    "\"><script>alert(1)</script>",
]


@pytest.mark.parametrize('payload', XSS_PAYLOADS)
def test_stored_xss_in_book_title_is_escaped(client, login, valid_book_form, payload):
    login('Librarian')
    client.post('/books/add', data=dict(valid_book_form, title=payload),
                follow_redirects=True)

    body = client.get('/books').data
    assert payload.encode() not in body          # never echoed raw
    assert b'&lt;' in body or b'&#34;' in body   # escaped instead


@pytest.mark.parametrize('payload', XSS_PAYLOADS)
def test_stored_xss_in_member_name_is_escaped(client, login, valid_member_form, payload):
    login('Librarian')
    client.post('/members/add', data=dict(valid_member_form, name=payload),
                follow_redirects=True)
    assert payload.encode() not in client.get('/members').data


def test_reflected_xss_in_search_is_escaped(client, login):
    login('Librarian')
    payload = "<script>alert('reflected')</script>"
    response = client.get('/books', query_string={'search': payload})
    assert payload.encode() not in response.data


# ==========================================================================
# Security headers (app.py:39-52)
# ==========================================================================

@pytest.mark.parametrize('header,expected', [
    ('X-Content-Type-Options', 'nosniff'),
    ('X-Frame-Options', 'SAMEORIGIN'),
    ('Referrer-Policy', 'strict-origin-when-cross-origin'),
    ('X-XSS-Protection', '1; mode=block'),
])
def test_security_headers_present_on_every_response(client, login, header, expected):
    login('Librarian')
    for url in ('/login', '/dashboard', '/books', '/reports/books/json'):
        response = client.get(url)
        assert response.headers.get(header) == expected, f'missing on {url}'


def test_content_security_policy_is_restrictive(client):
    csp = client.get('/login').headers['Content-Security-Policy']
    assert "default-src 'self'" in csp
    assert "img-src 'self' data:" in csp
    assert "'unsafe-eval'" not in csp
    assert "script-src 'self'" in csp
    assert "'unsafe-inline'" not in csp.split('style-src')[0]   # not in script-src


def test_headers_present_on_error_responses(client, login):
    login('Librarian')
    response = client.get('/definitely-not-a-route')
    assert response.status_code == 404
    assert response.headers.get('X-Content-Type-Options') == 'nosniff'


# ==========================================================================
# Session cookie hardening (config.py:26-29)
# ==========================================================================

def test_session_cookie_is_httponly_and_samesite(client, make_user):
    make_user(username='admin', password='pw123456')
    response = client.post('/login', data={'username': 'admin',
                                           'password': 'pw123456'})
    cookies = [v for k, v in response.headers if k == 'Set-Cookie']
    session_cookie = next(c for c in cookies if c.startswith('session='))

    assert 'HttpOnly' in session_cookie
    assert 'SameSite=Lax' in session_cookie


def test_secure_flag_is_currently_off(app):
    """DOCUMENTED GAP: config.py:28 leaves SESSION_COOKIE_SECURE commented out,
    so the session cookie may travel over plain HTTP. Acceptable for local dev,
    must be enabled before any HTTPS deployment."""
    assert app.config.get('SESSION_COOKIE_SECURE') is not True


def test_session_lifetime_is_bounded(app):
    from datetime import timedelta
    lifetime = app.config['PERMANENT_SESSION_LIFETIME']
    assert lifetime in (3600, timedelta(seconds=3600))


# ==========================================================================
# Information leakage
# ==========================================================================

def test_login_error_does_not_reveal_whether_the_user_exists(client, make_user):
    """Both failure modes must produce the identical message."""
    make_user(username='realuser', password='pw123456')

    wrong_password = client.post('/login', data={'username': 'realuser',
                                                 'password': 'wrong'})
    unknown_user = client.post('/login', data={'username': 'ghost',
                                               'password': 'wrong'})

    assert b'Invalid username or password' in wrong_password.data
    assert b'Invalid username or password' in unknown_user.data


def test_password_hashes_never_appear_in_any_response(client, login, book, member):
    login('Admin')
    book(qty=1, isbn='LEAK-1')
    member(email='leak@example.com')

    for url in ('/dashboard', '/books', '/members', '/transactions', '/reports',
                '/reports/books/json', '/reports/members/json'):
        body = client.get(url).data
        assert b'pbkdf2' not in body
        assert b'scrypt' not in body
        assert b'password_hash' not in body


def test_404_page_does_not_leak_a_stack_trace(client, login):
    login('Librarian')
    response = client.get('/books/edit/99999')
    assert response.status_code in (404, 405)
    assert b'Traceback' not in response.data
