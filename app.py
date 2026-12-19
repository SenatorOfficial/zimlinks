import os
import re
import secrets
import sqlite3
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
)

app = Flask(
    __name__, template_folder="templates", static_folder="app/static"
)
app.secret_key = os.environ.get(
    "SECRET_KEY"
) or secrets.token_hex(32)

# Database Setup
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Fallback to local DB_PATH if os.path.join(BASE_DIR, "app", "data", "zinlinks.db")
# or os.path.join(BASE_DIR, "data", "zinlinks.db")
DB_PATH = os.environ.get("DATABASE_PATH") or os.path.join(
    BASE_DIR, "zinlinks.db"
)

CATEGORIES = [
    "Forex & Trading",
    "Tech & Software",
    "Business & Startups",
    "Education & Skills",
    "Chess & Sports",
    "Gaming & Esports",
    "Health & Fitness",
    "Community & Socialites",
    "General / Other",
]


def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                join_url TEXT NOT NULL,
                description TEXT,
                country TEXT NOT NULL,
                clicks INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS admin_activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                details TEXT,
                performed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """
        )
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) AS count FROM users WHERE username = 'admin'"
        )
        count = cursor.fetchone()[0]
        if count == 0:
            cursor.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                ("admin", "admin123"),
            )
            conn.commit()


def get_db_connection():
    if not os.path.exists(DB_PATH):
        init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@app.route("/")
def home():
    category = request.args.get("category", "")
    country = request.args.get("country", "")
    search = request.args.get("search", "")

    query = "SELECT * FROM groups WHERE status = 'approved'"
    params = []

    if category:
        query += " AND category = ?"
        params.append(category)

    if country:
        query += " AND country = ?"
        params.append(country)

    if search:
        query += " AND (title LIKE ? OR description LIKE ?)"
        params.append(f"%{search}%")
        params.append(f"%{search}%")

    query += " ORDER BY clicks DESC"

    with get_db_connection() as conn:
        groups = conn.execute(query, params).fetchall()

    return render_template(
        "home.html",
        groups=groups,
        categories=CATEGORIES,
        selected_category=category,
        selected_country=country,
        search_query=search,
    )


@app.route("/submit", methods=["GET", "POST"])
def submit():
    if request.method == "POST":
        title = request.form.get("title")
        category = request.form.get("category")
        country = request.form.get("country")
        join_url = request.form.get("join_url")
        description = request.form.get("description")

        if not title or not category or not join_url or not country:
            flash("Please fill in all required fields.")
            return redirect(url_for("submit"))

        # URL validation for whatsapp groups
        if not re.match(r"^https://chat\.whatsapp\.com/.+", join_url):
            flash("Invalid WhatsApp group link.")
            return redirect(url_for("submit"))

        with get_db_connection() as conn:
            conn.execute(
                "INSERT INTO groups (title, category, join_url, description, country) VALUES (?, ?, ?, ?, ?)",
                (title, category, join_url, description, country),
            )
            conn.commit()

        flash("Group submitted and awaiting admin approval.")
        return redirect(url_for("home"))

    return render_template("submit.html", categories=CATEGORIES)


@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        with get_db_connection() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE username = ? AND password_hash = ?",
                (username, password),
            ).fetchone()

        if user:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid username or password.")

    return render_template("login.html")


@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    filter_status = request.args.get("status", "pending")
    with get_db_connection() as conn:
        groups = conn.execute(
            "SELECT * FROM groups WHERE status = ? ORDER BY created_at DESC",
            (filter_status,),
        ).fetchall()
        logs = conn.execute(
            "SELECT * FROM admin_activity ORDER BY performed_at DESC LIMIT 20"
        ).fetchall()

    return render_template(
        "dashboard.html", groups=groups, logs=logs, current_status=filter_status
    )


@app.route("/admin/review/<int:id>/<action>", methods=["POST"])
def review_group(id, action):
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    new_status = "approved" if action == "approve" else "rejected"
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE groups SET status = ? WHERE id = ?", (new_status, id)
        )
        conn.execute(
            "INSERT INTO admin_activity (action, details) VALUES (?, ?)",
            (f"Group {new_status}", f"Group ID {id}"),
        )
        conn.commit()

    flash(f"Group {action}d.")
    return redirect(
        url_for("admin_dashboard", status=request.args.get("status", "pending"))
    )


@app.route("/admin/add", methods=["GET", "POST"])
def admin_add_group():
    if not session.get("admin_logged_in"):
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        title = request.form.get("title")
        category = request.form.get("category")
        country = request.form.get("country")
        join_url = request.form.get("join_url")
        description = request.form.get("description")

        with get_db_connection() as conn:
            conn.execute(
                "INSERT INTO groups (title, category, join_url, description, country, status) VALUES (?, ?, ?, ?, ?, ?)",
                (title, category, join_url, description, country, "approved"),
            )
            conn.commit()

        flash("Group added successfully by admin.")
        return redirect(url_for("admin_dashboard", status="approved"))

    return render_template("add_group.html", categories=CATEGORIES)


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))


@app.route("/group/click/<int:id>")
def click_group(id):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE groups SET clicks = clicks + 1 WHERE id = ?", (id,)
        )
        conn.commit()
    return redirect(url_for("home"))


@app.route("/rules")
def rules():
    return render_template("rules.html")
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(name)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///zinlinks.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email
        }

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data or not data.get('username') or not data.get('email') or not data.get('password'):
        return jsonify({"error": "Missing required fields (username, email, password)"}), 400

    if User.query.filter((User.username == data['username']) | (User.email == data['email'])).first():
        return jsonify({"error": "Username or email already exists"}), 409

    hashed_password = generate_password_hash(data['password'])
    new_user = User(
        username=data['username'],
        email=data['email'],
        password_hash=hashed_password
    )

    db.session.add(new_user)
    db.session.commit()

    return jsonify({"message": "User registered successfully", "user": new_user.to_dict()}), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data or not data.get('identifier') or not data.get('password'):
        return jsonify({"error": "Missing identifier (username/email) or password"}), 400

    identifier = data['identifier']
    user = User.query.filter((User.username == identifier) | (User.email == identifier)).first()

    if user and check_password_hash(user.password_hash, data['password']):
        return jsonify({"message": "Login successful", "user": user.to_dict()}), 200

    return jsonify({"error": "Invalid username/email or password"}), 401

@app.route('/api/account-check', methods=['POST'])
def account_check():
    data = request.get_json()
    if not data or not data.get('identifier'):
        return jsonify({"error": "Missing identifier (username or email)"}), 400

    identifier = data['identifier']
    user = User.query.filter((User.username == identifier) | (User.email == identifier)).first()

    if user:
        return jsonify({"exists": True, "message": "Account exists"}), 200

    return jsonify({"exists": False, "message": "Account does not exist"}), 404

if name == 'main':
    with app.app_context():
        db.create_all()
    app.run(debug=True)



if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)
