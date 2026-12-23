# Letter Management System (Python Flask + MySQL)

Upgraded full-stack **Letter Management System** built with **Python Flask**, **MySQL**, and a clean responsive **HTML / CSS / Vanilla JavaScript** frontend.

## Project Structure

```text
LMS-Flask-MySQL/
├── backend/
│   ├── app.py                  # Flask entry point (serves API + frontend)
│   ├── config.py               # Environment & MySQL configuration
│   ├── db.py                   # MySQL connection helper & auto-schema initializer
│   ├── auth.py                 # Password hashing, signed tokens & role guards
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth_routes.py      # Login, student registration, logout, profile
│   │   └── letter_routes.py    # Letters CRUD, status approval/rejection, reports
│   ├── requirements.txt        # Python dependencies
│   └── .env.example            # Sample environment variables
├── database/
│   └── schema.sql              # MySQL database schema + demo seed data
├── frontend/
│   ├── index.html              # Home portal
│   ├── user-login.html         # Student login
│   ├── user-register.html      # New student registration
│   ├── admin-login.html        # Admin login
│   ├── user-dashboard.html     # Student dashboard
│   ├── create-letter.html      # Create / Edit pending letter
│   ├── my-letters.html         # Student letter list & actions
│   ├── user-letter-details.html# Student letter view + print
│   ├── user-profile.html       # Student profile view
│   ├── edit-profile.html       # Student profile edit
│   ├── admin-dashboard.html    # Admin dashboard
│   ├── view-letter.html        # Admin search & filter letters
│   ├── letter-details.html     # Admin approve / reject + print
│   ├── report.html             # Admin analytics & monthly/type reports
│   ├── admin-profile.html      # Admin profile view
│   ├── admin-edit-profile.html # Admin profile edit
│   ├── css/style.css           # Responsive light/dark theme + print styles
│   └── js/common.js            # Shared API client, auth guards & UI helpers
└── README.md
```

## 1. Prerequisites

- **Python 3.10+** (`python --version`)
- **MySQL Server 8.0+** (`mysql --version`)

## 2. Database Setup (MySQL)

1. Start your MySQL server.
2. Import `database/schema.sql` using MySQL CLI or MySQL Workbench:
   ```bash
   mysql -u root -p < database/schema.sql
   ```
   *(Note: `backend/app.py` also automatically creates the `lms_db` database, tables, and demo users if they do not exist yet.)*

## 3. Backend Setup (Flask)

```bash
cd backend
python -m venv venv

# Activate virtual environment:
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and set your MySQL password (`MYSQL_PASSWORD=...`).

## 4. Run the Application

```bash
python app.py
```

Open **http://localhost:5000** in your browser.
*(You can also open `frontend/index.html` with VS Code Live Server while `app.py` runs on port 5000.)*

## Demo Logins

- **Admin:** `admin@lms.com` / `admin123`
- **Student:** `student@lms.com` / `student123`

## REST API Endpoints

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/login` | Public | Authenticate Admin or Student |
| `POST` | `/api/register` | Public | Register a new Student account |
| `POST` | `/api/logout` | Auth | Sign out current session |
| `GET` | `/api/me` | Auth | Fetch current user profile |
| `PUT` | `/api/me` | Auth | Update current user profile |
| `GET` | `/api/dashboard` | Auth | Get letter counts (Total, Pending, Approved, Rejected) |
| `GET` | `/api/letters` | Auth | List own letters (Student) or all letters (Admin) |
| `POST` | `/api/letters` | Student | Submit a new letter |
| `GET` | `/api/letters/<id>` | Auth | View single letter details |
| `PUT` | `/api/letters/<id>` | Student | Edit a `PENDING` letter |
| `DELETE` | `/api/letters/<id>` | Student | Delete a `PENDING` letter |
| `PUT` | `/api/letters/<id>/status` | Admin | Approve or Reject a `PENDING` letter with remark |
| `GET` | `/api/reports` | Admin | Monthly, category, and date-filtered statistics |
