import os
import tempfile
import unittest
from nexus import create_app
from nexus.db import get_db

class NexusAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app()
        self.app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.temp_dir.name, "test.sqlite3"),
            SECRET_KEY="test-key"
        )
        self.client = self.app.test_client()
        with self.app.app_context():
            from nexus.db import SCHEMA
            db = get_db()
            db.executescript(SCHEMA)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_first_run_redirects_to_setup(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/setup", response.headers["Location"])

    def test_setup_creates_admin_and_login_works(self):
        response = self.client.get("/setup")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as sess:
            token = sess["_csrf_token"]
        response = self.client.post("/setup", data={
            "_csrf_token": token, "name": "Test Admin", "email": "admin@example.test",
            "password": "strong-password-123", "confirm_password": "strong-password-123"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        response = self.client.post("/login", data={
            "_csrf_token": token, "email": "admin@example.test", "password": "strong-password-123"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Business snapshot", response.data)

if __name__ == "__main__":
    unittest.main()
