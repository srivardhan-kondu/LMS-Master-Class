# LMS Test Suite

496 tests covering the Library Management System: unit, boundary value analysis,
integration, security and property-based testing.

## Running

```bash
./venv/bin/python -m pytest                       # everything, with coverage
./venv/bin/python -m pytest -m unit               # pure functions, no DB (~2s)
./venv/bin/python -m pytest -m boundary           # boundary value analysis
./venv/bin/python -m pytest -m integration        # full request + DB cycle
./venv/bin/python -m pytest -m security           # RBAC, CSRF, XSS, SQLi, headers
./venv/bin/python -m pytest -m property           # Hypothesis invariants
./venv/bin/python -m pytest -m "not integration"  # fast inner loop
open htmlcov/index.html                           # coverage report
```

Config lives in `pytest.ini` and `.coveragerc` at the project root.

> **VS Code**: if the editor flags `Cannot find module 'pytest'`, select the venv
> interpreter — Command Palette → *Python: Select Interpreter* → `./venv/bin/python`.
> It is an editor-only warning; the tests themselves run fine.

## Current status

| Metric | Value |
|---|---|
| Tests | 495 passed, 1 xfailed |
| Runtime | ~41s (unit+boundary alone: ~14s) |
| Line/branch coverage | **99%** |
| `routes/*`, `models.py` | **100%** |

Uncovered by design: `config.py:10-15` (the dev-only SECRET_KEY warning, which
`config.py:11` explicitly disables under pytest) and `app.py:36`.

## Layout

| File | Tests | What it covers |
|---|---|---|
| `conftest.py` | — | Fixtures: app, client, login, book, member, issued, returned, captured |
| `test_unit_models.py` | 25 | Password hashing, defaults, UNIQUE/NOT NULL, CHECK, cascades |
| `test_unit_validators.py` | 62 | `_validate_str`, `_validate_int`, `_validate_email`, `_PHONE_RE` |
| `test_unit_fine_calc.py` | 18 | The `days_late × 0.50` rule, rounding, month/year/leap-day arithmetic |
| `test_unit_security_helpers.py` | 22 | `_is_safe_url`, sliding-window rate limiter, IP-eviction cap |
| `test_boundary.py` | 121 | B1–B15 — every numeric and length limit in the system |
| `test_integration_books.py` | 29 | CRUD, search/filter, quantity-delta on edit, delete guards |
| `test_integration_members.py` | 45 | CRUD, email normalisation, allow-lists, delete guards |
| `test_integration_transactions.py` | 27 | Issue, return, stock conservation, race-condition guard |
| `test_integration_reports.py` | 21 | Aggregates, JSON APIs, dashboard, fine-rule consistency |
| `test_security_rbac.py` | 70 | Role matrix across every endpoint + anonymous access |
| `test_security_misc.py` | 43 | CSRF, SQLi, XSS, open redirect, headers, cookies, leakage |
| `test_property_hypothesis.py` | 16 | Invariants over generated inputs, incl. stateful stock model |

## Boundary matrix (`test_boundary.py`)

| ID | Field | Source | Invalid | Valid | Invalid |
|---|---|---|---|---|---|
| B1 | `days_to_due` | `transactions.py:94` | 0, −1 | 1 … 365 | 366 |
| B2 | Book quantity | `books.py:20` | 0, −1 | 1 … 10000 | 10001 |
| B3–B6 | Title / Author / ISBN / Category | `books.py:88-97` | blank | 1 … 200/150/50/100 | +1 |
| B7 | Member name | `members.py:68` | blank | 1 … 150 | 151 |
| B8 | Email length | `members.py:20` | — | ≤ 100 | 101 |
| B9 | Phone pattern | `members.py:11` | 6 chars | 7 … 20 | 21 |
| B10 | Username length | `auth.py:82` | blank | 1 … 80 | 81 |
| **B11** | **Fine trigger** | `transactions.py:162` | — | due → £0.00 | due+1 → £0.50 |
| B12 | `available_quantity` | `models.py:35` | never < 0 | 0 … quantity | — |
| B13 | Pagination `page` | `books.py:58` | 0, −5, `abc` → 1 | 1 … last | last+1 → empty, not 404 |
| B14 | Login rate limit | `auth.py:17` | — | attempts 1–10 → 200 | 11 → **429** |
| B15 | Optional field truncation | `books.py:104` | — | ≤ 150/50/500 | silently cut, no error |

B11 is the highest-value boundary: the comparison is strict (`today > due_date`),
so the due date itself is free and charging starts the following day.

## Defects and observations

**DEFECT LMS-001 — duplicate ISBN on edit causes an unhandled 500** *(confirmed)*
`routes/books.py:138-188` never checks ISBN uniqueness, though the add path does
(`books.py:113`). Editing a book to an ISBN another book already holds bypasses
validation and dies on the database UNIQUE constraint.
Test: `test_integration_books.py::test_edit_book_should_reject_duplicate_isbn`
(strict `xfail` — it asserts the *correct* behaviour and will flip to a pass the
moment the bug is fixed, so it doubles as the regression test).

**OBS-1 — `/reports` has no role guard.** The three JSON endpoints call
`_require_admin_or_librarian()`, but the HTML report page does not, so aggregate
financial figures are visible to the `Member` role.
Test: `test_security_rbac.py::test_reports_page_is_open_to_any_authenticated_user`

**OBS-2 — fine rule implemented three times.** `transactions.py:47-49`,
`transactions.py:162-164` and `reports.py:50-57` each recompute it independently.
They agree today; `test_integration_reports.py::test_all_three_fine_implementations_agree`
will fail the moment one is changed without the others.

**OBS-3 — `SESSION_COOKIE_SECURE` is commented out** (`config.py:28`). Fine for
local HTTP development, must be enabled before any HTTPS deployment.
Test: `test_security_misc.py::test_secure_flag_is_currently_off`

**OBS-4 — `int()` accepts non-ASCII digits.** `'١٢٣٤'` parses to 1234 and is
accepted as a quantity. Harmless given the range check, but worth confirming
against the requirement if ASCII-only input was intended.
Test: `test_unit_validators.py::test_validate_int_accepts_unicode_digits`

**OBS-5 — no per-member borrowing cap.** One member can hold unlimited titles;
`test_integration_transactions.py::test_same_member_may_borrow_several_titles`
documents the current behaviour. Confirm against the SRS.

## Environment notes

`conftest.py` handles three things that otherwise silently break the suite:

1. **`SECRET_KEY`** — `config.py:11` deliberately leaves it `None` when pytest is
   imported, which breaks sessions, flash and Flask-Login. It is exported before
   the app import.
2. **`DATABASE_URL`** — Flask-SQLAlchemy 3.x builds the engine inside
   `init_app()`, so the in-memory URL must be set *before* `from app import
   create_app`. Setting it afterwards silently hits `instance/library.db`.
3. **Rate-limiter globals** — `routes/auth.py` keeps login attempts in module
   state that leaks across tests; an autouse fixture clears it.

Each test gets a fresh in-memory SQLite database. The production
`instance/library.db` is never touched.
