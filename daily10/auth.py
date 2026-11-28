"""
Teacher accounts (college faculty or private tutors): email + password, and login tokens.

Passwords are hashed with scrypt (Python standard library, memory-hard) and a random salt.
Login returns a random token; the database stores only its SHA-256, and tokens expire after
TOKEN_DAYS. Anyone can sign up as a teacher: each teacher manages only their own courses
(access.py), and students join a course only through its invite link. An institution can still
limit sign-up to its staff by setting a sign-up code (STUDY_ADMIN_KEY).

Password guessing is limited: FAILS_PER_EMAIL wrong passwords per account and FAILS_PER_IP per
client IP per WINDOW_MINUTES; a successful login resets the account's count. An unknown email
costs the same scrypt work as a known one, so timing doesn't reveal who has an account.
"""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select

from daily10 import db, ratelimit
from daily10.db import Faculty, FacultyToken

TOKEN_DAYS = 7
MIN_PASSWORD = 10
FAILS_PER_EMAIL = 5
FAILS_PER_IP = 30
WINDOW_MINUTES = 15
_SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)
_DUMMY_HASH = None


class AuthError(PermissionError):
    pass


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def invite_code() -> str | None:
    return os.getenv("STUDY_ADMIN_KEY") or None


def any_faculty() -> bool:
    with db.session() as s:
        return bool(s.scalar(select(func.count()).select_from(Faculty)))


def register(name: str, email: str, password: str, invite: str | None, department: str = "") -> Faculty:
    expected = invite_code()
    if expected and not hmac.compare_digest(invite or "", expected):
        raise AuthError("Wrong teacher sign-up code.")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters.")
    email = email.strip().lower()
    with db.session() as s:
        if s.scalar(select(Faculty).where(Faculty.email == email)):
            raise ValueError("An account with this email already exists.")
        f = Faculty(name=name.strip(), email=email, password_hash=hash_password(password), department=department)
        s.add(f)
        s.commit()
        return f


def login(email: str, password: str, ip: str | None = None) -> tuple[str, Faculty]:
    global _DUMMY_HASH
    email = email.strip().lower()
    ratelimit.check(f"faculty-login:{email}", FAILS_PER_EMAIL, WINDOW_MINUTES)
    if ip:
        ratelimit.check(f"faculty-login-ip:{ip}", FAILS_PER_IP, WINDOW_MINUTES)
    with db.session() as s:
        f = s.scalar(select(Faculty).where(Faculty.email == email))
        if f is None:
            _DUMMY_HASH = _DUMMY_HASH or hash_password(secrets.token_hex(8))
            verify_password(password, _DUMMY_HASH)          # same work as a real check
        # Same error either way, so the response doesn't reveal which emails have accounts.
        if f is None or not verify_password(password, f.password_hash):
            ratelimit.record(f"faculty-login:{email}")
            if ip:
                ratelimit.record(f"faculty-login-ip:{ip}")
            raise AuthError("Wrong email or password.")
        ratelimit.clear(f"faculty-login:{email}")
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        s.execute(delete(FacultyToken).where(FacultyToken.faculty_id == f.id, FacultyToken.expires_at < now))
        s.add(FacultyToken(faculty_id=f.id, token_hash=_token_hash(token), expires_at=now + timedelta(days=TOKEN_DAYS)))
        s.commit()
        return token, f


def faculty_for_token(token: str) -> Faculty | None:
    with db.session() as s:
        row = s.scalar(select(FacultyToken).where(FacultyToken.token_hash == _token_hash(token)))
        if row is None:
            return None
        expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        if expires < datetime.now(timezone.utc):
            return None
        return s.get(Faculty, row.faculty_id)


def logout(token: str) -> None:
    with db.session() as s:
        s.execute(delete(FacultyToken).where(FacultyToken.token_hash == _token_hash(token)))
        s.commit()


# --- Own account ---------------------------------------------------------------

def _revoke(s, faculty_id: int, keep_hash: str | None = None) -> None:
    stmt = delete(FacultyToken).where(FacultyToken.faculty_id == faculty_id)
    if keep_hash:
        stmt = stmt.where(FacultyToken.token_hash != keep_hash)
    s.execute(stmt)


def change_password(faculty_id: int, current: str, new: str, keep_token: str | None = None) -> None:
    """Change one's own password; other devices are signed out."""
    if len(new) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters.")
    with db.session() as s:
        f = s.get(Faculty, faculty_id)
        if f is None or not verify_password(current, f.password_hash):
            raise AuthError("Your current password is wrong.")
        if verify_password(new, f.password_hash):
            raise ValueError("Choose a password different from the current one.")
        f.password_hash = hash_password(new)
        _revoke(s, f.id, _token_hash(keep_token) if keep_token else None)
        s.commit()
