import os
import re
import sqlite3
import secrets
from datetime import datetime
from functools import wraps
from urllib.parse import urlparse
from flask import (
    Flask, render_template, request, jsonify,
    session, redirect, url_for, g
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

DB_PATH = os.environ.get("DATABASE_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "zimlinks.db"
)

CATEGORIES = [
    "Forex & Trading",
    "Chess & Esports",
    "Tech & Coding",
    "Business & Side Hustles",
    "Jobs & Opportunities",
    "Campus & Study",
    "Community & Social",
    "Gaming",
]

def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            city TEXT NOT NULL DEFAULT 'Harare',
            invite_url TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            clicks INTEGER NOT NULL DEFAULT 0,
            reports INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
    """)

    count = conn.execute("SELECT COUNT(*) AS cnt FROM groups").fetchone()["cnt"]
    if count == 0:
        now = datetime.utcnow().isoformat() + "Z"
        seeds = [
            (
                None,
                "Harare Forex & Synthetics Desk",
                "Forex & Trading",
                "Harare",
                "https://chat.whatsapp.com/example-harare-forex",
                "Daily session breakdowns, risk management, and MT5 chart notes.",
                14,
                0,
                now,
            ),
            (
                None,
                "Zimbabwe Rapid Chess Club",
                "Chess & Esports",
                "Nationwide",
                "https://chat.whatsapp.com/example-zw-chess",
                "Weekend rapid pairings, puzzle threads, and tournament announcements.",
                22,
                0,
                now,
            ),
            (
                None,
                "Python, Flask & Android Builders ZW",
                "Tech & Coding",
                "Harare",
                "https://chat.whatsapp.com/example-zw-devs",
                "Code reviews, deployment help, and local developer meetups.",
                9,
                0,
                now,
            ),
            (
                None,
                "Masvingo & Gutu Entrepreneurs",
                "Business & Side Hustles",
                "Masvingo",
                "https://chat.whatsapp.com/example-masvingo-biz",
                "Suppliers, agritech notes, invoicing tips, and local trade leads.",
                11,
                0,
                now,
            ),
        ]
        conn.executemany(
            """INSERT INTO groups
               (user_id, title, category, city, invite_url, description, clicks, reports, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            seeds,
        )
    conn.commit()
    conn.close()

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    row = get_db().execute(
        "SELECT id, username, email, created_at FROM users WHERE id = ?",
        (uid,),
    ).fetchone()
    return dict(row) if row else None

def is_valid_whatsapp_invite(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.netloc or "").lower()
    if host not in ("chat.whatsapp.com", "www.chat.whatsapp.com"):
        return False
    path = parsed.path.strip("/")
    return len(path) >= 4

def login_required_json(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"ok": False, "error": "Sign in to submit or manage groups."}), 401
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def index():
    return render_template("index.html", categories=CATEGORIES)

@app.route("/api/health")
def health():
    return jsonify({"ok": True, "service": "Zimlinks"})

@app.route("/api/auth/me")
def auth_me():
    return jsonify({"ok": True, "user": current_user()})

@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if len(username) < 2 or len(username) > 32:
        return jsonify({"ok": False, "error": "Username must be 2–32 characters."}), 400
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"ok": False, "error": "Enter a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"ok": False, "error": "Password must be at least 6 characters."}), 400

    db = get_db()
    if db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
        return jsonify({"ok": False, "error": "An account with that email already exists."}), 409

    now = datetime.utcnow().isoformat() + "Z"
    cur = db.execute(
        "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        (username, email, generate_password_hash(password), now),
    )
    db.commit()
    session["user_id"] = cur.lastrowid
    return jsonify({"ok": True, "user": current_user()}), 201

@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    row = get_db().execute(
        "SELECT id, password_hash FROM users WHERE email = ?",
        (email,),
    ).fetchone()
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"ok": False, "error": "Invalid email or password."}), 401

    session["user_id"] = row["id"]
    return jsonify({"ok": True, "user": current_user()})

@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})

@app.route("/api/groups", methods=["GET"])
def list_groups():
    q = (request.args.get("q") or "").strip().lower()
    category = (request.args.get("category") or "").strip()
    city = (request.args.get("city") or "").strip()
    mine = request.args.get("mine") == "1"

    sql = """
        SELECT g.id, g.user_id, g.title, g.category, g.city, g.invite_url,
               g.description, g.clicks, g.reports, g.created_at,
               COALESCE(u.username, 'Zimlinks Verified') AS submitter
        FROM groups g
        LEFT JOIN users u ON g.user_id = u.id
        WHERE g.reports < 5
    """
    params = []

    if category and category != "All":
        sql += " AND g.category = ?"
        params.append(category)
    if city and city != "All":
        sql += " AND LOWER(g.city) = LOWER(?)"
        params.append(city)
    if mine:
        uid = session.get("user_id")
        if not uid:
            return jsonify({"ok": True, "groups": []})
        sql += " AND g.user_id = ?"
        params.append(uid)
    if q:
        sql += " AND (LOWER(g.title) LIKE ? OR LOWER(g.description) LIKE ? OR LOWER(g.city) LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like, like])

    sql += " ORDER BY g.clicks DESC, g.id DESC"
    rows = get_db().execute(sql, params).fetchall()
    return jsonify({"ok": True, "groups": [dict(r) for r in rows]})

@app.route("/api/groups", methods=["POST"])
@login_required_json
def create_group():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    category = (data.get("category") or "").strip()
    city = (data.get("city") or "Harare").strip()
    invite_url = (data.get("invite_url") or "").strip()
    description = (data.get("description") or "").strip()

    if len(title) < 3 or len(title) > 80:
        return jsonify({"ok": False, "error": "Group name must be 3–80 characters."}), 400
    if category not in CATEGORIES:
        return jsonify({"ok": False, "error": "Choose a valid category."}), 400
    if not is_valid_whatsapp_invite(invite_url):
        return jsonify({
            "ok": False,
            "error": "Provide a valid WhatsApp invite link (https://chat.whatsapp.com/...)."
        }), 400
    if len(description) > 280:
        return jsonify({"ok": False, "error": "Description must be 280 characters or fewer."}), 400

    now = datetime.utcnow().isoformat() + "Z"
    db = get_db()
    cur = db.execute(
        """INSERT INTO groups (user_id, title, category, city, invite_url, description, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (session["user_id"], title, category, city or "Harare", invite_url, description, now),
    )
    db.commit()
    row = db.execute(
        """SELECT g.*, u.username AS submitter
           FROM groups g LEFT JOIN users u ON g.user_id = u.id WHERE g.id = ?""",
        (cur.lastrowid,),
    ).fetchone()
    return jsonify({"ok": True, "group": dict(row)}), 201

@app.route("/go/<int:gid>")
def go_group(gid):
    db = get_db()
    row = db.execute("SELECT invite_url FROM groups WHERE id = ?", (gid,)).fetchone()
    if not row or not is_valid_whatsapp_invite(row["invite_url"]):
        return redirect(url_for("index"))
    db.execute("UPDATE groups SET clicks = clicks + 1 WHERE id = ?", (gid,))
    db.commit()
    return redirect(row["invite_url"])

@app.route("/api/groups/<int:gid>/report", methods=["POST"])
def report_group(gid):
    db = get_db()
    cur = db.execute("UPDATE groups SET reports = reports + 1 WHERE id = ?", (gid,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"ok": False, "error": "Group not found."}), 404
    return jsonify({"ok": True, "message": "Thanks—flagged for review."})

@app.route("/api/groups/<int:gid>", methods=["DELETE"])
@login_required_json
def delete_group(gid):
    db = get_db()
    row = db.execute("SELECT user_id FROM groups WHERE id = ?", (gid,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Group not found."}), 404
    if row["user_id"] != session["user_id"]:
        return jsonify({"ok": False, "error": "You can only delete groups you submitted."}), 403
    db.execute("DELETE FROM groups WHERE id = ?", (gid,))
    db.commit()
    return jsonify({"ok": True})

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
