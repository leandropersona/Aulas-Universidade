import os
import re
import unittest

os.environ.setdefault("CLASSYNC_PASSWORD", "test-password")

from fastapi.testclient import TestClient

from app.main import app


class TeacherAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_teacher_page_requires_login(self) -> None:
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertIn("/login", response.headers["location"])

    def test_login_sets_cookie_and_allows_teacher_page(self) -> None:
        response = self.client.post(
            "/login",
            data={"password": "test-password", "next": "/"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 307)
        self.assertIn("classsync_session", response.cookies)

        teacher_response = self.client.get("/", follow_redirects=False)
        self.assertEqual(teacher_response.status_code, 200)

    def test_commands_require_teacher_session_and_csrf(self) -> None:
        self.assertEqual(self.client.post("/api/page", json={"page": 1}).status_code, 401)

        self.client.post("/login", data={"password": "test-password", "next": "/"}, follow_redirects=False)
        self.assertEqual(self.client.post("/api/page", json={"page": 1}).status_code, 403)

        teacher_page = self.client.get("/")
        token = re.search(r'<meta name="csrf-token" content="([^"]+)">', teacher_page.text)
        self.assertIsNotNone(token)
        response = self.client.post(
            "/api/page",
            json={"page": 1},
            headers={"X-CSRF-Token": token.group(1)},
        )
        self.assertNotIn(response.status_code, {401, 403})

    def test_external_login_redirect_is_rejected(self) -> None:
        response = self.client.post(
            "/login",
            data={"password": "test-password", "next": "https://attacker.example"},
            follow_redirects=False,
        )
        self.assertEqual(response.headers["location"], "/")


if __name__ == "__main__":
    unittest.main()
