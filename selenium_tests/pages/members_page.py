"""Page object for /members."""

from selenium.webdriver.common.by import By

from .base_page import BasePage


class MembersPage(BasePage):
    PATH = '/members'

    ADD_TRIGGER = "[data-bs-target='#addMemberModal']"
    ADD_MODAL_ID = 'addMemberModal'
    DELETE_FORM = "form[action*='members/delete']"
    EDIT_TRIGGER = "[data-bs-target^='#editMemberModal']"

    def add_member(self, name, email, phone='9876543210',
                   address='221B Baker Street', membership_type='Regular'):
        modal = self.modal(self.ADD_TRIGGER, self.ADD_MODAL_ID)
        self.set(modal, 'name', name)
        self.set(modal, 'phone', phone)
        self.set(modal, 'address', address)          # a <textarea>
        self.choose(modal, 'membership_type', visible_text=membership_type)
        self.submit(self.set(modal, 'email', email))
        return self

    def edit_member(self, row_text, **fields):
        """Open the edit modal for the row containing `row_text`."""
        trigger = self.driver.find_element(
            By.XPATH,
            f"//tr[contains(., '{row_text}')]"
            f"//button[starts-with(@data-bs-target, '#editMemberModal')]")
        modal_id = trigger.get_attribute('data-bs-target').lstrip('#')
        modal = self.modal(f"[data-bs-target='#{modal_id}']", modal_id)

        last = None
        for field, value in fields.items():
            if field in ('membership_type', 'status'):
                self.choose(modal, field, visible_text=value)
                last = modal.find_element(By.CSS_SELECTOR, f"select[name='{field}']")
            else:
                last = self.set(modal, field, value)
        self.submit(last)
        return self

    def delete_member(self, email):
        return self.submit_row_action(email, 'members/delete')

    def can_add(self):
        """members.html:11 gates the Add Member button on Admin/Librarian."""
        return self.has(self.ADD_TRIGGER)

    def can_delete(self):
        """members.html:84 gates the delete form on Admin only."""
        return self.has(self.DELETE_FORM)
