"""Unit tests for the late-fine rule: fine = round(late_days * 0.50, 2).

The rule is implemented THREE separate times in the codebase:
  * routes/transactions.py:47-49   pending fine shown in the list view
  * routes/transactions.py:162-164 fine persisted on return
  * routes/reports.py:50-57        outstanding fine aggregated in SQL

These tests pin the arithmetic. tests/test_integration_reports.py then proves
the three implementations agree on the same data — if they ever diverge, that
is a defect, not a broken test.
"""

import pytest
from datetime import date, timedelta

pytestmark = pytest.mark.unit

FINE_RATE = 0.50


def fine_for(due, today):
    """Reference implementation, mirroring routes/transactions.py:162-164."""
    if today > due:
        return round((today - due).days * FINE_RATE, 2)
    return 0.00


@pytest.mark.parametrize('days_late,expected', [
    (-5, 0.00),    # not due for five more days
    (-1, 0.00),    # due tomorrow
    (0,  0.00),    # due TODAY — boundary, still no fine
    (1,  0.50),    # first chargeable day
    (2,  1.00),
    (3,  1.50),
    (7,  3.50),
    (30, 15.00),
    (365, 182.50),
])
def test_fine_for_days_late(days_late, expected):
    today = date(2026, 6, 15)
    due = today - timedelta(days=days_late)
    assert fine_for(due, today) == expected


def test_no_fine_on_or_before_due_date():
    """The comparison is strict (`today > due`), so the due date itself is free."""
    due = date(2026, 6, 15)
    assert fine_for(due, due) == 0.00
    assert fine_for(due, due - timedelta(days=1)) == 0.00
    assert fine_for(due, due + timedelta(days=1)) == 0.50


def test_fine_is_never_negative():
    due = date(2026, 6, 15)
    for offset in range(-30, 0):
        assert fine_for(due, due + timedelta(days=offset)) == 0.00


def test_fine_increases_monotonically():
    due = date(2026, 1, 1)
    fines = [fine_for(due, due + timedelta(days=d)) for d in range(0, 60)]
    assert fines == sorted(fines)
    assert all(b - a in (0.0, 0.5) for a, b in zip(fines, fines[1:]))


@pytest.mark.parametrize('days_late', [1, 3, 7, 11, 99])
def test_fine_rounds_to_two_decimals(days_late):
    due = date(2026, 6, 15)
    value = fine_for(due, due + timedelta(days=days_late))
    assert value == round(value, 2)
    assert f'{value:.2f}'.split('.')[1] in ('00', '50')


def test_fine_crosses_month_and_year_boundaries():
    """Date arithmetic must not break over month ends or a leap year."""
    assert fine_for(date(2026, 1, 30), date(2026, 2, 2)) == 1.50    # 3 days
    assert fine_for(date(2024, 2, 27), date(2024, 3, 1)) == 1.50    # leap year
    assert fine_for(date(2025, 12, 30), date(2026, 1, 2)) == 1.50   # new year
