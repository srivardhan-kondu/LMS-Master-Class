from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()


class User(db.Model, UserMixin):
    __tablename__ = 'users'

    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role          = db.Column(db.String(20), nullable=False, default='Librarian')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Book(db.Model):
    __tablename__ = 'books'

    id                 = db.Column(db.Integer, primary_key=True)
    title              = db.Column(db.String(200), nullable=False)
    # Fix #7: index author and category — used in filters and GROUP BY
    author             = db.Column(db.String(150), nullable=False, index=True)
    isbn               = db.Column(db.String(50), unique=True, nullable=False)
    category           = db.Column(db.String(100), nullable=False, index=True)
    quantity           = db.Column(db.Integer, nullable=False, default=1)
    # Fix #8/#16: Add CHECK constraint so available_quantity cannot go below 0
    available_quantity = db.Column(
        db.Integer,
        db.CheckConstraint('available_quantity >= 0', name='ck_book_avail_qty_non_negative'),
        nullable=False,
        default=1
    )
    publisher          = db.Column(db.String(150), nullable=True)
    shelf_number       = db.Column(db.String(50), nullable=True)

    issues = db.relationship(
        'BookIssue', backref='book', lazy='select',
        cascade="all, delete-orphan"
    )


class Member(db.Model):
    __tablename__ = 'members'

    id              = db.Column(db.Integer, primary_key=True)
    name            = db.Column(db.String(150), nullable=False)
    email           = db.Column(db.String(100), unique=True, nullable=False, index=True)
    phone           = db.Column(db.String(20), nullable=True)
    address         = db.Column(db.Text, nullable=True)
    # Fix #7: index status — used heavily in transactions and reports filters
    status          = db.Column(db.String(20), nullable=False, default='Active', index=True)
    membership_type = db.Column(db.String(50), nullable=True)

    issues = db.relationship(
        'BookIssue', backref='member', lazy='select',
        cascade="all, delete-orphan"
    )


class BookIssue(db.Model):
    __tablename__ = 'book_issues'

    id         = db.Column(db.Integer, primary_key=True)
    # Fix #7: index FK columns used in joins and filters
    member_id  = db.Column(db.Integer, db.ForeignKey('members.id'), nullable=False, index=True)
    book_id    = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    issue_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    # Fix #7: index due_date — used in overdue queries
    due_date   = db.Column(db.Date, nullable=False, index=True)
    # Fix #7: index status — used in almost every query
    status     = db.Column(db.String(20), nullable=False, default='Issued', index=True)

    # Composite index for the most frequent combined query (status + due_date)
    __table_args__ = (
        db.Index('ix_book_issues_status_due', 'status', 'due_date'),
    )

    returns = db.relationship(
        'BookReturn', backref='issue', lazy='select',
        cascade="all, delete-orphan"
    )


class BookReturn(db.Model):
    __tablename__ = 'book_returns'

    id          = db.Column(db.Integer, primary_key=True)
    # Fix #7: index issue_id FK — used for lookup in fines report
    issue_id    = db.Column(db.Integer, db.ForeignKey('book_issues.id'), nullable=False, index=True)
    return_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    fine        = db.Column(db.Numeric(10, 2), nullable=False, default=0.00)
