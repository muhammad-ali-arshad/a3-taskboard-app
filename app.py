"""TaskBoard: a small to-do web app for DevOps Assignment 3.

Flask serves the pages; every task is stored in a MariaDB (MySQL) database, so the data
survives page reloads and container restarts. Docker Compose runs two containers:

    web  - this app, served by gunicorn on port 5000 (published on the EC2 as 8090)
    db   - MariaDB 10.11, data kept in the db_data volume

For running on a laptop without MySQL, DB_ENGINE=sqlite stores the tasks in a local file
instead. Docker Compose always uses MariaDB.
"""

from __future__ import annotations

import os
import sqlite3
import time

import pymysql
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "devops-a3-secret")

DB_ENGINE = os.environ.get("DB_ENGINE", "mysql").lower()
SQLITE_PATH = os.environ.get("SQLITE_PATH", "taskboard.db")
PRIORITIES = ("Low", "Medium", "High")
TITLE_MAX = 100


# ---------------------------------------------------------------------------
# database
# ---------------------------------------------------------------------------

def connect():
    if DB_ENGINE == "sqlite":
        conn = sqlite3.connect(SQLITE_PATH)
        conn.row_factory = sqlite3.Row
        return conn
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "taskboard"),
        password=os.environ.get("DB_PASSWORD", "taskboard_pass"),
        database=os.environ.get("DB_NAME", "taskboard"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
    )


def query(sql: str, params: tuple = (), one: bool = False):
    """Run one SQL statement. Returns a list of dict rows (or one row / None with one=True)."""
    if DB_ENGINE == "sqlite":
        sql = sql.replace("%s", "?")
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        conn.commit()
    finally:
        conn.close()
    if one:
        return rows[0] if rows else None
    return rows


def init_db(retries: int = 30, wait: float = 2.0) -> None:
    """Create the tasks table, waiting for the database container to accept connections."""
    id_column = (
        "id INTEGER PRIMARY KEY AUTOINCREMENT" if DB_ENGINE == "sqlite" else "id INT AUTO_INCREMENT PRIMARY KEY"
    )
    ddl = f"""
        CREATE TABLE IF NOT EXISTS tasks (
            {id_column},
            title VARCHAR(100) NOT NULL,
            description TEXT,
            priority VARCHAR(10) NOT NULL DEFAULT 'Medium',
            done TINYINT(1) NOT NULL DEFAULT 0,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """
    for attempt in range(1, retries + 1):
        try:
            query(ddl)
            return
        except Exception as exc:  # the database may still be starting
            if attempt == retries:
                raise
            print(f"Database not ready ({exc}); retry {attempt}/{retries}", flush=True)
            time.sleep(wait)


def validate(form) -> tuple[dict, list[str]]:
    data = {
        "title": form.get("title", "").strip(),
        "description": form.get("description", "").strip(),
        "priority": form.get("priority", "Medium"),
    }
    errors = []
    if not data["title"]:
        errors.append("Title is required.")
    elif len(data["title"]) > TITLE_MAX:
        errors.append(f"Title must be at most {TITLE_MAX} characters.")
    if data["priority"] not in PRIORITIES:
        errors.append("Choose a valid priority.")
    return data, errors


def get_task(task_id: int) -> dict:
    task = query("SELECT * FROM tasks WHERE id = %s", (task_id,), one=True)
    if task is None:
        abort(404)
    return task


# ---------------------------------------------------------------------------
# pages
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    priority = request.args.get("priority", "")
    where, params = [], []
    if q:
        where.append("title LIKE %s")
        params.append(f"%{q}%")
    if priority in PRIORITIES:
        where.append("priority = %s")
        params.append(priority)
    sql = "SELECT * FROM tasks"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC"
    tasks = query(sql, tuple(params))
    total = query("SELECT COUNT(*) AS n FROM tasks", one=True)["n"]
    return render_template("index.html", tasks=tasks, total=total, q=q, priority=priority, priorities=PRIORITIES)


@app.route("/add", methods=["GET", "POST"])
def add_task():
    if request.method == "POST":
        data, errors = validate(request.form)
        if not errors:
            query(
                "INSERT INTO tasks (title, description, priority) VALUES (%s, %s, %s)",
                (data["title"], data["description"], data["priority"]),
            )
            flash("Task added successfully.")
            return redirect(url_for("index"))
        return render_template("form.html", mode="Add", task=data, errors=errors, priorities=PRIORITIES), 400
    return render_template("form.html", mode="Add", task={"priority": "Medium"}, errors=[], priorities=PRIORITIES)


@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
def edit_task(task_id: int):
    task = get_task(task_id)
    if request.method == "POST":
        data, errors = validate(request.form)
        if not errors:
            query(
                "UPDATE tasks SET title = %s, description = %s, priority = %s WHERE id = %s",
                (data["title"], data["description"], data["priority"], task_id),
            )
            flash("Task updated successfully.")
            return redirect(url_for("index"))
        data["id"] = task_id
        return render_template("form.html", mode="Edit", task=data, errors=errors, priorities=PRIORITIES), 400
    return render_template("form.html", mode="Edit", task=task, errors=[], priorities=PRIORITIES)


@app.route("/toggle/<int:task_id>", methods=["POST"])
def toggle_task(task_id: int):
    get_task(task_id)
    query("UPDATE tasks SET done = 1 - done WHERE id = %s", (task_id,))
    flash("Task status changed.")
    return redirect(url_for("index"))


@app.route("/delete/<int:task_id>", methods=["POST"])
def delete_task(task_id: int):
    get_task(task_id)
    query("DELETE FROM tasks WHERE id = %s", (task_id,))
    flash("Task deleted.")
    return redirect(url_for("index"))


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/health")
def health():
    try:
        query("SELECT 1 AS ok")
        return jsonify(status="ok", database="up")
    except Exception as exc:
        return jsonify(status="error", database="down", detail=str(exc)), 503


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
