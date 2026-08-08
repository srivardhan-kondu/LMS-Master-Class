"""Page object for /books."""

from selenium.webdriver.common.by import By

from .base_page import BasePage


class BooksPage(BasePage):
    PATH = '/books'

    ADD_TRIGGER = "[data-bs-target='#addBookModal']"
    ADD_MODAL_ID = 'addBookModal'
    DELETE_FORM = "form[action*='books/delete']"
    EDIT_TRIGGER = "[data-bs-target^='#editBookModal']"
    CATEGORY_SELECT = (By.CSS_SELECTOR, "select[name='category']")

    def add_book(self, title, author, isbn, category='Testing', quantity=1,
                 publisher=None, shelf_number=None):
        modal = self.modal(self.ADD_TRIGGER, self.ADD_MODAL_ID)
        self.set(modal, 'title', title)
        self.set(modal, 'author', author)
        self.set(modal, 'isbn', isbn)
        self.set(modal, 'category', category)
        if publisher is not None:
            self.set(modal, 'publisher', publisher)
        if shelf_number is not None:
            self.set(modal, 'shelf_number', shelf_number)
        self.submit(self.set(modal, 'quantity', quantity))
        return self

    def edit_first_book(self, **fields):
        """Open the first row's edit modal and change the given fields."""
        trigger = self.driver.find_element(By.CSS_SELECTOR, self.EDIT_TRIGGER)
        modal_id = trigger.get_attribute('data-bs-target').lstrip('#')
        modal = self.modal(f"[data-bs-target='#{modal_id}']", modal_id)

        last = None
        for field, value in fields.items():
            last = self.set(modal, field, value)
        self.submit(last)
        return self

    def delete_book(self, isbn):
        return self.submit_row_action(isbn, 'books/delete')

    def can_add(self):
        """books.html:11 gates the Add Book button on Admin/Librarian."""
        return self.has(self.ADD_TRIGGER)

    def can_delete(self):
        """books.html:93 gates the delete form on Admin only."""
        return self.has(self.DELETE_FORM)

    def quantity_field_attrs(self):
        modal = self.modal(self.ADD_TRIGGER, self.ADD_MODAL_ID)
        field = modal.find_element(By.CSS_SELECTOR, "input[name='quantity']")
        return {'min': field.get_attribute('min'), 'type': field.get_attribute('type')}
