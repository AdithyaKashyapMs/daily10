import os
import sys

os.environ.setdefault("GROQ_API_KEY", "test-key-not-used")
os.environ.pop("STUDY_ADMIN_KEY", None)
os.environ.pop("STUDY_STUDENT_EMAIL_DOMAINS", None)
os.environ.pop("SMTP_HOST", None)
os.environ.pop("STUDY_ENV", None)
os.environ["STUDY_TIMEZONE"] = "local"   # tests compare with date.today()
# Most tests exercise the faculty-approval path; tests of auto-publishing (the default) turn it on.
os.environ["STUDY_AUTO_PUBLISH"] = "0"
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Run the whole suite against Postgres with e.g.
#   TEST_DATABASE_URL=postgresql+psycopg://daily10:daily10@localhost:5433/daily10_test pytest -q tests
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite://")


def fresh_database():
    from daily10 import db

    db.init(TEST_DATABASE_URL, reset=not TEST_DATABASE_URL.startswith("sqlite://"))


def answer(student_code: str, question_id: int, right: bool = True, day=None, retry: bool = False) -> dict:
    """Answer a written question without a marking model: the student marks it themselves, ticking
    every point of the scheme (right) or none (wrong)."""
    from daily10 import service

    return service.submit_answer(student_code, question_id, "my answer", day, retry=retry,
                                 covered=list(range(20)) if right else [])


def trusted_client(monkeypatch):
    """A test client acting as a trusted script (STUDY_ADMIN_KEY): reaches every course, like the CLI.
    Tests of who-may-touch-what sign in as real teachers instead (test_courses_and_invites.py)."""
    from fastapi.testclient import TestClient

    from daily10 import main

    monkeypatch.setenv("STUDY_ADMIN_KEY", "test-admin-key")
    return TestClient(main.app, headers={"X-Admin-Key": "test-admin-key"})
