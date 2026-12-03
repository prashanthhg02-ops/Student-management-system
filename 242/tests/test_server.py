import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import server


class StudentApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "test.db"
        self.database_patch = patch.object(server, "DATABASE_PATH", self.database_path)
        self.database_patch.start()
        server.initialize_database()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.StudentHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        self.database_patch.stop()
        self.temporary_directory.cleanup()

    def request_json(self, path, method="GET", body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            try:
                return error.code, json.loads(error.read())
            finally:
                error.close()

    @staticmethod
    def student(email="maya@example.edu", **overrides):
        return {
            "full_name": "Maya Chen",
            "email": email,
            "phone": "555-0100",
            "program": "Computer Science",
            "year": 2,
            "status": "Active",
            **overrides,
        }

    def test_create_search_update_delete_and_stats(self):
        status, created = self.request_json(
            "/api/students", "POST", self.student()
        )
        self.assertEqual(status, 201)
        student_id = created["student"]["id"]

        status, search = self.request_json("/api/students?q=Computer")
        self.assertEqual(status, 200)
        self.assertEqual(len(search["students"]), 1)

        updated_payload = self.student(status="On Leave", year=3)
        status, updated = self.request_json(
            f"/api/students/{student_id}", "PUT", updated_payload
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["student"]["year"], 3)

        status, stats = self.request_json("/api/stats")
        self.assertEqual(status, 200)
        self.assertEqual(stats, {"total": 1, "active": 0, "on_leave": 1, "programs": 1})

        status, deleted = self.request_json(
            f"/api/students/{student_id}", "DELETE"
        )
        self.assertEqual(status, 200)
        self.assertTrue(deleted["deleted"])
        self.assertEqual(self.request_json("/api/students")[1]["students"], [])

    def test_rejects_invalid_student_and_duplicate_email(self):
        status, error = self.request_json(
            "/api/students", "POST", self.student(year=5)
        )
        self.assertEqual(status, 400)
        self.assertIn("Year must be between 1 and 4", error["error"])

        self.assertEqual(
            self.request_json("/api/students", "POST", self.student())[0], 201
        )
        status, error = self.request_json(
            "/api/students", "POST", self.student(email="MAYA@example.edu")
        )
        self.assertEqual(status, 409)
        self.assertIn("email already exists", error["error"])

    def test_search_treats_wildcards_as_literal_characters(self):
        self.request_json(
            "/api/students", "POST", self.student(program="Data%Science")
        )
        self.request_json(
            "/api/students",
            "POST",
            self.student(email="alex@example.edu", full_name="Alex Rivera", program="Physics"),
        )
        self.assertEqual(
            len(self.request_json("/api/students?q=%25")[1]["students"]), 1
        )
        self.assertEqual(
            len(self.request_json("/api/students?q=Data%25Science")[1]["students"]), 1
        )


if __name__ == "__main__":
    unittest.main()
