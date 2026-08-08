"""Page objects for /reports and /dashboard."""

from selenium.webdriver.common.by import By

from ui import BASE_URL, console_errors
from .base_page import BasePage


class ReportsPage(BasePage):
    PATH = '/reports'

    REPORT_TABLE_BODY = (By.ID, 'reportTableBody')
    REPORT_TITLE = (By.ID, 'reportTitle')
    STAT_HEADINGS = (By.CSS_SELECTOR, 'h6.text-uppercase')

    def stat_headings(self):
        """Rendered text. NOTE: `text-uppercase` means Selenium returns these
        UPPERCASED, so callers should compare case-insensitively."""
        return [h.text for h in self.driver.find_elements(*self.STAT_HEADINGS)]

    def has_stat_heading(self, heading):
        return any(heading.casefold() == h.casefold() for h in self.stat_headings())

    def report_title(self):
        return self.driver.find_element(*self.REPORT_TITLE).text

    def report_rows_html(self):
        """Raw innerHTML of the tbody the page's JS is supposed to populate."""
        return self.driver.find_element(*self.REPORT_TABLE_BODY) \
                          .get_attribute('innerHTML').strip()

    def report_row_count(self):
        """Number of DATA ROWS in the report tbody.

        Not a string comparison on innerHTML: the template ships placeholder
        whitespace/markup in there, so the tbody is never literally ''.
        """
        body = self.driver.find_element(*self.REPORT_TABLE_BODY)
        return len(body.find_elements(By.TAG_NAME, 'tr'))

    def report_js_available(self):
        """Whether the inline <script> that drives this page actually ran."""
        return self.driver.execute_script("return typeof loadReport") != 'undefined'

    def csp_violations(self):
        return console_errors(self.driver, 'Content Security Policy')

    def fetch_json(self, name):
        """Read a report endpoint directly, bypassing the page's broken JS."""
        self.driver.get(f'{BASE_URL}/reports/{name}/json')
        return self.driver.find_element(By.TAG_NAME, 'pre').text


class DashboardPage(BasePage):
    PATH = '/dashboard'

    TILE_HEADINGS = (By.CSS_SELECTOR, 'h6.text-uppercase')
    CHART = (By.TAG_NAME, 'canvas')

    def tiles(self):
        """Rendered text — uppercased by `text-uppercase` in the template."""
        return [h.text for h in self.driver.find_elements(*self.TILE_HEADINGS)]

    def has_tile(self, tile):
        return any(tile.casefold() == t.casefold() for t in self.tiles())

    def has_chart_canvas(self):
        return len(self.driver.find_elements(*self.CHART)) > 0
