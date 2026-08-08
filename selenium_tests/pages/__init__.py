"""Page Object Model for the LMS UI.

Locators live here and nowhere else. When the UI changes you edit one file
instead of thirty tests — that is the whole point of the pattern.
"""

from .base_page import BasePage
from .books_page import BooksPage
from .members_page import MembersPage
from .transactions_page import TransactionsPage
from .reports_page import ReportsPage, DashboardPage

__all__ = ['BasePage', 'BooksPage', 'MembersPage', 'TransactionsPage',
           'ReportsPage', 'DashboardPage']
