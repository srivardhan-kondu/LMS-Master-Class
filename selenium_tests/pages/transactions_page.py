"""Page object for /transactions."""

from selenium.webdriver.common.by import By

from .base_page import BasePage


class TransactionsPage(BasePage):
    PATH = '/transactions'

    ISSUE_TRIGGER = "[data-bs-target='#issueBookModal']"
    ISSUE_MODAL_ID = 'issueBookModal'
    RETURN_FORM = "form[action*='return-book']"

    def issue_book(self, member_index=1, book_index=1, days=14):
        """Index 0 in both dropdowns is the '-- Choose --' placeholder
        (transactions.html:157, 166)."""
        modal = self.modal(self.ISSUE_TRIGGER, self.ISSUE_MODAL_ID)
        self.choose(modal, 'member_id', index=member_index)
        self.choose(modal, 'book_id', index=book_index)
        self.submit(self.set(modal, 'days_to_due', days))
        return self

    def return_first_loan(self):
        """The newest loan sorts first (ordered by issue_date desc)."""
        self.submit(self.driver.find_element(
            By.CSS_SELECTOR, f"{self.RETURN_FORM} button[type='submit']"))
        return self

    def open_issue_modal(self):
        return self.modal(self.ISSUE_TRIGGER, self.ISSUE_MODAL_ID)

    def member_options(self):
        return self.options(self.open_issue_modal(), 'member_id')

    def book_options(self):
        return self.options(self.open_issue_modal(), 'book_id')

    def loan_duration_attrs(self):
        modal = self.open_issue_modal()
        field = modal.find_element(By.CSS_SELECTOR, "[name='days_to_due']")
        return {'min': field.get_attribute('min'), 'max': field.get_attribute('max')}

    def can_issue(self):
        """transactions.html:11 gates the Issue Book button on Admin/Librarian."""
        return self.has(self.ISSUE_TRIGGER)

    def can_return(self):
        """transactions.html:89 gates the Return button on Admin/Librarian."""
        return self.has(self.RETURN_FORM)
