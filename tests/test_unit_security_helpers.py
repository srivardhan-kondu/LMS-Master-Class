"""Unit tests for the security helpers in routes/auth.py.

Covers the open-redirect guard (_is_safe_url) and the sliding-window rate
limiter (_is_rate_limited / _record_attempt / _cleanup_old_attempts).
"""

import time
import pytest

from routes import auth
from routes.auth import _is_safe_url, _is_rate_limited, _record_attempt

pytestmark = [pytest.mark.unit, pytest.mark.security]


# --------------------------------------------------------------------------
# _is_safe_url — open redirect guard (routes/auth.py:59-63)
# --------------------------------------------------------------------------

@pytest.mark.parametrize('target', [
    '/dashboard',
    '/books',
    '/books?page=2&search=python',
    'books',
    'http://localhost/dashboard',
    '/members#section',
])
def test_is_safe_url_accepts_same_host_targets(app, target):
    with app.test_request_context('/login', base_url='http://localhost'):
        assert _is_safe_url(target) is True


@pytest.mark.parametrize('target', [
    'http://evil.com',
    'https://evil.com/steal',
    '//evil.com',                     # protocol-relative
    'http://localhost.evil.com/',     # prefix confusion
    'http://evil.com/localhost',
    'javascript:alert(1)',
    'ftp://localhost/file',
    'mailto:attacker@evil.com',
])
def test_is_safe_url_rejects_offsite_targets(app, target):
    with app.test_request_context('/login', base_url='http://localhost'):
        assert _is_safe_url(target) is False


# --------------------------------------------------------------------------
# Rate limiter (routes/auth.py:42-56)
# --------------------------------------------------------------------------

def test_rate_limiter_allows_below_threshold():
    ip = '10.0.0.1'
    for _ in range(auth._MAX_ATTEMPTS - 1):
        assert _is_rate_limited(ip) is False
        _record_attempt(ip)
    assert _is_rate_limited(ip) is False       # 9 recorded, still allowed


def test_rate_limiter_blocks_at_threshold():
    ip = '10.0.0.2'
    for _ in range(auth._MAX_ATTEMPTS):
        _record_attempt(ip)
    assert _is_rate_limited(ip) is True


def test_rate_limiter_isolates_ips():
    _record_attempt('10.0.0.3')
    for _ in range(auth._MAX_ATTEMPTS):
        _record_attempt('10.0.0.4')
    assert _is_rate_limited('10.0.0.3') is False
    assert _is_rate_limited('10.0.0.4') is True


def test_rate_limiter_window_slides():
    """Attempts older than the 60s window are discarded, unblocking the IP."""
    ip = '10.0.0.5'
    stale = time.time() - (auth._WINDOW_SECONDS + 5)
    auth._login_attempts[ip] = [stale] * auth._MAX_ATTEMPTS
    assert _is_rate_limited(ip) is False
    assert auth._login_attempts[ip] == []      # stale entries pruned in place


def test_rate_limiter_prunes_only_expired_entries():
    ip = '10.0.0.6'
    now = time.time()
    auth._login_attempts[ip] = [now - 120, now - 90, now - 5, now - 1]
    _is_rate_limited(ip)
    assert len(auth._login_attempts[ip]) == 2   # the two recent ones survive


def test_cleanup_evicts_stale_ips():
    """_cleanup_old_attempts drops IPs with no activity in the last hour."""
    auth._last_cleanup = 0.0
    auth._login_attempts['10.0.0.7'] = [time.time() - 7200]   # 2h old
    auth._login_attempts['10.0.0.8'] = [time.time()]
    auth._cleanup_old_attempts()
    assert '10.0.0.7' not in auth._login_attempts
    assert '10.0.0.8' in auth._login_attempts


def test_cleanup_caps_total_tracked_ips():
    """Beyond _MAX_TRACKED_IPS the oldest-activity IPs are evicted, so a flood of
    distinct source addresses cannot grow the dict without bound (auth.py:36-39)."""
    now = time.time()
    auth._login_attempts.clear()
    for i in range(auth._MAX_TRACKED_IPS + 500):
        auth._login_attempts[f'10.1.{i // 256}.{i % 256}'] = [now - (i % 100)]

    auth._last_cleanup = 0.0
    auth._cleanup_old_attempts()

    assert len(auth._login_attempts) <= auth._MAX_TRACKED_IPS


def test_cleanup_is_throttled():
    """A second cleanup inside the interval is a no-op."""
    auth._last_cleanup = 0.0
    auth._cleanup_old_attempts()
    first = auth._last_cleanup
    auth._login_attempts['10.0.0.9'] = [time.time() - 7200]
    auth._cleanup_old_attempts()
    assert auth._last_cleanup == first
    assert '10.0.0.9' in auth._login_attempts   # not yet evicted
