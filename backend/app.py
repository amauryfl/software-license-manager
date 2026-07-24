from flask import Flask, request, jsonify, Response
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
import sqlite3, os, json, jwt, hashlib, re

load_dotenv()
app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": os.getenv("FRONTEND_ORIGIN", "*")}})
DB = os.getenv("DATABASE_PATH", "licenses.db")
SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      username TEXT UNIQUE NOT NULL,
      password_hash TEXT NOT NULL,
      role TEXT NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS software(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT UNIQUE NOT NULL,
      category TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS licenses(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      software_id INTEGER NOT NULL,
      license_key TEXT NOT NULL,
      total_seats INTEGER NOT NULL,
      used_seats INTEGER NOT NULL,
      expiration_date TEXT NOT NULL,
      comment TEXT,
      created_by INTEGER NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS tickets(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      subject TEXT NOT NULL,
      issue TEXT NOT NULL,
      priority TEXT NOT NULL,
      status TEXT NOT NULL,
      requested_by INTEGER NOT NULL,
      created_at TEXT NOT NULL
    );
    """)
    if not conn.execute("SELECT 1 FROM users WHERE username='admin'").fetchone():
        conn.execute(
            "INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
            ("admin", generate_password_hash("admin"), "admin", datetime.now(timezone.utc).isoformat())
        )
    if conn.execute("SELECT COUNT(*) AS n FROM software").fetchone()["n"] == 0:
        path = os.path.join(os.path.dirname(__file__), "catalog.json")
        catalog = json.load(open(path, encoding="utf-8"))
        conn.executemany(
            "INSERT INTO software(name,category) VALUES(?,?)",
            [(item["name"], item["category"]) for item in catalog]
        )
    conn.commit()
    conn.close()


def auth(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        parts = request.headers.get("Authorization", "").split(" ")
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify(message="Token requerido"), 401
        try:
            request.user = jwt.decode(parts[1], SECRET, algorithms=["HS256"])
        except jwt.PyJWTError:
            return jsonify(message="Token inválido o expirado"), 401
        return func(*args, **kwargs)
    return wrapper


@app.post("/api/login")
def login():
    data = request.get_json() or {}
    conn = db()
    user = conn.execute("SELECT * FROM users WHERE username=?", (data.get("username", ""),)).fetchone()
    conn.close()
    if not user or not check_password_hash(user["password_hash"], data.get("password", "")):
        return jsonify(message="Credenciales incorrectas"), 401
    token = jwt.encode({
        "sub": str(user["id"]),
        "username": user["username"],
        "role": user["role"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=8)
    }, SECRET, algorithm="HS256")
    return jsonify(token=token, user={"username": user["username"], "role": user["role"]})


@app.get("/api/software")
@auth
def software():
    conn = db()
    rows = conn.execute("SELECT * FROM software ORDER BY category,name").fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@app.get("/api/software/<int:software_id>/logo.svg")
def logo(software_id):
    conn = db()
    row = conn.execute("SELECT name FROM software WHERE id=?", (software_id,)).fetchone()
    conn.close()
    name = row["name"] if row else "Software"
    initials = "".join(x[0] for x in re.findall(r"[A-Za-z0-9]+", name)[:2]).upper() or "SW"
    color = "#" + hashlib.sha256(name.encode()).hexdigest()[:6]
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="180" height="180">
    <rect width="180" height="180" rx="36" fill="{color}"/>
    <text x="90" y="100" text-anchor="middle" font-family="Arial" font-size="58" font-weight="700" fill="white">{initials}</text>
    </svg>'''
    return Response(svg, mimetype="image/svg+xml")


@app.get("/api/licenses")
@auth
def licenses():
    conn = db()
    rows = conn.execute("""
      SELECT l.*, s.name AS software_name, s.category
      FROM licenses l JOIN software s ON s.id=l.software_id
      ORDER BY date(expiration_date)
    """).fetchall()
    conn.close()
    today = datetime.now(timezone.utc).date()
    result = []
    for row in rows:
        item = dict(row)
        item["available_seats"] = item["total_seats"] - item["used_seats"]
        item["days_to_expire"] = (datetime.strptime(item["expiration_date"], "%Y-%m-%d").date() - today).days
        result.append(item)
    return jsonify(result)


@app.get("/api/dashboard")
@auth
def dashboard():
    conn = db()
    row = conn.execute("SELECT COUNT(*) licenses,COALESCE(SUM(total_seats),0) total,COALESCE(SUM(used_seats),0) used FROM licenses").fetchone()
    expiring = conn.execute("SELECT COUNT(*) n FROM licenses WHERE date(expiration_date)<=date('now','+30 day')").fetchone()["n"]
    conn.close()
    return jsonify(
        licenses=row["licenses"],
        total_seats=row["total"],
        used_seats=row["used"],
        available_seats=row["total"]-row["used"],
        expiring_soon=expiring,
    )


@app.post("/api/licenses")
@auth
def add_license():
    data = request.get_json() or {}
    try:
        total = int(data["total_seats"])
        used = int(data["used_seats"])
        datetime.strptime(data["expiration_date"], "%Y-%m-%d")
    except (ValueError, TypeError, KeyError):
        return jsonify(message="Datos inválidos"), 400
    if total < 1 or used < 0 or used > total:
        return jsonify(message="Las licencias en uso no pueden superar el total"), 400
    conn = db()
    cur = conn.execute("""
      INSERT INTO licenses(software_id,license_key,total_seats,used_seats,expiration_date,comment,created_by,created_at)
      VALUES(?,?,?,?,?,?,?,?)
    """, (
        data["software_id"], data["license_key"], total, used,
        data["expiration_date"], data.get("comment", ""),
        int(request.user["sub"]), datetime.now(timezone.utc).isoformat()
    ))
    conn.commit()
    conn.close()
    return jsonify(message="Licencia registrada", id=cur.lastrowid), 201


@app.post("/api/admin/users")
@auth
def add_admin():
    if request.user.get("role") != "admin":
        return jsonify(message="Acceso denegado"), 403
    data = request.get_json() or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if len(username) < 3 or len(password) < 8:
        return jsonify(message="Usuario mínimo 3 caracteres y contraseña mínimo 8"), 400
    conn = db()
    try:
        conn.execute(
            "INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
            (username, generate_password_hash(password), "admin", datetime.now(timezone.utc).isoformat())
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify(message="El usuario ya existe"), 409
    conn.close()
    return jsonify(message="Administrador creado"), 201


@app.post("/api/support")
@auth
def support():
    data = request.get_json() or {}
    subject = data.get("subject", "").strip()
    issue = data.get("issue", "").strip()
    if len(subject) < 3 or len(issue) < 10:
        return jsonify(message="Complete correctamente el issue"), 400
    conn = db()
    cur = conn.execute("""
      INSERT INTO tickets(subject,issue,priority,status,requested_by,created_at)
      VALUES(?,?,?,?,?,?)
    """, (
        subject, issue, data.get("priority", "Media"), "Abierto",
        int(request.user["sub"]), datetime.now(timezone.utc).isoformat()
    ))
    conn.commit()
    conn.close()
    return jsonify(message="Solicitud enviada", ticket_id=cur.lastrowid), 201


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
