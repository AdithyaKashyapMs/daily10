"""
Who may manage what. Anyone can sign up as a teacher, so every course belongs to the teacher
who created it, and only they can see or change it: its notes, questions, model answers and
class. One check here is used by every way in: the web API, the in-app Copilot (and its
sub-agents) and the MCP server.

teacher_id None means a trusted caller: the local CLI, the MCP server over stdio, or a script
using the STUDY_ADMIN_KEY. They can manage every course.

Another teacher's course is reported as "not found", not "forbidden", so course codes can't be
probed to find out which exist.
"""

from collections.abc import Iterable

from sqlalchemy import select

from daily10 import db
from daily10.db import PastQuestion, Question, Subject, Topic


class NotYours(LookupError):
    """The thing exists but belongs to another teacher (shown to callers as not found)."""


def _owner_and_label(kind: str, key) -> tuple[int | None, str]:
    with db.session() as s:
        if kind == "subject":
            sub = s.scalar(select(Subject).where(Subject.code == str(key).strip().upper()))
            return (sub.created_by, f"Subject {str(key).strip().upper()}") if sub else (None, "")
        model, label = {"topic": (Topic, "Topic"), "question": (Question, "Question"),
                        "past": (PastQuestion, "Past question")}[kind]
        row = s.get(model, int(key))
        if row is None:
            return None, ""
        sub = s.get(Subject, row.subject_id if kind != "question" else s.get(Topic, row.topic_id).subject_id)
        return sub.created_by, f"{label} {key}"


def _check_one(teacher_id: int, kind: str, key) -> None:
    owner, label = _owner_and_label(kind, key)
    if label and owner != teacher_id:
        # Same wording as a missing one: don't confirm that another teacher's course exists.
        raise NotYours(f"{label} not found.")
    # Missing things fall through: the service raises its own NotFound.


def check(teacher_id: int | None, *, subject: str | None = None, topic_id: int | None = None,
          question_id: int | None = None, past_id: int | None = None,
          question_ids: Iterable[int] = ()) -> None:
    """Raise NotYours unless the teacher owns everything named. None = trusted caller."""
    if teacher_id is None:
        return
    if subject is not None:
        _check_one(teacher_id, "subject", subject)
    if topic_id is not None:
        _check_one(teacher_id, "topic", topic_id)
    if question_id is not None:
        _check_one(teacher_id, "question", question_id)
    if past_id is not None:
        _check_one(teacher_id, "past", past_id)
    for qid in question_ids:
        _check_one(teacher_id, "question", qid)


def check_args(teacher_id: int | None, args) -> None:
    """The same check on a tool's arguments (any of subject, topic_id, question_id, question_ids)."""
    get = (lambda k: args.get(k)) if isinstance(args, dict) else (lambda k: getattr(args, k, None))
    check(teacher_id, subject=get("subject"), topic_id=get("topic_id"), question_id=get("question_id"),
          question_ids=get("question_ids") or ())


def visible(teacher_id: int | None, subjects: list[dict]) -> list[dict]:
    """Filter a subject list (service.list_subjects) to the teacher's own courses."""
    return subjects if teacher_id is None else [s for s in subjects if s.get("created_by") == teacher_id]
