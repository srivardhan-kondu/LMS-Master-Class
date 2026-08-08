"""Unit tests for the pure validation helpers.

Targets:
  routes/books.py::_validate_str, _validate_int
  routes/members.py::_validate_email, _PHONE_RE
No database and no HTTP client is involved.
"""

import pytest

from routes.books import _validate_str, _validate_int
from routes.members import _validate_email, _PHONE_RE, _ALLOWED_STATUSES, \
    _ALLOWED_MEMBERSHIP_TYPES

pytestmark = pytest.mark.unit


# --------------------------------------------------------------------------
# _validate_str
# --------------------------------------------------------------------------

@pytest.mark.parametrize('raw,expected', [
    ('Python',        'Python'),
    ('  Python  ',    'Python'),      # strips surrounding whitespace
    ('\tPython\n',    'Python'),
    ('a',             'a'),
])
def test_validate_str_accepts_and_strips(raw, expected):
    value, error = _validate_str(raw, 'Title', 200)
    assert value == expected
    assert error is None


@pytest.mark.parametrize('raw', ['', '   ', '\t\n', None])
def test_validate_str_rejects_empty(raw):
    value, error = _validate_str(raw, 'Title', 200)
    assert value is None
    assert error == 'Title is required.'


def test_validate_str_error_message_names_the_field():
    _, error = _validate_str('', 'Author', 150)
    assert error.startswith('Author')


def test_validate_str_rejects_overlong_input():
    value, error = _validate_str('x' * 201, 'Title', 200)
    assert value is None
    assert '200 characters' in error


def test_validate_str_measures_length_after_stripping():
    """200 real characters padded with spaces is still valid."""
    value, error = _validate_str('   ' + 'x' * 200 + '   ', 'Title', 200)
    assert error is None
    assert len(value) == 200


# --------------------------------------------------------------------------
# _validate_int
# --------------------------------------------------------------------------

@pytest.mark.parametrize('raw,expected', [
    ('1', 1), ('5', 5), ('10000', 10000),
    (7, 7),                       # already an int
    ('  42  ', 42),               # int() tolerates surrounding whitespace
])
def test_validate_int_accepts(raw, expected):
    value, error = _validate_int(raw, 'Quantity')
    assert value == expected
    assert error is None


@pytest.mark.parametrize('raw', ['abc', '', None, '1.5', '5e3', '0x10', '12,000', ' '])
def test_validate_int_rejects_non_integers(raw):
    value, error = _validate_int(raw, 'Quantity')
    assert value is None
    assert 'valid integer' in error


@pytest.mark.parametrize('raw,parsed', [
    ('١٢٣٤', 1234),        # Arabic-Indic digits
    ('٥',    5),
    ('１２３', 123),         # full-width digits
])
def test_validate_int_accepts_unicode_digits(raw, parsed):
    """OBSERVED BEHAVIOUR: Python's int() parses non-ASCII decimal digits, so
    these reach the range check rather than being rejected as malformed.
    In range they are accepted outright — worth flagging to the product owner
    if ASCII-only input is a requirement."""
    value, error = _validate_int(raw, 'Quantity')
    if 1 <= parsed <= 10000:
        assert (value, error) == (parsed, None)
    else:
        assert value is None and 'between' in error


@pytest.mark.parametrize('raw', ['0', '-1', '-999', '10001', '999999'])
def test_validate_int_rejects_out_of_range(raw):
    value, error = _validate_int(raw, 'Quantity')
    assert value is None
    assert 'between 1 and 10000' in error


def test_validate_int_honours_custom_bounds():
    assert _validate_int('365', 'Days', 1, 365) == (365, None)
    value, error = _validate_int('366', 'Days', 1, 365)
    assert value is None and 'between 1 and 365' in error


# --------------------------------------------------------------------------
# _validate_email
# --------------------------------------------------------------------------

@pytest.mark.parametrize('raw,expected', [
    ('user@example.com',       'user@example.com'),
    ('  USER@EXAMPLE.COM  ',   'user@example.com'),   # trimmed and lowercased
    ('first.last@sub.domain.co.uk', 'first.last@sub.domain.co.uk'),
    ('user+tag@example.com',   'user+tag@example.com'),
    ('user_name%x@example.io', 'user_name%x@example.io'),
    ('a@b.io',                 'a@b.io'),
])
def test_validate_email_accepts(raw, expected):
    value, error = _validate_email(raw)
    assert value == expected
    assert error is None


@pytest.mark.parametrize('raw', [
    '', '   ', None,
    'plainaddress',
    '@example.com',
    'user@',
    'user@@example.com',
    'user@example',          # no TLD
    'user@example.c',        # 1-char TLD, regex demands 2+
    'user name@example.com', # embedded space
    'user@exam ple.com',
])
def test_validate_email_rejects(raw):
    value, error = _validate_email(raw)
    assert value is None
    assert error is not None


def test_validate_email_rejects_overlong_before_pattern_check():
    """Length is checked first, so a 101-char valid address is a length error."""
    long_but_wellformed = 'a' * 92 + '@test.com'   # 101 chars
    value, error = _validate_email(long_but_wellformed)
    assert value is None
    assert 'at most 100 characters' in error


# --------------------------------------------------------------------------
# Phone pattern and allow-lists
# --------------------------------------------------------------------------

@pytest.mark.parametrize('phone', [
    '9876543',            # 7 chars, minimum
    '9876543210',
    '+91 98765 43210',
    '(044) 2345-6789',
    '1' * 20,             # 20 chars, maximum
])
def test_phone_pattern_accepts(phone):
    assert _PHONE_RE.match(phone) is not None


@pytest.mark.parametrize('phone', [
    '123456',             # 6 chars, one below minimum
    '1' * 21,             # 21 chars, one above maximum
    'abc-defg',           # letters
    '98765.43210',        # dot not in the allowed set
    'x' * 10,
])
def test_phone_pattern_rejects(phone):
    assert _PHONE_RE.match(phone) is None


def test_allow_lists_are_exactly_as_specified():
    assert _ALLOWED_STATUSES == {'Active', 'Inactive'}
    assert _ALLOWED_MEMBERSHIP_TYPES == {'Regular', 'Premium'}
