import os, re, secrets
from fastapi import HTTPException
from sqlalchemy import select
from .db import Profile, Setting

def temp_password():
    value = os.getenv("TEMP_PASSWORD") or "123456"
    return f"{secrets.randbelow(10**6):06d}" if value == "random" else value

def number(s, role, value, uid=None):
    """Checks a registration number or staff ID against the institution's format (A = letter, # = digit)."""
    value = value.strip().upper()
    if role == "admin" and not value:
        return ""
    key, default = ("student_format", "AAA/####/####") if role == "student" else ("staff_format", "STF/####")
    row = s.get(Setting, key)
    fmt = (row.value if row and row.value else default).upper()[:20]
    # a whole segment of A's means letters; any other text (e.g. STF) must be typed exactly; # is a digit
    pattern = "/".join(f"[A-Z]{{{len(part)}}}" if part and set(part) == {"A"} else "".join(r"\d" if c == "#" else re.escape(c) for c in part)
                       for part in fmt.split("/"))
    if not re.fullmatch(pattern, value):
        raise HTTPException(422, f"{'Registration number' if role == 'student' else 'Staff ID'} must look like {fmt}")
    if s.scalar(select(Profile.user_id).where(Profile.reg_no == value, Profile.user_id != (uid or 0))):
        raise HTTPException(409, f"{value} is already used")
    return value

def first_password(name):
    """A new account starts with the owner's last name in capitals; it must be changed at first sign-in."""
    return os.getenv("INITIAL_PASSWORD") or name.split()[-1].upper()
