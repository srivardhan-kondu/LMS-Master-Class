# Selenium UI Suite

**64 browser tests — 63 passing, 1 xfailed (a documented defect), ~28s headless.**
Verified in both headed and headless Chrome 151.

Students: start with [STUDENT_GUIDE.md](STUDENT_GUIDE.md). This file covers design
and findings.

## Quick start

```bash
# terminal A, once — seeds admin/librarian/member + 6 books + 4 members
CONFIRM_SEED=yes SEED_ADMIN_PASSWORD=Admin@123 \
  SEED_LIBRARIAN_PASSWORD=Lib@123 SEED_MEMBER_PASSWORD=Mem@123 \
  ./venv/bin/python seed.py

# terminal B
SECRET_KEY=demo-secret ./venv/bin/python app.py

# terminal C
./venv/bin/python -m pytest selenium_tests/ --no-cov -v        # watch it
HEADLESS=1 ./venv/bin/python -m pytest selenium_tests/ --no-cov  # fast
```

Not collected by a plain `pytest` run — `testpaths = tests` keeps the 496 fast
in-process tests fast. If the app is not running the suite exits immediately with
instructions instead of producing 64 timeouts.

## Layout

| File | Tests | Purpose |
|---|---|---|
| `ui.py` | — | Browser primitives: driver, login, waits, modals, form filling |
| `conftest.py` | — | Fixtures: per-role browsers, unique data, screenshot-on-failure |
| `pages/` | — | Page Object Model — every locator lives here |
| `first_test.py` | 1 | Standalone teaching script, no pytest |
| `test_lms_ui.py` | 19 | Auth, books, circulation, client-side validation — raw locators |
| `test_members_ui.py` | 18 | Members CRUD, search, cross-page effects — page objects |
| `test_rbac_ui.py` | 14 | Permissions as rendered: which controls each role can see |
| `test_reports_ui.py` | 13 | Reports and dashboard, incl. the CSP defect |

Two styles on purpose: `test_lms_ui.py` shows the mechanics, `test_members_ui.py`
shows the pattern that survives a redesign.

## Findings

### DEFECT UI-2 — the reports page's JavaScript never runs (high)

[app.py:45-51](../app.py#L45-L51) sets `script-src 'self' cdnjs.cloudflare.com
cdn.jsdelivr.net` with **no `'unsafe-inline'`**, but
[reports.html](../templates/reports.html) drives the entire page from an inline
`<script>` plus `onclick="loadReport(...)"` handlers. Chrome blocks both.

Measured: `typeof loadReport` is `undefined`, `#reportTableBody` contains **zero
rows**, and the console logs CSP violations. **The report tables never load for
any user.** The JSON endpoints themselves are fine — which is exactly why all 496
server-side tests pass and cannot see this.

Fix by moving the script to `static/js/` and serving it from `'self'`, or by
adding a CSP nonce — not by weakening the policy. The same CSP also blocks the
sidebar-toggle script in `base.html` and the `onsubmit="return confirm(...)"`
delete confirmations.

Pinned by `test_reports_ui.py::test_report_table_loads_its_data` (strict `xfail`,
flips to a pass when fixed) with the evidence in
`test_report_table_is_empty_because_csp_blocks_the_script`.

### UI-1 — client and server disagree on the loan-duration limit (medium)

[transactions.html:174](../templates/transactions.html#L174) sets `max="90"`;
[transactions.py:94](../routes/transactions.py#L94) accepts up to **365**. A
client-side cap the API does not enforce, so anything posting directly can exceed
the documented rule. Pinned by
`test_loan_duration_field_caps_at_90_in_the_browser`. Confirm which the SRS means.

### OBS-1 — `/reports` has no role guard

Only the JSON endpoints call `_require_admin_or_librarian()`, so a Member can read
the aggregate financial figures. Documented by
`test_reports_page_itself_is_open_to_the_member_role`.

### UI-3 — synthetic input does not reach authenticated pages

See the constraint below. Whatever causes it may also affect assistive technology
and other automation tooling, so it is worth investigating independently of
testing.

## Three environment constraints baked into the fixtures

**1. Native keyboard and mouse input does not register on authenticated pages.**
Measured on Chrome 151 + ChromeDriver 151: on `/books`, `/members` and
`/transactions`, `.click()` correctly moves focus (`document.activeElement`
becomes the target input) but `.send_keys()` leaves the value an empty string,
and clicks on action buttons are silent no-ops — no exception, and a
capture-phase listener on `document` records **no events at all**. Reads and
`execute_script()` work normally, and the same `send_keys()` works on `/login`.
Unaffected by window size (1400x1000 and 1400x3000); identical headed and
headless. Firefox was unavailable to cross-check.

I could not pin the cause. A CSS `:hover` transform was the first hypothesis and
was **disproved** — the login button carries the same class and its click works.

So `fill()` sets values through the DOM with `input`/`change` events dispatched,
`submit_form()` calls `HTMLFormElement.submit()`, and `open_modal()` uses
Bootstrap's JS API after asserting the trigger's `data-bs-*` contract.
**What this suite therefore does not test:** real key handling, input masking,
live client-side validation, and the modal-opening gesture itself. It does test
DOM contracts, form wiring, server responses, redirects, flash messages,
role-gated rendering and multi-page flows in a real browser.

Worth retrying under Firefox/geckodriver or an older Chrome; if native input
works there, the workaround can be removed.

**2. Login is rate-limited to 10/minute per IP** ([auth.py:17](../routes/auth.py#L17)).
The suite spends **5** logins per full run — one per role via session-scoped
browsers, plus two auth tests that need a clean one. Two runs back-to-back sit
right at the cap, so wait ~60s between repeated full runs. Exceed it and
`do_login` fails with an explicit `RATE LIMITED` message rather than an
unexplained timeout. Session-scoped browsers also roughly halve the runtime.

**3. Tests write to the real `instance/library.db`.** Books and members created
by the suite persist. Every one uses a `uuid`-based ISBN/email, because the UNIQUE
constraints ([books.py:113](../routes/books.py#L113),
[members.py:95](../routes/members.py#L95)) mean a hardcoded value passes once and
then silently fails forever. Re-seed occasionally.

## Two bugs this suite found in itself

Both are the canonical UI-test traps, both now documented in the code:

- **Asserting straight after `click()`** reads the *previous* page, because
  `click()` does not wait for navigation. The first version failed on a login that
  had actually succeeded — a false negative blaming the app for a test bug.
- **Data-dependent assertions.** `assert isbn in page_source` after adding a book
  passed while the database was small, then failed once the catalogue exceeded one
  page of 10 and the new book moved to the last page. Only the *headed* run
  exposed it. The test now searches for the ISBN instead of assuming where it
  landed.
