# Library Management System — HTML/CSS/JS + Flask REST API + MongoDB

This version separates the app into a **pure HTML/CSS/JS frontend** (no
templating engine — all pages call a JSON REST API via `fetch()`) and a
**Flask backend** that only serves JSON at `/api/*` routes (plus the static
frontend files).

## Project Structure
```
library-html-css-js/
├── backend/
│   ├── app.py              # Flask REST API (JSON only) + serves frontend/
│   └── requirements.txt
└── frontend/
    ├── index.html            # Dashboard
    ├── login.html
    ├── register.html
    ├── books.html            # List, search, issue books
    ├── add-book.html         # Admin: add book
    ├── edit-book.html        # Admin: edit book (?id=...)
    ├── my-books.html          # Member's issued/returned books
    ├── all-transactions.html # Admin: all transactions
    ├── css/
    │   └── style.css
    └── js/
        ├── api.js            # fetch() wrapper for all API calls
        └── common.js         # navbar rendering, auth guard, alerts
```

## How it works
- The Flask app serves the `frontend/` folder as static files **and** exposes
  `/api/*` JSON endpoints — so everything runs on **one origin, one port**,
  and session cookies (used for login) work without any CORS headache.
- Every protected page calls `requireAuth()` (in `common.js`) on load, which
  pings `/api/me` and redirects to `login.html` if not authenticated (or to
  `index.html` if an admin-only page is hit by a non-admin).
- All data fetching/mutations (books, issue/return, dashboard stats) go
  through `js/api.js`, which wraps `fetch()` with JSON headers and
  `credentials: "same-origin"`.

## Setup

### 1. Install MongoDB
Run MongoDB locally, or create a free cluster on
[MongoDB Atlas](https://www.mongodb.com/cloud/atlas/register).

### 2. Install backend dependencies
```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure the database connection
In `backend/app.py`:
```python
client = MongoClient("mongodb://localhost:27017/")
# client = MongoClient("mongodb+srv://<username>:<password>@cluster.mongodb.net/")
```

### 4. Run
```bash
python app.py
```
Visit **http://127.0.0.1:5000** — this serves the frontend AND the API from
the same Flask process.

### 5. Create your first admin user
Register normally through the UI (defaults to `member` role), then promote
yourself:
```python
from pymongo import MongoClient
client = MongoClient("mongodb://localhost:27017/")
client["library_db"]["members"].update_one(
    {"email": "your-email@example.com"},
    {"$set": {"role": "admin"}}
)
```

## API Reference

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/register` | — | Create a member account |
| POST | `/api/login` | — | Log in (sets session cookie) |
| POST | `/api/logout` | login | Log out |
| GET  | `/api/me` | — | Current user (or `null`) |
| GET  | `/api/dashboard` | login | Stats: total books, copies, issued, overdue |
| GET  | `/api/books?q=` | login | List/search books |
| POST | `/api/books` | admin | Add a book |
| GET  | `/api/books/<id>` | login | Get one book |
| PUT  | `/api/books/<id>` | admin | Edit a book |
| DELETE | `/api/books/<id>` | admin | Delete a book |
| POST | `/api/issue/<book_id>` | login | Issue a book to yourself |
| POST | `/api/return/<txn_id>` | login | Return a book (auto-calculates fine) |
| GET  | `/api/my-books` | login | Your issue/return history |
| GET  | `/api/all-transactions` | admin | Every transaction |

Fine = ₹5/day overdue, 14-day loan period (both configurable via
`FINE_PER_DAY` / `LOAN_DAYS` constants in `app.py`).

## Extending it
- Add pagination to `/api/books`
- Add a `/api/books/<id>/cover` upload endpoint + `<img>` in `books.html`
- Swap session-cookie auth for JWT if you want the API fully decoupled
  (e.g. hosting frontend on a CDN and backend elsewhere) — would need
  `flask-cors` with `supports_credentials` or a bearer-token flow
