"""Shared behaviour for every page object."""

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from ui import (BASE_URL, TIMEOUT, fill, submit_form, open_modal, select_option,
                option_texts, wait_for_flash, wait_for_flash_containing)


class BasePage:
    PATH = '/'

    TABLE = (By.CSS_SELECTOR, 'table')
    SIDEBAR = (By.ID, 'sidebar')
    ALERT = (By.CSS_SELECTOR, '.alert')

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, TIMEOUT)

    # -- navigation ------------------------------------------------------

    @property
    def url(self):
        return f'{BASE_URL}{self.PATH}'

    def open(self):
        self.driver.get(self.url)
        return self

    # -- reading ---------------------------------------------------------

    def table_text(self):
        return self.driver.find_element(*self.TABLE).text

    def sidebar_text(self):
        return self.driver.find_element(*self.SIDEBAR).text

    def has(self, css):
        return len(self.driver.find_elements(By.CSS_SELECTOR, css)) > 0

    def flash(self):
        return wait_for_flash(self.driver)

    def flash_containing(self, needle):
        return wait_for_flash_containing(self.driver, needle)

    # -- interaction -----------------------------------------------------

    def set(self, scope, field, value):
        return fill(self.driver, scope, field, value)

    def choose(self, scope, field, visible_text=None, index=None):
        return select_option(scope, field, visible_text, index)

    def options(self, scope, field):
        return option_texts(scope, field)

    def submit(self, element):
        submit_form(self.driver, element)

    def modal(self, trigger_css, modal_id):
        return open_modal(self.driver, trigger_css, modal_id)

    def search(self, term):
        """Fill the page's search box and submit, waiting for the query to land."""
        self.submit(self.set(self.driver, 'search', term))
        self.wait.until(EC.url_contains('search='))
        return self

    def submit_row_action(self, row_text, action):
        """Submit the form for `action` (e.g. 'delete') inside the row matching
        `row_text`.

        NOTE: templates put `onsubmit="return confirm(...)"` on the delete forms.
        A programmatic form.submit() does not fire onsubmit, so no JS alert
        appears and no driver.switch_to.alert handling is needed. (The CSP also
        blocks inline handlers, so the confirm never runs in a browser either.)
        """
        button = self.driver.find_element(
            By.XPATH,
            f"//tr[contains(., '{row_text}')]"
            f"//form[contains(@action, '{action}')]//button")
        self.submit(button)
        return self
