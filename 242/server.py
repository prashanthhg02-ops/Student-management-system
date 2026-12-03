import json
import logging
import re
import sqlite3
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
DATABASE_PATH = ROOT / "students.db"
HOST = "127.0.0.1"
PORT = 8000
MAX_REQUEST_SIZE = 16_384
STATUSES = {"Active", "On Leave", "Graduated"}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with database() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                phone TEXT NOT NULL DEFAULT '',
                program TEXT NOT NULL,
                year INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
                status TEXT NOT NULL DEFAULT 'Active'
                    CHECK (status IN ('Active', 'On Leave', 'Graduated')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def validate_student(payload):
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    full_name = payload.get("full_name", "")
    email = payload.get("email", "")
    phone = payload.get("phone", "")
    program = payload.get("program", "")
    year = payload.get("year")
    status = payload.get("status", "Active")

    for field, value, label, limit in (
        ("full_name", full_name, "Full name", 120),
        ("email", email, "Email", 254),
        ("phone", phone, "Phone", 30),
        ("program", program, "Program", 120),
    ):
        if not isinstance(value, str):
            raise ValueError(f"{label} must be text.")
        if len(value.strip()) > limit:
            raise ValueError(f"{label} must be {limit} characters or fewer.")

    full_name = full_name.strip()
    email = email.strip().lower()
    phone = phone.strip()
    program = program.strip()

    if not full_name:
        raise ValueError("Full name is required.")
    if not email or not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("Enter a valid email address.")
    if not program:
        raise ValueError("Program is required.")
    if isinstance(year, bool) or not isinstance(year, (int, str)):
        raise ValueError("Year must be between 1 and 4.")
    if isinstance(year, str) and not re.fullmatch(r"[1-4]", year.strip()):
        raise ValueError("Year must be between 1 and 4.") from None
    year = int(year)
    if year < 1 or year > 4:
        raise ValueError("Year must be between 1 and 4.")
    if not isinstance(status, str) or status not in STATUSES:
        raise ValueError("Choose a valid student status.")

    return {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "program": program,
        "year": year,
        "status": status,
    }


class StudentHandler(BaseHTTPRequestHandler):
    server_version = "StudentManager/1.0"

    def log_message(self, format_string, *args):
        logging.info("%s - %s", self.address_string(), format_string % args)

    def send_json(self, status_code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Invalid Content-Length header.") from None
        if content_length < 0 or content_length > MAX_REQUEST_SIZE:
            raise ValueError("Request body is too large.")
        try:
            return json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Request body must contain valid JSON.") from None

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.serve_static("index.html", "text/html; charset=utf-8")
        elif parsed.path == "/styles.css":
            self.serve_static("styles.css", "text/css; charset=utf-8")
        elif parsed.path == "/app.js":
            self.serve_static("app.js", "text/javascript; charset=utf-8")
        elif parsed.path == "/api/students":
            self.list_students(parse_qs(parsed.query).get("q", [""])[0].strip())
        elif parsed.path == "/api/stats":
            self.get_stats()
        else:
            self.send_json(404, {"error": "Not found."})

    def do_POST(self):
        if urlparse(self.path).path != "/api/students":
            self.send_json(404, {"error": "Not found."})
            return
        try:
            student = validate_student(self.read_json())
            with database() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO students (full_name, email, phone, program, year, status)
                    VALUES (:full_name, :email, :phone, :program, :year, :status)
                    """,
                    student,
                )
                row = connection.execute(
                    "SELECT * FROM students WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
            self.send_json(201, {"student": dict(row)})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "A student with that email already exists."})
        except Exception:
            logging.exception("Could not create student")
            self.send_json(500, {"error": "Could not create student."})

    def do_PUT(self):
        match = re.fullmatch(r"/api/students/(\d+)", urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Not found."})
            return
        try:
            student_id = int(match.group(1))
            student = validate_student(self.read_json())
            with database() as connection:
                cursor = connection.execute(
                    """
                    UPDATE students
                    SET full_name = :full_name, email = :email, phone = :phone,
                        program = :program, year = :year, status = :status
                    WHERE id = :id
                    """,
                    dict(student, id=student_id),
                )
                if cursor.rowcount == 0:
                    self.send_json(404, {"error": "Student not found."})
                    return
                row = connection.execute(
                    "SELECT * FROM students WHERE id = ?", (student_id,)
                ).fetchone()
            self.send_json(200, {"student": dict(row)})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "A student with that email already exists."})
        except Exception:
            logging.exception("Could not update student")
            self.send_json(500, {"error": "Could not update student."})

    def do_DELETE(self):
        match = re.fullmatch(r"/api/students/(\d+)", urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Not found."})
            return
        try:
            with database() as connection:
                cursor = connection.execute(
                    "DELETE FROM students WHERE id = ?", (int(match.group(1)),)
                )
            if cursor.rowcount == 0:
                self.send_json(404, {"error": "Student not found."})
            else:
                self.send_json(200, {"deleted": True})
        except Exception:
            logging.exception("Could not delete student")
            self.send_json(500, {"error": "Could not delete student."})

    def list_students(self, query):
        pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        try:
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT * FROM students
                    WHERE ? = ''
                       OR full_name LIKE ? ESCAPE '\\'
                       OR email LIKE ? ESCAPE '\\'
                       OR program LIKE ? ESCAPE '\\'
                       OR phone LIKE ? ESCAPE '\\'
                    ORDER BY created_at DESC, id DESC
                    """,
                    (query, pattern, pattern, pattern, pattern),
                ).fetchall()
            self.send_json(200, {"students": [dict(row) for row in rows]})
        except Exception:
            logging.exception("Could not list students")
            self.send_json(500, {"error": "Could not load students."})

    def get_stats(self):
        try:
            with database() as connection:
                stats = connection.execute(
                    """
                    SELECT COUNT(*) AS total,
                           SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) AS active,
                           SUM(CASE WHEN status = 'On Leave' THEN 1 ELSE 0 END) AS on_leave,
                           COUNT(DISTINCT program) AS programs
                    FROM students
                    """
                ).fetchone()
            self.send_json(
                200,
                {
                    "total": stats["total"],
                    "active": stats["active"] or 0,
                    "on_leave": stats["on_leave"] or 0,
                    "programs": stats["programs"],
                },
            )
        except Exception:
            logging.exception("Could not load statistics")
            self.send_json(500, {"error": "Could not load dashboard statistics."})

    def serve_static(self, filename, content_type):
        try:
            body = (ROOT / filename).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            logging.exception("Could not read static file: %s", filename)
            self.send_json(500, {"error": "Could not load the application."})


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    initialize_database()
    server = ThreadingHTTPServer((HOST, PORT), StudentHandler)
    print(f"Student Manager is running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Student Manager.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
