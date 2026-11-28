"""
Daily 10 REST API, mounted under /study.

Faculty endpoints (create subjects, upload notes and papers, generate and approve questions)
need a faculty login (cookie or Bearer token) or the X-Admin-Key header. Student endpoints
(/students/me/...) need the session a student gets by signing in with their college email.
How sessions travel (httpOnly cookies, CSRF header, Bearer tokens): see web_session.py.
"""

import hmac
import logging
import os
import tempfile
from datetime import date

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from daily10 import access, auth, config, content, insights, ratelimit, service, student_auth
from daily10.web_session import (
    FACULTY_COOKIE,
    STUDENT_COOKIE,
    clear_session,
    client_ip,
    credential,
    resolve,
    set_session,
    user_agent,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/study", tags=["Daily 10"])


def require_admin(request: Request, x_admin_key: str | None = Header(default=None)) -> int | None:
    """
    Who is calling a teacher endpoint: the teacher's id from their login (cookie or Bearer token),
    or None for a trusted script sending STUDY_ADMIN_KEY as X-Admin-Key. There is no open
    "first setup" mode: anyone can sign up as a teacher, so setup starts with signing up.
    What each teacher may touch is checked per course by the dependencies below (access.py).
    """
    key = auth.invite_code()
    if key and x_admin_key and hmac.compare_digest(x_admin_key, key):
        return None
    f = resolve(request, FACULTY_COOKIE, auth.faculty_for_token, "Your session has expired. Please log in again.")
    if f:
        return f.id
    raise HTTPException(status_code=401, detail="Teachers only: please log in.")


def _guard(teacher_id: int | None, **what) -> None:
    try:
        access.check(teacher_id, **what)
    except access.NotYours as e:
        raise HTTPException(status_code=404, detail=str(e))


# Each teacher manages only their own courses. FastAPI fills these from the path parameter of
# the same name, so a route only has to declare which kind of thing it touches.
def own_subject(code: str, teacher: int | None = Depends(require_admin)) -> int | None:
    _guard(teacher, subject=code)
    return teacher


def own_topic(topic_id: int, teacher: int | None = Depends(require_admin)) -> int | None:
    _guard(teacher, topic_id=topic_id)
    return teacher


def own_question(question_id: int, teacher: int | None = Depends(require_admin)) -> int | None:
    _guard(teacher, question_id=question_id)
    return teacher


def own_past(past_id: int, teacher: int | None = Depends(require_admin)) -> int | None:
    _guard(teacher, past_id=past_id)
    return teacher


def _not_found(e: Exception):
    raise HTTPException(status_code=404, detail=str(e))


def _too_many(e: ratelimit.RateLimited):
    raise HTTPException(status_code=429, detail=str(e), headers={"retry-after": str(e.retry_after)})


# --- Faculty accounts ------------------------------------------------------------------------

class FacultyRegisterIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(..., min_length=auth.MIN_PASSWORD, max_length=200)
    department: str = Field("", max_length=64)
    invite_code: str | None = Field(None, max_length=200)
    return_token: bool = False


class FacultyLoginIn(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., max_length=200)
    return_token: bool = Field(False, description="Also return the token (MCP / scripts); browsers use the cookie")


def _faculty_out(f) -> dict:
    return {"id": f.id, "name": f.name, "email": f.email, "department": f.department}


def _faculty_session(response: Response, token: str, f, return_token: bool) -> dict:
    set_session(response, FACULTY_COOKIE, token)
    return {"faculty": _faculty_out(f), **({"token": token} if return_token else {})}


@router.get("/faculty/signup")
def signup_info():
    """Whether teacher sign-up needs a code (only if the institution set STUDY_ADMIN_KEY)."""
    return {"code_required": auth.invite_code() is not None}


@router.post("/faculty/register")
def faculty_register(body: FacultyRegisterIn, request: Request, response: Response):
    try:
        auth.register(body.name, body.email, body.password, body.invite_code, body.department)
        token, f = auth.login(body.email, body.password, client_ip(request))
    except ratelimit.RateLimited as e:
        _too_many(e)
    except auth.AuthError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return _faculty_session(response, token, f, body.return_token)


@router.post("/faculty/login")
def faculty_login(body: FacultyLoginIn, request: Request, response: Response):
    try:
        token, f = auth.login(body.email, body.password, client_ip(request))
    except ratelimit.RateLimited as e:
        _too_many(e)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return _faculty_session(response, token, f, body.return_token)


@router.get("/faculty/me")
def faculty_me(request: Request):
    f = resolve(request, FACULTY_COOKIE, auth.faculty_for_token, "Your session has expired. Please log in again.")
    if f is None:
        raise HTTPException(status_code=401, detail="Not logged in.")
    return _faculty_out(f)


@router.post("/faculty/logout")
def faculty_logout(request: Request, response: Response):
    token, _ = credential(request, FACULTY_COOKIE)
    if token:
        auth.logout(token)
    clear_session(response, FACULTY_COOKIE)
    return {"ok": True}


class PasswordChangeIn(BaseModel):
    current_password: str = Field(..., max_length=200)
    new_password: str = Field(..., min_length=auth.MIN_PASSWORD, max_length=200)


@router.post("/faculty/me/password")
def faculty_change_password(body: PasswordChangeIn, request: Request):
    f = resolve(request, FACULTY_COOKIE, auth.faculty_for_token, "Your session has expired. Please log in again.")
    if f is None:
        raise HTTPException(status_code=401, detail="Not logged in.")
    token, _ = credential(request, FACULTY_COOKIE)
    try:
        auth.change_password(f.id, body.current_password, body.new_password, keep_token=token)
    except auth.AuthError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"ok": True}


# --- Faculty: content ------------------------------------------------------------------------

class SubjectIn(BaseModel):
    code: str = Field("", max_length=32, description="Optional: made from the name when empty")
    name: str = Field(..., min_length=2, max_length=200)
    department: str = ""
    semester: int = 0
    exam_date: date | None = None


@router.post("/subjects")
def create_subject(body: SubjectIn, teacher: int | None = Depends(require_admin)):
    try:
        s = service.create_subject(body.code, body.name, body.department, body.semester,
                                   created_by=teacher, exam_date=body.exam_date)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"code": s.code, "name": s.name}


def _invite_out(code: str, invite: str) -> dict:
    return {"code": code.upper(), "invite_code": invite, "url": f"{config.app_origin()}/join/{invite}"}


@router.get("/subjects/{code}/invite")
def get_invite(code: str, _: int | None = Depends(own_subject)):
    """The course's join link, to share with students (WhatsApp, email, the board)."""
    try:
        return _invite_out(code, service.invite_code(code))
    except service.NotFound as e:
        _not_found(e)


@router.post("/subjects/{code}/invite/reset")
def reset_invite(code: str, _: int | None = Depends(own_subject)):
    """A new join link; the old one stops working. Students already in the course stay in."""
    try:
        return _invite_out(code, service.invite_code(code, reset=True))
    except service.NotFound as e:
        _not_found(e)


class SubjectPatch(BaseModel):
    exam_date: date | None = None
    question_marks: list[int] | None = Field(None, description="e.g. [6, 8, 10]; questions generated from now on")


@router.patch("/subjects/{code}", dependencies=[Depends(own_subject)])
def update_subject(code: str, body: SubjectPatch):
    """Change only the fields sent: the exam date for everyone (null clears it: students pick their
    own) and the marks the course's questions are set for."""
    try:
        out = {"code": code.upper()}
        if "exam_date" in body.model_fields_set:
            out |= service.set_subject_exam_date(code, body.exam_date)
        if body.question_marks is not None:
            out |= service.set_question_marks(code, body.question_marks)
        return out
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/subjects/{code}/insights", dependencies=[Depends(own_subject)])
def class_insights(code: str):
    """How the class is doing, led by a short list of actions."""
    try:
        return insights.class_insights(code)
    except service.NotFound as e:
        _not_found(e)


@router.get("/subjects")
def subjects(teacher: int | None = Depends(require_admin)):
    """The teacher's own courses (students find a course only through its invite link)."""
    return access.visible(teacher, service.list_subjects())


async def _texts(files: list[UploadFile]) -> list[tuple[str, str]]:
    """
    (name, text) per document. Images sent together (photos of pages, screenshots) are read in
    the order sent and joined into one document, so 12 photos of a chapter make one set of notes.
    """
    from daily10 import vision

    out: list[tuple[str, str]] = []
    pages: list[tuple[str, str]] = []

    def flush():
        if pages:
            first = pages[0][0]
            name = first if len(pages) == 1 else f"{first} + {len(pages) - 1} more page{'s' if len(pages) > 2 else ''}"
            out.append((name, "\n\n".join(t for _, t in pages)))
            pages.clear()

    for f in files:
        name = f.filename or "upload"
        suffix = os.path.splitext(name)[1]
        with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
            tmp.write(await f.read())
            tmp.flush()
            try:
                text = content.read_file(tmp.name)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=f"{name}: {e}")
        if not text.strip():
            raise HTTPException(status_code=422, detail=f"No readable text in {name}.")
        if suffix.lower().lstrip(".") in vision.IMAGE_TYPES:
            pages.append((name, text))
        else:
            flush()
            out.append((name, text))
    flush()
    return out


@router.post("/subjects/{code}/notes", dependencies=[Depends(own_subject)])
async def upload_notes(code: str, files: list[UploadFile] = File(...)):
    try:
        return {"topics_added": service.add_notes(code, await _texts(files))}
    except service.NotFound as e:
        _not_found(e)


@router.post("/subjects/{code}/syllabus", dependencies=[Depends(own_subject)])
async def upload_syllabus(code: str, files: list[UploadFile] = File(...), replace: bool = Form(default=False)):
    """A syllabus (PDF, photos or screenshots) becomes daily topics, one per syllabus item. They have
    no notes yet: Generate writes them (labelled as written by AI) and then the questions."""
    from daily10.llm import get_json_llm

    text = "\n\n".join(t for _, t in await _texts(files))
    try:
        return service.add_syllabus(code, text, get_json_llm(), replace=replace)
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/subjects/{code}/past-papers", dependencies=[Depends(own_subject)])
async def upload_past_paper(code: str, file: UploadFile | None = File(default=None),
                            files: list[UploadFile] | None = File(default=None), year: int | None = Form(default=None)):
    """One paper: a document, or photos/screenshots of its pages (read in order, as one paper)."""
    uploads = [f for f in [file, *(files or [])] if f is not None]
    if not uploads:
        raise HTTPException(status_code=422, detail="Add the paper as a file or as photos of its pages.")
    docs = await _texts(uploads)
    name = docs[0][0]
    text = "\n\n".join(t for _, t in docs)
    try:
        n = service.add_past_paper(code, text, year or content.year_from_name(name))
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"questions_found": n}


@router.post("/subjects/{code}/generate", dependencies=[Depends(own_subject)])
def generate(code: str, limit: int | None = None):
    from daily10 import config
    from daily10.llm import get_json_llm

    try:
        llm = get_json_llm()
        # A second model family checks questions on AI-written notes before they go live.
        judge = get_json_llm(models=[config.JUDGE_MODEL, *config.FALLBACK_MODELS])
        stats = service.generate_questions(code, llm, limit=limit, judge_llm=judge)
        # Past exam questions get their model answers in the same run.
        return stats | service.generate_model_answers(code, llm, limit=limit)
    except service.NotFound as e:
        _not_found(e)


@router.get("/subjects/{code}/students/{student_id}", dependencies=[Depends(own_subject)])
def student_detail(code: str, student_id: int):
    """One student's plan, activity and topics in this subject, for their faculty or mentor."""
    try:
        return insights.student_detail(code, student_id)
    except service.NotFound as e:
        _not_found(e)


@router.post("/subjects/{code}/model-answers/generate", dependencies=[Depends(own_subject)])
def generate_model_answers(code: str, limit: int | None = None):
    """Write model answers (drafts) for past exam questions that don't have one yet."""
    from daily10.llm import get_json_llm

    try:
        return service.generate_model_answers(code, get_json_llm(), limit=limit)
    except service.NotFound as e:
        _not_found(e)


@router.get("/subjects/{code}/model-answers", dependencies=[Depends(own_subject)])
def model_answers(code: str, status: str | None = None):
    """Past exam questions with their model answers, for faculty review."""
    try:
        return service.list_model_answers(code, status)
    except service.NotFound as e:
        _not_found(e)


class ModelAnswerReviewIn(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|draft)$")
    answer: dict | None = None


@router.post("/past-questions/{past_id}/model-answer", dependencies=[Depends(own_past)])
def review_model_answer(past_id: int, body: ModelAnswerReviewIn):
    from pydantic import ValidationError

    try:
        return service.review_model_answer(past_id, body.status, body.answer)
    except service.NotFound as e:
        _not_found(e)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=f"That answer isn't in the right shape: {e.errors()[0]['msg']}")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/past-questions/{past_id}/model-answer/regenerate", dependencies=[Depends(own_past)])
def regenerate_model_answer(past_id: int):
    from daily10.llm import get_json_llm

    try:
        return service.regenerate_model_answer(past_id, get_json_llm())
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/subjects/{code}/check", dependencies=[Depends(own_subject)])
def check(code: str):
    """Independent AI check of draft questions: flags risky ones for faculty to review first."""
    from daily10 import config
    from daily10.llm import get_json_llm

    try:
        return service.check_questions(code, get_json_llm(models=[config.JUDGE_MODEL, *config.FALLBACK_MODELS]))
    except service.NotFound as e:
        _not_found(e)


@router.get("/subjects/{code}/topics", dependencies=[Depends(own_subject)])
def topics(code: str):
    try:
        return service.topic_overview(code)
    except service.NotFound as e:
        _not_found(e)


@router.get("/subjects/{code}/questions", dependencies=[Depends(own_subject)])
def questions(code: str, status: str | None = None, reported: bool = False):
    try:
        out = service.list_questions(code, status)
    except service.NotFound as e:
        _not_found(e)
    return [q for q in out if q["reports"]] if reported else out


class BulkStatusIn(BaseModel):
    question_ids: list[int] = Field(..., max_length=500)
    status: str = Field(..., pattern="^(approved|rejected|draft)$")


@router.post("/questions/status")
def set_statuses(body: BulkStatusIn, teacher: int | None = Depends(require_admin)):
    """Several questions at once (and undo: set them back to draft)."""
    _guard(teacher, question_ids=body.question_ids)
    return {"changed": service.set_question_statuses(body.question_ids, body.status)}


@router.post("/subjects/{code}/approve-checked", dependencies=[Depends(own_subject)])
def approve_checked(code: str, topic_id: int | None = None):
    """Approve every unreported draft that passed the AI check. Returns their ids, for undo."""
    try:
        return {"approved": service.approve_checked(code, topic_id)}
    except service.NotFound as e:
        _not_found(e)


class TopicPatch(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


@router.patch("/topics/{topic_id}", dependencies=[Depends(own_topic)])
def rename_topic(topic_id: int, body: TopicPatch):
    try:
        return service.rename_topic(topic_id, body.title)
    except service.NotFound as e:
        _not_found(e)


@router.get("/topics/{topic_id}/preview", dependencies=[Depends(own_topic)])
def preview_topic(topic_id: int):
    """The topic as students see it: card and approved questions."""
    try:
        return service.topic_preview(topic_id)
    except service.NotFound as e:
        _not_found(e)


class StatusIn(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|draft)$")
    reason: str = ""


@router.post("/questions/{question_id}/status", dependencies=[Depends(own_question)])
def set_status(question_id: int, body: StatusIn):
    try:
        service.set_question_status(question_id, body.status, body.reason)
    except service.NotFound as e:
        _not_found(e)
    return {"ok": True}


class LevelIn(BaseModel):
    level: str = Field(..., pattern="^(warmup|core|exam)$")


@router.post("/questions/{question_id}/level", dependencies=[Depends(own_question)])
def set_level(question_id: int, body: LevelIn):
    try:
        return service.set_question_level(question_id, body.level)
    except service.NotFound as e:
        _not_found(e)


@router.get("/subjects/{code}/explanations", dependencies=[Depends(own_subject)])
def explanations(code: str, status: str | None = None):
    """Topics' "explain simply" layers (plain explanation, analogy, glossary) for faculty review."""
    try:
        return service.list_explanations(code, status)
    except service.NotFound as e:
        _not_found(e)


class GlossaryIn(BaseModel):
    term: str = Field(..., min_length=1, max_length=120)
    meaning: str = Field(..., min_length=1, max_length=400)


class ExplanationIn(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|draft)$")
    simple_explanation: str | None = Field(None, max_length=2000)
    analogy: str | None = Field(None, max_length=1000)
    glossary: list[GlossaryIn] | None = Field(None, max_length=12)


@router.post("/topics/{topic_id}/explanation", dependencies=[Depends(own_topic)])
def review_explanation(topic_id: int, body: ExplanationIn):
    changes = body.model_dump(exclude={"status"}, exclude_none=True)
    try:
        return service.review_explanation(topic_id, body.status, changes)
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# --- Students --------------------------------------------------------------------------------
# Students sign up and log in with their college email and a password (daily10/student_auth.py);
# every /students/me request carries the session from that login (cookie or Bearer token).

def current_student(request: Request) -> str:
    """The signed-in student's internal code, from the session cookie or a Bearer token."""
    student = resolve(request, STUDENT_COOKIE, student_auth.student_for_token, "Please sign in again.")
    if student is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return student.code


TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class RegisterIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=200)
    notify_time: str = Field("19:00", pattern=TIME)
    return_token: bool = Field(False, description="Also return the token (native apps); browsers use the cookie")


class LoginIn(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=200)
    return_token: bool = False


def _student_session(response: Response, token: str, student, return_token: bool) -> dict:
    set_session(response, STUDENT_COOKIE, token)
    return {"needs_profile": student_auth.needs_profile(student), "student": service.student_profile(student.code),
            **({"token": token} if return_token else {})}


def _auth_errors(fn, unauthorized: int = 401):
    try:
        return fn()
    except ratelimit.RateLimited as e:
        _too_many(e)
    except student_auth.AuthError as e:
        raise HTTPException(status_code=unauthorized, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/students/auth/register")
def register(body: RegisterIn, request: Request, response: Response):
    token, student = _auth_errors(lambda: student_auth.register(
        body.email, body.password, body.name, body.notify_time, client_ip(request), user_agent(request)), 403)
    return _student_session(response, token, student, body.return_token)


@router.post("/students/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    token, student = _auth_errors(lambda: student_auth.login(body.email, body.password, client_ip(request),
                                                             user_agent(request)))
    return _student_session(response, token, student, body.return_token)


class ForgotIn(BaseModel):
    email: str = Field(..., max_length=254)


@router.post("/students/auth/forgot-password")
def forgot_password(body: ForgotIn, request: Request):
    """Emails a reset link if the account exists. Same reply either way."""
    try:
        return _auth_errors(lambda: student_auth.request_password_reset(body.email, client_ip(request)), 403)
    except HTTPException:
        raise
    except Exception as e:  # SMTP failure
        log.error(f"Sending password-reset email failed: {e}")
        raise HTTPException(status_code=503, detail="Couldn't send the email. Try again in a minute.")


class ResetIn(BaseModel):
    token: str = Field(..., max_length=200)
    password: str = Field(..., max_length=200)


@router.post("/students/auth/reset-password")
def reset_password(body: ResetIn, request: Request, response: Response):
    token, student = _auth_errors(lambda: student_auth.reset_password(body.token, body.password, user_agent(request)), 400)
    return _student_session(response, token, student, False)


class PasswordIn(BaseModel):
    current_password: str = Field(..., max_length=200)
    new_password: str = Field(..., max_length=200)


@router.post("/students/me/password")
def change_password(body: PasswordIn, code: str = Depends(current_student)):
    student = service.get_student(code)
    _auth_errors(lambda: student_auth.change_password(student.id, body.current_password, body.new_password), 403)
    return {"ok": True}


class LogoutIn(BaseModel):
    everywhere: bool = False


@router.post("/students/auth/logout")
def student_logout(request: Request, response: Response, body: LogoutIn | None = None):
    token, _ = credential(request, STUDENT_COOKIE)
    if token:
        student_auth.logout(token, everywhere=bool(body and body.everywhere))
    clear_session(response, STUDENT_COOKIE)
    return {"ok": True}


@router.get("/join/{invite}")
def invite_info(invite: str):
    """Public: the course behind an invite link, shown before the student signs in and joins."""
    try:
        return service.course_for_invite(invite)
    except service.NotFound as e:
        _not_found(e)


class JoinIn(BaseModel):
    invite_code: str = Field(..., min_length=4, max_length=64)
    exam_date: date | None = None   # ignored when the teacher set the course's exam date


@router.post("/students/me/join")
def join(body: JoinIn, request: Request, code: str = Depends(current_student)):
    """Join a course with the teacher's invite code: the only way into a course."""
    key = f"join:{client_ip(request)}"
    try:
        ratelimit.check(key, 20, 60)   # 20 wrong codes an hour: invite codes can't be guessed by trying
        return service.join(code, body.invite_code, body.exam_date)
    except ratelimit.RateLimited as e:
        _too_many(e)
    except service.NotFound as e:
        ratelimit.record(key)
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class EnrollIn(BaseModel):
    subject_code: str
    exam_date: date | None = None   # ignored when the teacher set the course's exam date


@router.post("/students/me/enroll")
def enroll(body: EnrollIn, code: str = Depends(current_student)):
    """Change the exam date of a course the student has already joined."""
    try:
        if not service.is_enrolled(code, body.subject_code):
            raise service.NotFound("Join this course with your teacher's invite link first.")
        service.enroll(code, body.subject_code, body.exam_date)
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"ok": True}


class PrefsIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    notify_time: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    explain_style: str | None = Field(None, pattern="^(simple|direct)$")
    email_reminders: bool | None = None


@router.get("/students/me")
def profile(code: str = Depends(current_student)):
    return service.student_profile(code)


@router.patch("/students/me")
def preferences(body: PrefsIn, code: str = Depends(current_student)):
    name = body.name.strip() if body.name else None
    if body.name is not None and not name:
        raise HTTPException(status_code=422, detail="Enter your name.")
    service.set_preferences(code, notify_time=body.notify_time, name=name, explain_style=body.explain_style,
                            email_reminders=body.email_reminders)
    return {"ok": True}


@router.get("/students/me/today")
def today(code: str = Depends(current_student)):
    return service.today_session(code)


MARKINGS_PER_HOUR = 60        # AI-marked answers per student per hour (each is a model call)
MAX_PHOTO_BYTES = 12_000_000


class AnswerIn(BaseModel):
    question_id: int
    text: str | None = Field(None, max_length=8000, description="The written answer, to be marked")
    covered: list[int] | None = Field(None, description="Self-marking: indexes of the scheme points the answer covered")
    partly: list[int] | None = Field(None, description="Self-marking: points covered only partly")
    retry: bool = Field(False, description="The rewrite after seeing the scheme: marked, but doesn't move the review box")


def _marking_llm(code: str):
    """The marking model, or None (self-marking) once a student is over the hourly limit."""
    from daily10.llm import get_grading_llm

    try:
        ratelimit.hit(f"marking:{code}", MARKINGS_PER_HOUR, 60)
    except ratelimit.RateLimited:
        return None
    return get_grading_llm()


@router.post("/students/me/answers")
def answer(body: AnswerIn, code: str = Depends(current_student)):
    """Mark a written answer point by point (or record the student's own marking)."""
    self_marked = body.covered is not None or body.partly is not None
    if not self_marked and not (body.text or "").strip():
        raise HTTPException(status_code=422, detail="Write your answer first (or mark it yourself).")
    try:
        return service.submit_answer(code, body.question_id, body.text, retry=body.retry,
                                     llm=None if self_marked else _marking_llm(code),
                                     covered=body.covered, partly=body.partly)
    except service.NotFound as e:
        _not_found(e)


@router.post("/students/me/answers/photo")
async def answer_photo(question_id: int = Form(...), retry: bool = Form(False), file: UploadFile = File(...),
                       code: str = Depends(current_student)):
    """A photo of a handwritten answer: read it, then mark it. Exams are handwritten: practise that way."""
    from daily10 import vision

    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="That photo is too large (12 MB max).")
    try:
        return service.answer_from_photo(code, question_id, data, retry=retry, llm=_marking_llm(code))
    except service.NotFound as e:
        _not_found(e)
    except vision.VisionError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/students/me/questions/{question_id}/last-answer")
def last_answer(question_id: int, code: str = Depends(current_student)):
    """What the student wrote last time, to beat it on a review."""
    return {"answer": service.last_answer(code, question_id)}


@router.post("/students/me/today/test-out")
def test_out(code: str = Depends(current_student)):
    """"I know this, test me": harder questions instead of today's card."""
    try:
        return service.test_out(code)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


class ChooseSubjectIn(BaseModel):
    subject_code: str = Field(..., max_length=32)


@router.post("/students/me/today/subject")
def choose_subject(body: ChooseSubjectIn, code: str = Depends(current_student)):
    """Study this subject today instead of the one the scheduler picked (before starting)."""
    try:
        return service.choose_subject(code, body.subject_code)
    except service.NotFound as e:
        _not_found(e)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


class ExtraIn(BaseModel):
    kind: str = Field(..., pattern="^(topic|mistakes)$")
    subject_code: str | None = Field(None, max_length=32, description="Next topic from this subject (kind=topic)")


@router.post("/students/me/extra")
def extra(body: ExtraIn, code: str = Depends(current_student)):
    """Beyond today's ten minutes: the next topic now, or practise past mistakes."""
    try:
        return service.extra_practice(code, body.kind, subject_code=body.subject_code)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=429, detail=str(e))


class OutlineIn(BaseModel):
    past_question_id: int
    text: str = Field(..., max_length=5000)


@router.post("/students/me/outlines")
def save_outline(body: OutlineIn, code: str = Depends(current_student)):
    """Save a past-exam answer outline (private) and get the topic's key points to compare with."""
    try:
        return service.save_outline(code, body.past_question_id, body.text)
    except service.NotFound as e:
        _not_found(e)


@router.get("/students/me/topics")
def my_topics(code: str = Depends(current_student)):
    """Every topic of the student's subjects, to read again."""
    return service.student_topics(code)


@router.get("/students/me/topics/{topic_id}")
def my_topic(topic_id: int, code: str = Depends(current_student)):
    try:
        return service.student_topic(code, topic_id)
    except service.NotFound as e:
        _not_found(e)


@router.get("/students/me/search")
def my_search(q: str = "", code: str = Depends(current_student)):
    """Search the notes of the student's subjects."""
    return service.search_student_notes(code, q[:200])


@router.get("/students/me/past-papers")
def past_papers(code: str = Depends(current_student)):
    """Past exam questions for the student's subjects, with approved model answers marked."""
    return service.past_papers(code)


@router.get("/students/me/past-papers/{past_id}")
def past_paper(past_id: int, code: str = Depends(current_student)):
    try:
        return service.past_paper(code, past_id)
    except service.NotFound as e:
        _not_found(e)


@router.get("/students/me/progress")
def progress(code: str = Depends(current_student)):
    return service.progress(code)


@router.get("/students/me/home")
def home(code: str = Depends(current_student)):
    """The calm first screen: streak, per-subject progress and a one-line look at today (nothing is built yet)."""
    return {**service.progress(code), "today": service.preview_today(code)}


class ReportIn(BaseModel):
    reason: str = Field("", max_length=200)


@router.post("/questions/{question_id}/report")
def report(question_id: int, body: ReportIn | None = None, code: str = Depends(current_student)):
    """A signed-in student says a question is wrong: faculty see it first; enough reports pull it."""
    student = service.get_student(code)
    try:
        return {"ok": True, **service.report_question(question_id, body.reason if body else "", student_id=student.id)}
    except service.NotFound as e:
        _not_found(e)
