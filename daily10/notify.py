"""
Daily reminder emails: one a day per student, at the time they chose (switchable off in the app).

    python -m daily10.notify serve        # sends due reminders every minute (the Docker worker)
    python -m daily10.notify run-due      # once, e.g. from cron every few minutes

Times are in STUDY_TIMEZONE (default Asia/Kolkata). A student is reminded at most once a day.
Without SMTP_HOST (development), reminders are only logged.
"""

import argparse
import logging
import time
from datetime import datetime

from daily10 import config, mailer, service

log = logging.getLogger(__name__)


GENTLE_AFTER_DAYS = 3   # away this long: a lighter reminder, no guilt


def reminder_text(name: str, preview: dict, app_url: str) -> str:
    """
    Today's reminder: what it is and how long it takes, because an unknown cost becomes "later".
    After a few days away it asks for just one question: a student who feels behind avoids the app,
    so the way back has to look small.
    """
    if preview.get("completed"):
        return ""
    if not preview.get("topic") and not preview.get("reviews"):
        return ""  # nothing to study today: don't send noise
    first = (name or "there").split()[0]
    minutes = preview.get("minutes")
    away = preview.get("days_away")
    if away is not None and away >= GENTLE_AFTER_DAYS:
        parts = [f"👋 Hi {first}, no pressure and no catching up needed.",
                 "Just one question today gets you going again."]
        if preview.get("topic"):
            parts.append(f"Up next: {preview['topic']}")
    else:
        parts = [f"📚 Hi {first}, your {f'{minutes} minutes' if minutes else '10 minutes'} are ready."]
        if preview.get("topic"):
            parts.append(f"Today: {preview['subject']} · {preview['topic']}")
        if preview.get("reviews"):
            parts.append(f"+ {preview['reviews']} quick review question(s)")
    parts.append(app_url)
    return "\n".join(parts)


def subject_line(preview: dict) -> str:
    away = preview.get("days_away")
    if away is not None and away >= GENTLE_AFTER_DAYS:
        return "Daily 10: just one question today?"
    return f"Daily 10: your {preview.get('minutes') or 10} minutes are ready"


def send(email: str, preview: dict, text: str) -> None:
    mailer.send(email, subject_line(preview), text, dev_note=f"reminder to {email}")


def now_local() -> datetime:
    return config.local_now()


def run_due(now: datetime | None = None, sender=send) -> int:
    """Email today's reminder to every student whose time has come. Returns emails sent."""
    now = now or now_local()
    today, hhmm = now.date(), now.strftime("%H:%M")
    app_url = config.app_url()
    sent = 0
    for student in service.students_to_notify(hhmm, today):
        preview = service.preview_today(student.code, today)
        text = reminder_text(student.name, preview, app_url)
        try:
            if text:
                sender(student.email, preview, text)
                sent += 1
            service.mark_notified(student.id, today)
        except Exception as e:
            log.warning(f"Reminder to student {student.id} failed: {e}")
    return sent


def serve(every_seconds: int = 60) -> None:
    """Send due reminders every minute (what the Docker worker runs)."""
    while True:
        try:
            sent = run_due()
            if sent:
                log.info(f"Sent {sent} reminder(s)")
        except Exception as e:
            log.warning(f"Reminder run failed: {e}")
        time.sleep(every_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Daily 10 reminder emails")
    parser.add_argument("command", choices=["run-due", "serve"])
    args = parser.parse_args()
    if args.command == "run-due":
        print(f"Sent {run_due()} reminder(s).")
    else:
        print("Sending reminder emails every minute (Ctrl+C to stop)...")
        serve()
