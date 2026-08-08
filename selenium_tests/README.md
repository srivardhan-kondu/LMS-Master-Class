# Selenium UI Suite

19 browser tests covering the journeys that only exist in a real browser.
Verified green in **both headed and headless** Chrome 151, twice in a row.

## Prerequisites

```bash
./venv/bin/pip install selenium pytest-html      # Selenium 4.6+ auto-manages chromedriver
```

**Terminal A — seed the database once** (creates the users these tests log in as):
```bash
CONFIRM_SEED=yes SEED_ADMIN_PASSWORD=Admin@123 \
  SEED_LIBRARIAN_PASSWORD=Lib@123 SEED_MEMBER_PASSWORD=Mem@123 \
  ./venv/bin/python seed.py
```

**Terminal B — run the app:**
```bash
SECRET_KEY=demo-secret ./venv/bin/python app.py       # http://127.0.0.1:5001
```

## Running

```bash
./venv/bin/python -m pytest selenium_tests/ --no-cov -v        # watch the browser
HEADLESS=1 ./venv/bin/python -m pytest selenium_tests/ --no-cov  # fast, ~12s
./venv/bin/python -m pytest selenium_tests/ --no-cov --html=report.html --self-contained-html
```

`--no-cov` because `pytest.ini` enables coverage globally, which is meaningless
for a suite that drives an out-of-process app. These tests are **not** collected
by a plain `pytest` run — `testpaths = tests` keeps the 496 fast tests fast.

If the app is not running, the suite exits immediately with instructions rather
than producing 19 timeouts.

## Coverage

| Area | Tests |
|---|---|
| Authentication | valid login, invalid credentials, protected-page redirect, logout kills session, Member role gets 403 on JSON reports |
| Books | add via modal, duplicate ISBN rejected, search filters, search with no matches |
| Circulation | full issue→return journey, only available books offered, only active members offered |
| Client-side validation | `days_to_due` min/max attributes, `quantity` min/type |
| Dashboard | all four metric tiles, sidebar navigation |

## Three environment constraints baked into `conftest.py`

**1. Native keyboard and mouse input does not register on authenticated pages.**
Measured on Chrome 151 + ChromeDriver 151: on `/books` and `/transactions`,
`.click()` correctly moves focus (`document.activeElement` becomes the target),
but `.send_keys()` leaves the value an empty string, and clicks on action
buttons are silent no-ops — no exception, and a capture-phase listener on
`document` records **no events at all**. Reads and `execute_script()` work
normally, and the same `send_keys()` works on `/login`. Unaffected by window
size (1400x1000 and 1400x3000) and identical headed and headless. Firefox was
unavailable to cross-check.

So `fill()` sets values through the DOM and dispatches `input`/`change` events,
and `submit_form()` calls `HTMLFormElement.submit()`. **What this suite therefore
does not test:** real key handling, and any JS-driven masking or live validation.
It does still test the DOM contract, form wiring, server responses, redirects,
flash messages and multi-page flows in a real browser.

Worth investigating separately — try an older Chrome, or geckodriver/Firefox. If
native input works there, the workaround can be removed.

**2. Login is rate-limited to 10/minute per IP** ([auth.py:17](../routes/auth.py#L17)).
The suite is built to spend only **3** logins per run (one shared session-scoped
browser plus two tests that genuinely need a fresh one), so consecutive runs are
safe. Exceed it and `do_login` fails with an explicit "RATE LIMITED" message
instead of an unexplained timeout. This is also why `browser` is session-scoped —
it halves the runtime as a bonus.

**3. Tests write to the real `instance/library.db`.** Books added by the suite
persist. Every book uses a `uuid`-based ISBN, because the UNIQUE constraint
([books.py:113](../routes/books.py#L113)) means a hardcoded ISBN passes once and
then silently fails forever. Re-seed occasionally to keep the data tidy.

## Findings

**UI-1 — client and server disagree on the loan-duration limit.**
[transactions.html:174](../templates/transactions.html#L174) sets `max="90"`;
[transactions.py:94](../routes/transactions.py#L94) accepts up to **365**. A
client-side cap that the API does not enforce, so anything posting directly can
exceed the documented rule. Pinned by
`test_loan_duration_field_caps_at_90_in_the_browser`. Confirm which value the SRS
intends.

**UI-2 — see constraint 1 above.** Whatever prevents synthetic input from
reaching authenticated pages may also affect assistive technology and other
automation tooling. Worth a look independently of testing.

## Two bugs this suite found in itself

Both are the classic UI-test traps, and both are now documented in the code:

- **Asserting straight after `click()`** reads the *previous* page, because
  `click()` does not wait for navigation. The first version failed on a login
  that had actually succeeded — a false negative blaming the app for a test bug.
  Always wait for an observable consequence (`url_contains`, a destination-only
  element) before asserting.
- **Data-dependent assertions.** `assert isbn in page_source` after adding a book
  passed while the database was small, then failed once the catalogue exceeded
  one page of 10 — the new book had moved to the last page. The test now searches
  for the ISBN instead of assuming where it landed.
