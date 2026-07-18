
import os
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, request, jsonify, session, send_from_directory
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from pymongo import MongoClient
from bson.objectid import ObjectId
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- App Setup ----------------
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
app.secret_key = "change-this-secret-key-in-production"
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# ---------------- MongoDB Connection ----------------
client = MongoClient("mongodb://localhost:27017/")
# For MongoDB Atlas, replace above with:
# client = MongoClient("mongodb+srv://<username>:<password>@cluster.mongodb.net/")

db = client["library_db"]
books_col = db["books"]
members_col = db["members"]
transactions_col = db["transactions"]

FINE_PER_DAY = 5      # currency units per day overdue
LOAN_DAYS = 1       # default borrowing period

# ---------------- Flask-Login Setup ----------------
login_manager = LoginManager()
login_manager.init_app(app)


class Member(UserMixin):
    def __init__(self, data):
        self.id = str(data["_id"])
        self.name = data["name"]
        self.email = data["email"]
        self.role = data.get("role", "member")

    def to_dict(self):
        return {"id": self.id, "name": self.name, "email": self.email, "role": self.role}


@login_manager.user_loader
def load_user(user_id):
    data = members_col.find_one({"_id": ObjectId(user_id)})
    return Member(data) if data else None


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({"error": "Authentication required"}), 401


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return func(*args, **kwargs)
    return wrapper


# ---------------- Helpers ----------------
def serialize_book(b):
    return {
        "id": str(b["_id"]),
        "title": b["title"],
        "author": b["author"],
        "isbn": b["isbn"],
        "genre": b["genre"],
        "total_copies": b["total_copies"],
        "available_copies": b["available_copies"],
    }


def serialize_txn(t, now=None):
    now = now or datetime.utcnow()
    return {
        "id": str(t["_id"]),
        "book_id": t["book_id"],
        "book_title": t["book_title"],
        "member_id": t["member_id"],
        "member_name": t.get("member_name", ""),
        "issue_date": t["issue_date"].isoformat(),
        "due_date": t["due_date"].isoformat(),
        "return_date": t["return_date"].isoformat() if t["return_date"] else None,
        "fine_amount": t["fine_amount"],
        "status": t["status"],
        "is_overdue": t["status"] == "issued" and t["due_date"] < now,
    }


def serialize_member(m):
    return {
        "id": str(m["_id"]),
        "name": m.get("name", ""),
        "email": m.get("email", ""),
        "role": m.get("role", "member"),
        "joined_date": m.get("joined_date").isoformat() if m.get("joined_date") else None,
    }


# ---------------- Static Frontend Routes ----------------
@app.route("/")
def serve_index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/<path:path>")
def serve_static(path):
    full_path = os.path.join(FRONTEND_DIR, path)
    if os.path.isfile(full_path):
        return send_from_directory(FRONTEND_DIR, path)
    # fallback to index for unknown frontend routes (e.g. deep links)
    return send_from_directory(FRONTEND_DIR, "index.html")


# ================= AUTH API =================
@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(force=True)
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").lower().strip()
    password = data.get("password") or ""

    if not name or not email or len(password) < 6:
        return jsonify({"error": "Name, valid email, and password (min 6 chars) required"}), 400

    if members_col.find_one({"email": email}):
        return jsonify({"error": "Email already registered"}), 409

    members_col.insert_one({
        "name": name,
        "email": email,
        "password_hash": generate_password_hash(password),
        "role": "member",
        "joined_date": datetime.utcnow()
    })
    return jsonify({"message": "Registration successful"}), 201


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    email = (data.get("email") or "").lower().strip()
    password = data.get("password") or ""

    user_data = members_col.find_one({"email": email})
    if user_data and check_password_hash(user_data["password_hash"], password):
        member = Member(user_data)
        login_user(member)
        return jsonify({"message": "Login successful", "user": member.to_dict()})

    return jsonify({"error": "Invalid email or password"}), 401


@app.route("/api/logout", methods=["POST"])
@login_required
def api_logout():
    logout_user()
    return jsonify({"message": "Logged out"})


@app.route("/api/me", methods=["GET"])
def api_me():
    if current_user.is_authenticated:
        return jsonify({"user": current_user.to_dict()})
    return jsonify({"user": None}), 200


# ================= DASHBOARD API =================
@app.route("/api/dashboard", methods=["GET"])
@login_required
def api_dashboard():
    total_books = books_col.count_documents({})
    total_copies = sum(b.get("total_copies", 0) for b in books_col.find())
    issued_count = transactions_col.count_documents({"status": "issued"})
    overdue_count = transactions_col.count_documents({
        "status": "issued",
        "due_date": {"$lt": datetime.utcnow()}
    })
    return jsonify({
        "total_books": total_books,
        "total_copies": total_copies,
        "issued_count": issued_count,
        "overdue_count": overdue_count
    })


# ================= BOOKS API =================
@app.route("/api/books", methods=["GET"])
@login_required
def api_get_books():
    query = request.args.get("q", "").strip()
    if query:
        filt = {"$or": [
            {"title": {"$regex": query, "$options": "i"}},
            {"author": {"$regex": query, "$options": "i"}},
            {"genre": {"$regex": query, "$options": "i"}},
        ]}
    else:
        filt = {}

    all_books = list(books_col.find(filt).sort("title", 1))
    return jsonify({"books": [serialize_book(b) for b in all_books]})


@app.route("/api/books", methods=["POST"])
@login_required
@admin_required
def api_add_book():
    data = request.get_json(force=True)
    required = ["title", "author", "isbn", "genre", "copies"]
    if not all(data.get(f) not in (None, "") for f in required):
        return jsonify({"error": "All fields are required"}), 400

    try:
        copies = int(data["copies"])
        if copies < 1:
            raise ValueError
    except ValueError:
        return jsonify({"error": "Copies must be a positive integer"}), 400

    result = books_col.insert_one({
        "title": data["title"],
        "author": data["author"],
        "isbn": data["isbn"],
        "genre": data["genre"],
        "total_copies": copies,
        "available_copies": copies,
        "added_date": datetime.utcnow()
    })
    new_book = books_col.find_one({"_id": result.inserted_id})
    return jsonify({"message": "Book added", "book": serialize_book(new_book)}), 201


@app.route("/api/books/<book_id>", methods=["GET"])
@login_required
def api_get_book(book_id):
    book = books_col.find_one({"_id": ObjectId(book_id)})
    if not book:
        return jsonify({"error": "Book not found"}), 404
    return jsonify({"book": serialize_book(book)})


@app.route("/api/books/<book_id>", methods=["PUT"])
@login_required
@admin_required
def api_edit_book(book_id):
    book = books_col.find_one({"_id": ObjectId(book_id)})
    if not book:
        return jsonify({"error": "Book not found"}), 404

    data = request.get_json(force=True)
    try:
        new_total = int(data.get("copies", book["total_copies"]))
    except ValueError:
        return jsonify({"error": "Copies must be an integer"}), 400

    issued_out = book["total_copies"] - book["available_copies"]

    books_col.update_one(
        {"_id": ObjectId(book_id)},
        {"$set": {
            "title": data.get("title", book["title"]),
            "author": data.get("author", book["author"]),
            "isbn": data.get("isbn", book["isbn"]),
            "genre": data.get("genre", book["genre"]),
            "total_copies": new_total,
            "available_copies": max(new_total - issued_out, 0)
        }}
    )
    updated = books_col.find_one({"_id": ObjectId(book_id)})
    return jsonify({"message": "Book updated", "book": serialize_book(updated)})


@app.route("/api/books/<book_id>", methods=["DELETE"])
@login_required
@admin_required
def api_delete_book(book_id):
    result = books_col.delete_one({"_id": ObjectId(book_id)})
    if result.deleted_count == 0:
        return jsonify({"error": "Book not found"}), 404
    return jsonify({"message": "Book deleted"})


# ================= ISSUE / RETURN API =================
@app.route("/api/issue/<book_id>", methods=["POST"])
@login_required
def api_issue_book(book_id):
    book = books_col.find_one({"_id": ObjectId(book_id)})
    if not book or book["available_copies"] <= 0:
        return jsonify({"error": "Book not available"}), 400

    already_issued = transactions_col.find_one({
        "book_id": book_id,
        "member_id": current_user.id,
        "status": "issued"
    })
    if already_issued:
        return jsonify({"error": "You already have this book issued"}), 409

    issue_date = datetime.utcnow()
    due_date = issue_date + timedelta(days=LOAN_DAYS)

    transactions_col.insert_one({
        "book_id": book_id,
        "book_title": book["title"],
        "member_id": current_user.id,
        "member_name": current_user.name,
        "issue_date": issue_date,
        "due_date": due_date,
        "return_date": None,
        "fine_amount": 0,
        "status": "issued"
    })
    books_col.update_one({"_id": ObjectId(book_id)}, {"$inc": {"available_copies": -1}})

    return jsonify({"message": f'"{book["title"]}" issued. Due {due_date.strftime("%Y-%m-%d")}'})


@app.route("/api/return/<transaction_id>", methods=["POST"])
@login_required
def api_return_book(transaction_id):
    txn = transactions_col.find_one({"_id": ObjectId(transaction_id)})
    if not txn or txn["status"] != "issued":
        return jsonify({"error": "Invalid transaction"}), 400

    if txn["member_id"] != current_user.id and current_user.role != "admin":
        return jsonify({"error": "Not authorized"}), 403

    return_date = datetime.utcnow()
    overdue_days = max((return_date - txn["due_date"]).days, 0)
    fine = overdue_days * FINE_PER_DAY

    transactions_col.update_one(
        {"_id": ObjectId(transaction_id)},
        {"$set": {"return_date": return_date, "status": "returned", "fine_amount": fine}}
    )
    books_col.update_one({"_id": ObjectId(txn["book_id"])}, {"$inc": {"available_copies": 1}})

    return jsonify({"message": "Book returned", "fine": fine})


@app.route("/api/my-books", methods=["GET"])
@login_required
def api_my_books():
    now = datetime.utcnow()
    txns = list(transactions_col.find({"member_id": current_user.id}).sort("issue_date", -1))
    return jsonify({"transactions": [serialize_txn(t, now) for t in txns]})


@app.route("/api/all-transactions", methods=["GET"])
@login_required
@admin_required
def api_all_transactions():
    now = datetime.utcnow()
    txns = list(transactions_col.find().sort("issue_date", -1))
    return jsonify({"transactions": [serialize_txn(t, now) for t in txns]})


@app.route("/api/students", methods=["GET"])
@login_required
@admin_required
def api_get_students():
    # Return all members with count of currently issued books
    students = []
    for m in members_col.find().sort("name", 1):
        mid = str(m["_id"])
        issued_count = transactions_col.count_documents({"member_id": mid, "status": "issued"})
        s = serialize_member(m)
        s["issued_count"] = issued_count
        students.append(s)
    return jsonify({"students": students})


@app.route("/api/students/<member_id>", methods=["GET"])
@login_required
@admin_required
def api_get_student(member_id):
    try:
        m = members_col.find_one({"_id": ObjectId(member_id)})
    except Exception:
        return jsonify({"error": "Invalid member id"}), 400
    if not m:
        return jsonify({"error": "Member not found"}), 404

    # get transactions for this member
    txns = list(transactions_col.find({"member_id": str(m["_id"])}).sort("issue_date", -1))
    now = datetime.utcnow()
    return jsonify({"member": serialize_member(m), "transactions": [serialize_txn(t, now) for t in txns]})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
