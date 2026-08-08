import os
from app import create_app
from models import db, User, Book, Member, BookIssue, BookReturn
from datetime import datetime, timedelta


app = create_app()


def seed_database():
    with app.app_context():
        # --- Security Fix #6: Safety guard to prevent accidental production wipe ---
        env = os.environ.get('FLASK_ENV', 'development')
        if env == 'production':
            print("ERROR: seed.py will NOT run in production (FLASK_ENV=production).")
            print("Set FLASK_ENV=development to seed a development database.")
            return

        confirm = os.environ.get('CONFIRM_SEED', '')
        if confirm.lower() != 'yes':
            print("This will DROP ALL DATA and re-seed the database.")
            print("To confirm, set environment variable: CONFIRM_SEED=yes")
            return

        # Clear existing data
        db.drop_all()
        db.create_all()

        # --- Security Fix #6: Read passwords from env vars, not hardcoded strings ---
        admin_pw = os.environ.get('SEED_ADMIN_PASSWORD')
        librarian_pw = os.environ.get('SEED_LIBRARIAN_PASSWORD')
        member_pw = os.environ.get('SEED_MEMBER_PASSWORD')

        if not all([admin_pw, librarian_pw, member_pw]):
            print(
                "ERROR: Seed passwords must be set via environment variables:\n"
                "  SEED_ADMIN_PASSWORD\n"
                "  SEED_LIBRARIAN_PASSWORD\n"
                "  SEED_MEMBER_PASSWORD\n"
                "For quick development use, you can set them inline:\n"
                "  CONFIRM_SEED=yes SEED_ADMIN_PASSWORD=<pw> SEED_LIBRARIAN_PASSWORD=<pw> "
                "SEED_MEMBER_PASSWORD=<pw> python seed.py"
            )
            return

        # Create users
        admin = User(username='admin', role='Admin')
        admin.set_password(admin_pw)

        librarian = User(username='librarian', role='Librarian')
        librarian.set_password(librarian_pw)

        member_user = User(username='member', role='Member')
        member_user.set_password(member_pw)

        db.session.add_all([admin, librarian, member_user])

        # Create books
        books = [
            Book(title='The Great Gatsby', author='F. Scott Fitzgerald', isbn='9780743273565', category='Fiction', quantity=5, available_quantity=4, publisher='Scribner', shelf_number='A-12'),
            Book(title='To Kill a Mockingbird', author='Harper Lee', isbn='9780061120084', category='Fiction', quantity=3, available_quantity=3, publisher='J.B. Lippincott & Co.', shelf_number='A-13'),
            Book(title='1984', author='George Orwell', isbn='9780451524935', category='Dystopian', quantity=4, available_quantity=2, publisher='Signet Classic', shelf_number='B-02'),
            Book(title='A Brief History of Time', author='Stephen Hawking', isbn='9780553380163', category='Science', quantity=2, available_quantity=2, publisher='Bantam Books', shelf_number='C-01'),
            Book(title='Clean Code', author='Robert C. Martin', isbn='9780132350884', category='Technology', quantity=3, available_quantity=3, publisher='Prentice Hall', shelf_number='T-05'),
            Book(title='Introduction to Algorithms', author='Thomas H. Cormen', isbn='9780262033848', category='Technology', quantity=2, available_quantity=2, publisher='MIT Press', shelf_number='T-06')
        ]
        db.session.add_all(books)

        # Create members
        members = [
            Member(name='John Doe', email='john@example.com', phone='1234567890', address='123 Main St, New York', status='Active', membership_type='Regular'),
            Member(name='Jane Smith', email='jane@example.com', phone='9876543210', address='456 Elm St, Los Angeles', status='Active', membership_type='Premium'),
            Member(name='Bob Johnson', email='bob@example.com', phone='5551234567', address='789 Oak St, Chicago', status='Active', membership_type='Regular'),
            Member(name='Alice Williams', email='alice@example.com', phone='4449876543', address='321 Pine St, Seattle', status='Inactive', membership_type='Regular')
        ]
        db.session.add_all(members)

        # Flush to get IDs
        db.session.commit()

        # Create issues/transactions
        issue1 = BookIssue(
            member_id=members[0].id,
            book_id=books[0].id,
            issue_date=datetime.now() - timedelta(days=5),
            due_date=datetime.now() + timedelta(days=9),
            status='Issued'
        )
        issue2 = BookIssue(
            member_id=members[1].id,
            book_id=books[2].id,
            issue_date=datetime.now() - timedelta(days=20),
            due_date=datetime.now() - timedelta(days=6),
            status='Issued'  # Overdue
        )
        issue3 = BookIssue(
            member_id=members[2].id,
            book_id=books[2].id,
            issue_date=datetime.now() - timedelta(days=10),
            due_date=datetime.now() + timedelta(days=4),
            status='Returned'
        )
        db.session.add_all([issue1, issue2, issue3])
        db.session.commit()

        # Add a return record for Bob
        ret1 = BookReturn(
            issue_id=issue3.id,
            return_date=datetime.now() - timedelta(days=2),
            fine=0.00
        )
        db.session.add(ret1)
        db.session.commit()

        print("Database successfully seeded!")
        print(f"  Admin user: admin / [SEED_ADMIN_PASSWORD]")
        print(f"  Librarian user: librarian / [SEED_LIBRARIAN_PASSWORD]")
        print(f"  Member user: member / [SEED_MEMBER_PASSWORD]")


if __name__ == '__main__':
    seed_database()
