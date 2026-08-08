# Running the Selenium UI Tests — Student Guide

You will run **64 automated browser tests** against the Library Management
System. Selenium opens a real Chrome window, logs in, fills forms and clicks
through the app while asserting that it behaves correctly.

You need **three terminals**. Keep all three open.

---

## 0. Check your Python version first

```bash
python3 --version        # macOS / Linux
python --version         # Windows
```

**You need Python 3.10 or newer.** The application uses `str | None` type
annotations, which do not exist before 3.10 — on 3.9 you will get
`TypeError: unsupported operand type(s) for |`. macOS ships 3.9 as the built-in
`python3`, so check before assuming.

You also need **Google Chrome** installed. You do *not* need to download
ChromeDriver — Selenium 4.6+ fetches the right one automatically.

---

## 1. Get the code and install (once)

### macOS / Linux
```bash
git clone https://github.com/srivardhan-kondu/LMS-Master-Class.git
cd LMS-Master-Class
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/pip install -r requirements-dev.txt
```

### Windows (PowerShell)
```powershell
git clone https://github.com/srivardhan-kondu/LMS-Master-Class.git
cd LMS-Master-Class
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
.\venv\Scripts\pip install -r requirements-dev.txt
```

`requirements-dev.txt` installs Selenium too. You do **not** need to download
ChromeDriver — Selenium fetches the matching one automatically.

From here on, wherever this guide says `./venv/bin/python`, Windows users type
`.\venv\Scripts\python` instead.

> The repository does not include `venv/` or the database — both are
> machine-specific. You build them in steps 1 and 2.

---

## 2. Terminal A — create the test data (once)

The tests log in as specific users, so the database must be seeded with them.

### macOS / Linux
```bash
CONFIRM_SEED=yes SEED_ADMIN_PASSWORD=Admin@123 \
  SEED_LIBRARIAN_PASSWORD=Lib@123 SEED_MEMBER_PASSWORD=Mem@123 \
  ./venv/bin/python seed.py
```

### Windows (PowerShell)
```powershell
$env:CONFIRM_SEED="yes"; $env:SEED_ADMIN_PASSWORD="Admin@123"
$env:SEED_LIBRARIAN_PASSWORD="Lib@123"; $env:SEED_MEMBER_PASSWORD="Mem@123"
.\venv\Scripts\python seed.py
```

You should see `Database successfully seeded!`. This creates three users —
`admin`, `librarian`, `member` — plus 6 books and 4 members.

> ⚠️ This **erases** the database. Only run it when you want a clean slate.

---

## 3. Terminal B — start the application

### macOS / Linux
```bash
SECRET_KEY=demo-secret ./venv/bin/python app.py
```

### Windows (PowerShell)
```powershell
$env:SECRET_KEY="demo-secret"; .\venv\Scripts\python app.py
```

Leave this running. Open <http://127.0.0.1:5001> in your browser and log in as
`librarian` / `Lib@123` to confirm it works. **The tests cannot pass unless this
terminal is running.**

---

## 4. Terminal C — run the tests

**Watch the browser drive itself** (do this first — it is the point):
```bash
./venv/bin/python -m pytest selenium_tests/ --no-cov -v
```

**Run fast, no visible window** (~28 seconds):
```bash
HEADLESS=1 ./venv/bin/python -m pytest selenium_tests/ --no-cov
```
Windows PowerShell: `$env:HEADLESS="1"` first, then the command without the prefix.

**One file, or one test:**
```bash
./venv/bin/python -m pytest selenium_tests/test_members_ui.py --no-cov -v
./venv/bin/python -m pytest selenium_tests/test_members_ui.py::test_add_member --no-cov -v
```

**An HTML report to hand in:**
```bash
HEADLESS=1 ./venv/bin/python -m pytest selenium_tests/ --no-cov \
  --html=report.html --self-contained-html
```

### What a good run looks like
```
63 passed, 1 xfailed in 28.39s
```
`xfailed` is **not** a failure. It is a test that documents a known defect
(see UI-2 in README.md) and is expected to fail until the bug is fixed.

`--no-cov` is needed because `pytest.ini` switches coverage on globally, which
is meaningless here — the app runs in a separate process.

---

## 5. When something goes wrong

| What you see | What it means | Fix |
|---|---|---|
| `The app is not reachable at http://127.0.0.1:5001` | Terminal B is not running | Start the app (step 3) |
| `pytest: error: unrecognized arguments: --cov` | `pytest-cov` missing | `./venv/bin/pip install pytest-cov` |
| `RATE LIMITED (HTTP 429)` | You ran the suite twice inside a minute. The app allows 10 logins/min per IP and the suite spends 5 | Wait 60 seconds, run again |
| `TypeError: unsupported operand type(s) for \|` | Python 3.9 or older | Use Python 3.10+ (step 0) |
| `SessionNotCreatedException` / driver version mismatch | Chrome updated recently | Update Chrome, then `pip install -U selenium` |
| `Invalid username or password` | Database not seeded, or seeded with different passwords | Re-run step 2 |
| `A book with ISBN ... already exists` | Leftover data from earlier runs | Re-run step 2 to reset |
| VS Code says `Cannot find module 'selenium'` | Editor is using the wrong interpreter | Command Palette → *Python: Select Interpreter* → `./venv/bin/python`. Editor-only; tests still run |
| A test failed and you want to see why | | Look in `selenium_tests/screenshots/` — every failure is photographed automatically |

---

## 6. How the suite is built

```
selenium_tests/
├── STUDENT_GUIDE.md          ← you are here
├── README.md                 ← findings and design notes
├── ui.py                     ← low-level browser primitives
├── conftest.py               ← fixtures (browsers, test data, screenshots)
├── first_test.py             ← the simplest possible script, run it standalone
├── pages/                    ← Page Object Model: every locator lives here
│   ├── base_page.py
│   ├── books_page.py
│   ├── members_page.py
│   ├── transactions_page.py
│   └── reports_page.py
├── test_lms_ui.py            ← 19 tests, raw locators (learn the mechanics)
├── test_members_ui.py        ← 18 tests, page objects (learn the pattern)
├── test_rbac_ui.py           ← 14 tests, permissions as the user sees them
└── test_reports_ui.py        ← 13 tests, incl. the CSP defect
```

Run the standalone script on its own to see the bare mechanics with no pytest:
```bash
./venv/bin/python selenium_tests/first_test.py
```

Read `test_lms_ui.py` first — raw locators, easy to follow. Then read
`test_members_ui.py` and notice that no locator appears in the test at all. That
is the Page Object Model: when the UI changes you edit one file in `pages/`
instead of every test.

---

## 7. Exercises

1. **Break a locator on purpose.** In `pages/books_page.py`, change
   `ADD_TRIGGER` to `"[data-bs-target='#wrongModal']"`. Run the books tests.
   Read the error, then look at the screenshot. Put it back.
2. **Remove a wait.** In `ui.py`, delete the `WebDriverWait` from `do_login` and
   assert immediately. Watch a *passing* login report as a failure — this is the
   single most common bug in UI test suites, and it blames the app for a bug in
   the test.
3. **Add a test.** Write one that searches books by author and asserts only that
   author's titles appear. Use `BooksPage`, add no new locators to the test.
4. **Find the defect yourself.** Open <http://127.0.0.1:5001/reports> in Chrome,
   press F12, and look at the Console tab. Explain in one sentence why the report
   table is empty, then read UI-2 in `README.md` to check your answer.
5. **Explain the trade-off.** Read the long comment on `fill()` in `ui.py`. In
   your own words: what does this suite *not* test, and why?

---

## 8. What to hand in

- The output of the full run (or `report.html`)
- Your answer to exercise 4 — why the reports table is empty
- Your new test from exercise 3, passing
- One paragraph: name a bug this UI suite could catch that the 496 tests in
  `tests/` could not, and explain why.
