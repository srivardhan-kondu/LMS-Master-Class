# Software Requirements Specification (SRS)

# Library Management System

## Version 1.0

---

# 1. Introduction

## 1.1 Purpose

The purpose of the Library Management System (LMS) is to automate the management of books, members, borrowing activities, returns, fines, and reports within a library.

The system will replace manual record-keeping and provide an efficient way to manage library operations through a web-based application developed using Python Flask.

## 1.2 Scope

The Library Management System will allow:

- Admin authentication
- Member management
- Book management
- Book issue and return
- Fine calculation
- Search functionality
- Dashboard analytics
- Report generation

The system will be accessible through a web browser and store data in a relational database.

## 1.3 Objectives

- Reduce manual paperwork
- Improve book tracking
- Reduce book loss
- Provide real-time availability
- Generate reports quickly
- Improve user experience

---

# 2. Overall Description

## 2.1 Product Perspective

Technology Stack:

| Component | Technology |
|------------|-------------|
| Frontend | HTML, CSS, Bootstrap |
| Backend | Python Flask |
| Database | MySQL |
| ORM | SQLAlchemy |
| Authentication | Flask Login |
| Forms | Flask WTForms |

## 2.2 User Classes

### Admin

- Manage books
- Manage members
- Issue books
- Return books
- Generate reports
- View analytics

### Librarian

- Add books
- Issue books
- Return books
- Search records

### Member

- Search books
- View borrowed books
- View fines

## 2.3 Operating Environment

### Hardware

Minimum:
- 4 GB RAM
- Dual Core Processor

Recommended:
- 8 GB RAM
- SSD Storage

### Software

- Windows/Linux/Mac
- Python 3.12+
- Flask 3.x
- MySQL 8+
- Chrome Browser

---

# 3. Functional Requirements

## Module 1: Authentication

### FR-1 Login

Input:
- Username
- Password

Output:
- Dashboard Access

### FR-2 Logout

Users can securely logout.

## Module 2: Book Management

### FR-3 Add Book

Attributes:
- Book ID
- Title
- Author
- ISBN
- Category
- Publisher
- Quantity
- Shelf Number

### FR-4 Edit Book

Modify book information.

### FR-5 Delete Book

Remove books not currently issued.

### FR-6 View Books

Features:
- Pagination
- Search
- Filter

## Module 3: Member Management

### FR-7 Add Member

Store:
- Member ID
- Name
- Email
- Phone
- Address
- Membership Type

### FR-8 Update Member

Edit member details.

### FR-9 Delete Member

Remove inactive members.

### FR-10 View Members

Display registered members.

## Module 4: Book Issue Management

### FR-11 Issue Book

Validation:
- Book available
- Member active

### FR-12 Due Date Generation

Automatically generate due date.

### FR-13 Issue History

View all issued books.

## Module 5: Book Return Management

### FR-14 Return Book

Process book returns.

### FR-15 Fine Calculation

Fine = Late Days × Fine Rate

### FR-16 Return History

Store returned books history.

## Module 6: Search System

### FR-17 Search Book

Search by:
- Title
- Author
- ISBN
- Category

### FR-18 Advanced Search

Filter by:
- Availability
- Category
- Author

## Module 7: Dashboard

### FR-19 Dashboard Statistics

- Total Books
- Available Books
- Issued Books
- Total Members
- Pending Returns

### FR-20 Charts

- Monthly Borrowing
- Popular Books
- Category Distribution

## Module 8: Reports

### FR-21 Book Report

Generate stock reports.

### FR-22 Member Report

Generate active/inactive member reports.

### FR-23 Fine Report

Generate fine reports.

---

# 4. Non Functional Requirements

## Performance

- Response Time < 3 seconds
- Concurrent Users: 100+

## Security

- Password Hashing
- Session Management
- RBAC
- CSRF Protection

## Scalability

- 50,000 Books
- 10,000 Members

---

# 5. Database Design

## Users

| Field | Type |
|---------|--------|
| id | INT |
| username | VARCHAR |
| password_hash | VARCHAR |
| role | VARCHAR |

## Books

| Field | Type |
|---------|--------|
| id | INT |
| title | VARCHAR |
| author | VARCHAR |
| isbn | VARCHAR |
| category | VARCHAR |
| quantity | INT |
| available_quantity | INT |

## Members

| Field | Type |
|---------|--------|
| id | INT |
| name | VARCHAR |
| email | VARCHAR |
| phone | VARCHAR |
| address | TEXT |

## BookIssue

| Field | Type |
|---------|--------|
| id | INT |
| member_id | FK |
| book_id | FK |
| issue_date | DATE |
| due_date | DATE |
| status | VARCHAR |

## BookReturn

| Field | Type |
|---------|--------|
| id | INT |
| issue_id | FK |
| return_date | DATE |
| fine | DECIMAL |

---

# 6. REST API Endpoints

## Authentication

```http
POST /login
POST /logout
```

## Books

```http
GET /books
GET /books/<id>
POST /books
PUT /books/<id>
DELETE /books/<id>
```

## Members

```http
GET /members
POST /members
PUT /members/<id>
DELETE /members/<id>
```

## Transactions

```http
POST /issue-book
POST /return-book
GET /issued-books
```

---

# 7. Future Enhancements

- QR Code Based Issue
- Barcode Scanner
- Email Notifications
- SMS Alerts
- Reservation System
- AI Book Recommendation
- Mobile Application

---

# 8. Project Structure

```text
library-management-system/

├── app.py
├── config.py
├── requirements.txt

├── models/
├── routes/
├── templates/
├── static/
└── database/
```
