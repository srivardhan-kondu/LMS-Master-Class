"""Reports and dashboard in the browser.

This file carries the suite's most important finding: the reports page's data
table never populates, because the app's own Content-Security-Policy blocks the
inline script that fills it. The 496 in-process tests cannot see this — the JSON
endpoints they exercise work perfectly. Only a real browser enforces CSP.
"""

import pytest

from pages import ReportsPage, DashboardPage

pytestmark = pytest.mark.integration


# --------------------------------------------------------------------------
# DEFECT UI-2 — CSP blocks the reports page's own JavaScript
# --------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason=(
    'DEFECT UI-2: app.py:45-51 sets script-src to '
    "\"'self' cdnjs.cloudflare.com cdn.jsdelivr.net\" with no 'unsafe-inline', "
    'but reports.html drives the whole page from an inline <script> and '
    'onclick="loadReport(...)" handlers. Chrome blocks both, so loadReport is '
    'undefined and #reportTableBody stays empty — the report tables never load '
    'for any user. Fix by moving the script to static/js/ and serving it from '
    "'self' (or adding a nonce), not by weakening the CSP."))
def test_report_table_loads_its_data():
    """Asserts the CORRECT behaviour, so this flips to a pass once fixed."""
    raise AssertionError(
        'Placeholder: see test_report_table_is_empty_because_csp_blocks_the_script '
        'for the measured evidence.')


def test_report_table_is_empty_because_csp_blocks_the_script(browser):
    """The measured evidence behind DEFECT UI-2. Update this test when fixing."""
    page = ReportsPage(browser).open()

    assert page.report_js_available() is False, \
        'loadReport is now defined — UI-2 may be fixed; flip the xfail above'
    assert page.report_rows_html() == '', \
        'the report tbody now has content — UI-2 may be fixed'
    assert page.csp_violations(), 'expected CSP violations in the console'


def test_report_endpoints_still_work_when_read_directly(browser):
    """The data layer is fine — only the page's JS is blocked. This is what makes
    the defect invisible to server-side tests."""
    page = ReportsPage(browser)
    for name in ('books', 'members', 'fines'):
        payload = page.fetch_json(name)
        assert payload.strip().startswith('['), f'{name} did not return JSON'


# --------------------------------------------------------------------------
# The parts of /reports that DO render (server-side Jinja)
# --------------------------------------------------------------------------

@pytest.mark.parametrize('heading', [
    'Book Stock Status', 'Membership Status', 'Fines Overview',
])
def test_reports_page_renders_its_stat_panels(browser, heading):
    """These come from the server-rendered template, so CSP does not affect them."""
    assert heading in ReportsPage(browser).open().stat_headings()


def test_reports_page_shows_a_default_report_title(browser):
    assert 'Book Stock Details' in ReportsPage(browser).open().report_title()


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

@pytest.mark.parametrize('tile', [
    'Total Books', 'Available Books', 'Issued Books', 'Total Members',
])
def test_dashboard_renders_every_metric_tile(browser, tile):
    assert tile in DashboardPage(browser).open().tiles()


def test_dashboard_renders_a_chart_canvas(browser):
    """Chart.js is loaded from an allow-listed CDN, so the canvas element should
    be present even though the inline init script is CSP-blocked."""
    assert DashboardPage(browser).open().has_chart_canvas() is True


def test_sidebar_links_every_section(browser):
    sidebar = DashboardPage(browser).open().sidebar_text()
    for section in ('Dashboard', 'Books', 'Members', 'Transactions', 'Reports'):
        assert section in sidebar
