
import os
from pathlib import Path
from functools import wraps
import sqlite3

from flask import (
    Flask, request, redirect, session,
    url_for, send_from_directory,
    render_template_string, jsonify
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from database import initialize_database, get_connection


# ==========================================
# 1. APPLICATION CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

app = Flask(__name__)

app.secret_key = os.environ.get("JAICHA_SECRET_KEY")

ADMIN_USERNAME = os.environ.get("JAICHA_ADMIN_USERNAME")
ADMIN_PASSWORD = os.environ.get("JAICHA_ADMIN_PASSWORD")

if not app.secret_key or not ADMIN_USERNAME or not ADMIN_PASSWORD:
    raise RuntimeError(
        "Security settings missing. Set JAICHA_SECRET_KEY, "
        "JAICHA_ADMIN_USERNAME and JAICHA_ADMIN_PASSWORD."
    )

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

initialize_database()


# ==========================================
# 2. DATABASE INITIALIZATION
# ==========================================

def initialize_performance_database():
    connection = get_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS exam_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            course TEXT NOT NULL,
            chapter TEXT NOT NULL,
            score INTEGER NOT NULL,
            total_questions INTEGER NOT NULL,
            percentage REAL NOT NULL,
            grade TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
    """)

    connection.commit()
    connection.close()


initialize_performance_database()


# ==========================================
# 3. AUTHENTICATION DECORATORS
# ==========================================

def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return function(*args, **kwargs)
    return wrapper


def student_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("student_id"):
            return redirect(url_for("student_login"))
        return function(*args, **kwargs)
    return wrapper


# ==========================================
# 4. GRADE CALCULATION
# ==========================================

def calculate_grade(percentage):
    if percentage >= 80:
        return "A"
    elif percentage >= 70:
        return "B"
    elif percentage >= 60:
        return "C"
    elif percentage >= 50:
        return "D"
    return "F"


# ==========================================
# 5. HOMEPAGE
# ==========================================

@app.route("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


# ==========================================
# 6. ADMIN LOGIN
# ==========================================

@app.route("/admin/login.html")
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form.get("username", "")
        password = request.form.get("password", "")

        if (
            username == ADMIN_USERNAME
            and check_password_hash(
                generate_password_hash(ADMIN_PASSWORD),
                password
            )
        ):
            session.clear()
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))

        return render_template_string(
            (BASE_DIR / "admin" / "login.html").read_text(),
            error="Incorrect username or password."
        )

    return render_template_string(
        (BASE_DIR / "admin" / "login.html").read_text(),
        error=None
    )


# ==========================================
# 7. ADMIN DASHBOARD
# ==========================================

@app.route("/admin/dashboard.html")
@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    return send_from_directory(
        BASE_DIR / "admin",
        "dashboard.html"
    )


# ==========================================
# 8. ADMIN LOGOUT
# ==========================================

@app.route("/admin/logout")
def admin_logout():

    session.clear()

    return redirect(url_for("admin_login"))


# ==========================================
# 9. REGISTERED STUDENTS
# ==========================================

@app.route("/admin/students")
@admin_required
def manage_students():

    connection = get_connection()

    students = connection.execute("""
        SELECT id, full_name, username, email, created_at
        FROM students
        ORDER BY id DESC
    """).fetchall()

    connection.close()

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Registered Students</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                background: #08111f;
                color: white;
                font-family: Arial;
                padding: 20px;
            }

            h1 { color: #d4af37; }

            .table-wrap { overflow-x: auto; }

            table {
                width: 100%;
                min-width: 650px;
                border-collapse: collapse;
                background: #13243a;
            }

            th, td {
                padding: 13px;
                border: 1px solid #263b55;
                text-align: left;
            }

            th { color: #d4af37; }

            a { color: #d4af37; }
        </style>
    </head>

    <body>

        <h1>JAICHA WEB</h1>
        <h2>Registered Students</h2>

        <p>Total Students: {{ students|length }}</p>

        <div class="table-wrap">
        <table>
            <tr>
                <th>ID</th>
                <th>Full Name</th>
                <th>Username</th>
                <th>Email</th>
                <th>Registration Date</th>
            </tr>

            {% for student in students %}
            <tr>
                <td>{{ student["id"] }}</td>
                <td>{{ student["full_name"] }}</td>
                <td>{{ student["username"] }}</td>
                <td>{{ student["email"] or "-" }}</td>
                <td>{{ student["created_at"] }}</td>
            </tr>
            {% else %}
            <tr>
                <td colspan="5">No students registered yet.</td>
            </tr>
            {% endfor %}
        </table>
        </div>

        <p><a href="/admin/dashboard">Back to Dashboard</a></p>

    </body>
    </html>
    """, students=students)


# ==========================================
# 10. STUDENT REGISTRATION
# ==========================================

@app.route("/student/register", methods=["GET", "POST"])
def student_register():

    message = ""

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip() or None
        password = request.form.get("password", "")

        if not full_name or not username or len(password) < 8:

            message = "Complete all fields. Password must have at least 8 characters."

        else:

            connection = get_connection()

            try:
                connection.execute("""
                    INSERT INTO students
                    (full_name, username, email, password_hash)
                    VALUES (?, ?, ?, ?)
                """, (
                    full_name,
                    username,
                    email,
                    generate_password_hash(password)
                ))

                connection.commit()

                message = "Registration successful! You can now log in."

            except sqlite3.IntegrityError:

                message = "Username or email already exists."

            finally:
                connection.close()

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Student Registration</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                background: #08111f;
                color: white;
                font-family: Arial;
                padding: 30px;
            }

            .box {
                max-width: 400px;
                margin: auto;
                background: #13243a;
                padding: 25px;
                border-radius: 10px;
            }

            h2 { color: #d4af37; }

            input {
                width: 100%;
                padding: 12px;
                margin: 10px 0;
                box-sizing: border-box;
            }

            button {
                width: 100%;
                padding: 12px;
                background: #d4af37;
                border: none;
                font-weight: bold;
            }

            a { color: #d4af37; }
        </style>
    </head>

    <body>
        <div class="box">

            <h2>Student Registration</h2>

            <p>{{ message }}</p>

            <form method="POST">

                <input name="full_name"
                    placeholder="Full Name" required>

                <input name="username"
                    placeholder="Username" required>

                <input name="email"
                    type="email" placeholder="Email (optional)">

                <input name="password"
                    type="password"
                    placeholder="Password (minimum 8 characters)"
                    minlength="8" required>

                <button type="submit">REGISTER</button>

            </form>

            <p><a href="/student/login">Already registered? Login</a></p>

        </div>
    </body>
    </html>
    """, message=message)


# ==========================================
# 11. STUDENT LOGIN
# ==========================================

@app.route("/student/login", methods=["GET", "POST"])
def student_login():

    message = ""

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = get_connection()

        student = connection.execute("""
            SELECT * FROM students
            WHERE username = ?
        """, (username,)).fetchone()

        connection.close()

        if student and check_password_hash(
            student["password_hash"], password
        ):

            session.clear()
            session["student_id"] = student["id"]

            return redirect(url_for("student_dashboard"))

        message = "Incorrect username or password."

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Student Login</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                background: #08111f;
                color: white;
                font-family: Arial;
                padding: 30px;
            }

            .box {
                max-width: 400px;
                margin: auto;
                background: #13243a;
                padding: 25px;
                border-radius: 10px;
            }

            h2 { color: #d4af37; }

            input {
                width: 100%;
                padding: 12px;
                margin: 10px 0;
                box-sizing: border-box;
            }

            button {
                width: 100%;
                padding: 12px;
                background: #d4af37;
                border: none;
                font-weight: bold;
            }

            a { color: #d4af37; }
        </style>
    </head>

    <body>
        <div class="box">

            <h2>Student Login</h2>

            <p>{{ message }}</p>

            <form method="POST">

                <input name="username"
                    placeholder="Username" required>

                <input name="password"
                    type="password"
                    placeholder="Password" required>

                <button type="submit">LOGIN</button>

            </form>

            <p><a href="/student/register">Create Account</a></p>

        </div>
    </body>
    </html>
    """, message=message)


# ==========================================
# 12. STUDENT DASHBOARD
# ==========================================

@app.route("/student/dashboard")
@student_required
def student_dashboard():

    connection = get_connection()

    student = connection.execute("""
        SELECT full_name FROM students
        WHERE id = ?
    """, (session["student_id"],)).fetchone()

    connection.close()

    if not student:
        session.clear()
        return redirect(url_for("student_login"))

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Student Portal</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                background: #08111f;
                color: white;
                font-family: Arial;
                padding: 25px;
            }

            h1, h2 { color: #d4af37; }

            .card {
                background: #13243a;
                padding: 20px;
                margin: 15px 0;
                border-radius: 10px;
            }

            a {
                color: #d4af37;
                text-decoration: none;
            }
        </style>
    </head>

    <body>

        <h1>JAICHA WEB</h1>

        <h2>Welcome, {{ student["full_name"] }}!</h2>

        <div class="card">
            <h3>Learning Portal</h3>
            <p>Access your programming learning materials.</p>
            <a href="/student/dashboard.html">OPEN COURSES</a>
        </div>

        <div class="card">
            <h3>Examinations</h3>
            <p>Take your programming examinations.</p>
            <a href="/exams.html">OPEN EXAMS</a>
        </div>

        <div class="card">
            <h3>My Performance</h3>
            <p>View your saved examination results.</p>
            <a href="/student/my-performance">MY RESULTS</a>
        </div>

        <p><a href="/student/logout">LOGOUT</a></p>

    </body>
    </html>
    """, student=student)


# ==========================================
# 13. STUDENT LOGOUT
# ==========================================

@app.route("/student/logout")
def student_logout():

    session.clear()

    return redirect(url_for("student_login"))


# ==========================================
# 14. STUDENT LEARNING DASHBOARD
# ==========================================

@app.route("/student/dashboard.html")
@student_required
def student_learning_dashboard():

    return send_from_directory(
        BASE_DIR / "student",
        "dashboard.html"
    )


# ==========================================
# 15. SAVE EXAMINATION RESULTS
# ==========================================

@app.route("/student/save-result", methods=["POST"])
@student_required
def save_exam_result():

    data = request.get_json(silent=True) or {}

    course = str(data.get("course", "")).strip()
    chapter = str(data.get("chapter", "")).strip()

    try:
        score = int(data.get("score"))
        total = int(data.get("total"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid score."}), 400

    if not course or not chapter or len(course) > 100 or len(chapter) > 150:
        return jsonify({"error": "Invalid course or chapter."}), 400

    if total <= 0 or total > 100 or score < 0 or score > total:
        return jsonify({"error": "Invalid exam result."}), 400

    percentage = round((score / total) * 100, 2)
    grade = calculate_grade(percentage)

    connection = get_connection()

    connection.execute("""
        INSERT INTO exam_results
        (student_id, course, chapter, score,
         total_questions, percentage, grade)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        session["student_id"],
        course,
        chapter,
        score,
        total,
        percentage,
        grade
    ))

    connection.commit()
    connection.close()

    return jsonify({
        "message": "Result saved successfully.",
        "percentage": percentage,
        "grade": grade
    }), 201


# ==========================================
# 16. ADMIN PERFORMANCE MANAGEMENT
# ==========================================

@app.route("/admin/performance")
@admin_required
def student_performance():

    connection = get_connection()

    results = connection.execute("""
        SELECT
            students.full_name,
            students.username,
            exam_results.course,
            exam_results.chapter,
            exam_results.score,
            exam_results.total_questions,
            exam_results.percentage,
            exam_results.grade,
            exam_results.created_at
        FROM exam_results
        JOIN students
        ON students.id = exam_results.student_id
        ORDER BY exam_results.created_at DESC
    """).fetchall()

    total_results = connection.execute("""
        SELECT COUNT(*) FROM exam_results
    """).fetchone()[0]

    average = connection.execute("""
        SELECT AVG(percentage) FROM exam_results
    """).fetchone()[0]

    connection.close()

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Student Performance</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                background: #08111f;
                color: white;
                font-family: Arial;
                padding: 20px;
            }

            h1, h2 { color: #d4af37; }

            .stats {
                display: flex;
                flex-wrap: wrap;
                gap: 15px;
                margin: 20px 0;
            }

            .card {
                background: #13243a;
                padding: 20px;
                border-radius: 10px;
                flex: 1;
                min-width: 160px;
            }

            .card strong {
                display: block;
                color: #d4af37;
                font-size: 25px;
                margin-top: 10px;
            }

            .table-wrap { overflow-x: auto; }

            table {
                width: 100%;
                min-width: 850px;
                border-collapse: collapse;
                background: #13243a;
            }

            th, td {
                padding: 13px;
                border: 1px solid #263b55;
                text-align: left;
            }

            th { color: #d4af37; }

            tr:nth-child(even) { background: #192d46; }

            a { color: #d4af37; }
        </style>
    </head>

    <body>

        <h1>JAICHA WEB</h1>
        <h2>Student Performance Management</h2>

        <div class="stats">

            <div class="card">
                Total Exam Results
                <strong>{{ total_results }}</strong>
            </div>

            <div class="card">
                Average Performance
                <strong>{{ "%.1f"|format(average or 0) }}%</strong>
            </div>

        </div>

        <h2>Examination Results</h2>

        <div class="table-wrap">

        <table>

            <tr>
                <th>Student</th>
                <th>Username</th>
                <th>Course</th>
                <th>Chapter</th>
                <th>Score</th>
                <th>Percentage</th>
                <th>Grade</th>
                <th>Date</th>
            </tr>

            {% for result in results %}

            <tr>
                <td>{{ result["full_name"] }}</td>
                <td>{{ result["username"] }}</td>
                <td>{{ result["course"] }}</td>
                <td>{{ result["chapter"] }}</td>
                <td>{{ result["score"] }}/{{ result["total_questions"] }}</td>
                <td>{{ result["percentage"] }}%</td>
                <td>{{ result["grade"] }}</td>
                <td>{{ result["created_at"] }}</td>
            </tr>

            {% else %}

            <tr>
                <td colspan="8">No examination results recorded yet.</td>
            </tr>

            {% endfor %}

        </table>

        </div>

        <p><a href="/admin/dashboard">Back to Admin Dashboard</a></p>
        <p><a href="/admin/logout">Logout</a></p>

    </body>
    </html>
    """,
    results=results,
    total_results=total_results,
    average=average)


# ==========================================
# 17. STUDENT PERSONAL PERFORMANCE
# ==========================================

@app.route("/student/my-performance")
@student_required
def my_performance():

    connection = get_connection()

    results = connection.execute("""
        SELECT course, chapter, score,
               total_questions, percentage,
               grade, created_at
        FROM exam_results
        WHERE student_id = ?
        ORDER BY created_at DESC
    """, (session["student_id"],)).fetchall()

    connection.close()

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>My Results</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                background: #08111f;
                color: white;
                font-family: Arial;
                padding: 20px;
            }

            h1 { color: #d4af37; }

            .table-wrap { overflow-x: auto; }

            table {
                width: 100%;
                min-width: 650px;
                border-collapse: collapse;
                background: #13243a;
            }

            th, td {
                padding: 12px;
                border: 1px solid #263b55;
                text-align: left;
            }

            th { color: #d4af37; }

            a { color: #d4af37; }
        </style>
    </head>

    <body>

        <h1>My Examination Results</h1>

        <div class="table-wrap">
        <table>

            <tr>
                <th>Course</th>
                <th>Chapter</th>
                <th>Score</th>
                <th>Percentage</th>
                <th>Grade</th>
                <th>Date</th>
            </tr>

            {% for result in results %}

            <tr>
                <td>{{ result["course"] }}</td>
                <td>{{ result["chapter"] }}</td>
                <td>{{ result["score"] }}/{{ result["total_questions"] }}</td>
                <td>{{ result["percentage"] }}%</td>
                <td>{{ result["grade"] }}</td>
                <td>{{ result["created_at"] }}</td>
            </tr>

            {% else %}

            <tr>
                <td colspan="6">No results available yet.</td>
            </tr>

            {% endfor %}

        </table>
        </div>

        <p><a href="/student/dashboard">Back to Student Dashboard</a></p>

    </body>
    </html>
    """, results=results)


# ==========================================
# 18. GENERAL WEBSITE FILES
# ==========================================

@app.route("/<path:filename>")
def website_files(filename):

    protected_files = [
        "admin/dashboard.html",
        "student/dashboard.html"
    ]

    if filename in protected_files:
        if filename == "admin/dashboard.html":
            return redirect("/admin/dashboard")

        if filename == "student/dashboard.html":
            return redirect("/student/dashboard.html")

    return send_from_directory(BASE_DIR, filename)


# ==========================================
# 19. RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
