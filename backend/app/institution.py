import base64, os
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import *
from .ids import number
from .deps import admin, db, log, ready

router = APIRouter(prefix="/api")

class Institution(BaseModel):
    name: str = Field("", max_length=150)
    motto: str = Field("", max_length=200)
    address: str = Field("", max_length=200)
    location: str = Field("", max_length=200)
    phone: str = Field("", max_length=50)
    email: str = Field("", max_length=150)
    website: str = Field("", max_length=150)
    regulations: str = Field("", max_length=4000)
    academic_years: str = Field("", max_length=300)  # comma separated
    current_year: str = Field("", max_length=9)
    current_semester: str = Field("", max_length=1)
    student_format: str = Field("", max_length=20)
    staff_format: str = Field("", max_length=20)
    ca_plan_approval: str = Field("", max_length=3)
    camera_monitoring: str = Field("", max_length=3)
    reading_minutes: str = Field("", max_length=2)

class Account(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: Literal["admin", "hod", "lecturer", "student"]
    reg_no: str = Field("", max_length=20)

def institution(s):
    data = {x.key: x.value for x in s.scalars(select(Setting))}
    data.setdefault("name", os.getenv("UNIVERSITY_NAME", ""))
    data.setdefault("address", os.getenv("UNIVERSITY_ADDRESS", ""))
    return data

@router.get("/public/institution")
def public(s=Depends(db)):
    return institution(s)

@router.put("/institution")
def update(d: Institution, u=Depends(admin), s=Depends(db)):
    for key, value in d.model_dump().items():
        s.merge(Setting(key=key, value=value.strip()))
    log(s, u.id, "settings_changed", "institution"); s.commit()
    return {}

@router.post("/institution/logo")
def logo(file: UploadFile, u=Depends(admin), s=Depends(db)):
    data = file.file.read(300_001)
    kind = "png" if data.startswith(b"\x89PNG") else "jpeg" if data.startswith(b"\xff\xd8\xff") else None
    if not kind or len(data) > 300_000:
        raise HTTPException(422, "Upload a PNG or JPG logo of up to 300 KB")
    s.merge(Setting(key="logo", value=f"data:image/{kind};base64,{base64.b64encode(data).decode()}"))
    log(s, u.id, "settings_changed", "logo"); s.commit()
    return {}

@router.get("/profiles")
def profiles(_=Depends(admin), s=Depends(db)):
    return {p.user_id: p.reg_no for p in s.scalars(select(Profile))}

@router.put("/users/{uid}")
def edit(uid: int, d: Account, a=Depends(admin), s=Depends(db)):
    u = s.get(User, uid)
    if not u:
        raise HTTPException(404, "Account not found")
    if d.role != u.role:
        linked = any(s.scalar(select(m).where(c == uid).limit(1)) for m, c in
                     ((Allocation, Allocation.lecturer_id), (Enrolment, Enrolment.student_id), (Department, Department.hod_id)))
        if linked or uid == a.id:
            raise HTTPException(409, "This role cannot be changed while the account has courses or a department")
    reg = number(s, d.role, d.reg_no, uid)
    u.name, u.email, u.role = d.name, d.email.lower(), d.role
    try:
        p = s.get(Profile, uid)
        if reg:
            s.merge(Profile(user_id=uid, reg_no=reg))
        elif p:
            s.delete(p)
        log(s, a.id, "account_edited", f"user:{uid} role:{d.role}"); s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "That email or registration number is already used")
    return {}

@router.get("/my/profile")
def mine(u=Depends(ready), s=Depends(db)):
    p = s.get(Profile, u.id)
    place = s.get(StudentProgramme, u.id)
    programme = s.get(Programme, place.programme_id) if place else None
    year = s.get(Setting, "current_year")
    return {"reg_no": p.reg_no if p else "", "programme": f"{programme.name} (Year {place.year_of_study})" if programme else "",
            "department": s.get(Department, programme.department_id).name if programme else "", "year": year.value if year else ""}

@router.post("/institution/slides")
def add_slide(file: UploadFile, u=Depends(admin), s=Depends(db)):
    data = file.file.read(700_001)
    kind = "png" if data.startswith(b"\x89PNG") else "jpeg" if data.startswith(b"\xff\xd8\xff") else None
    free = next((i for i in range(1, 6) if not s.get(Setting, f"slide{i}")), None)
    if not kind or len(data) > 700_000 or not free:
        raise HTTPException(422, "Upload PNG or JPG up to 700 KB, at most 5 slides")
    s.add(Setting(key=f"slide{free}", value=f"data:image/{kind};base64,{base64.b64encode(data).decode()}"))
    log(s, u.id, "settings_changed", f"slide{free}"); s.commit()
    return {}

@router.delete("/institution/slides/{n}")
def remove_slide(n: int, u=Depends(admin), s=Depends(db)):
    row = s.get(Setting, f"slide{n}")
    if row:
        s.delete(row); log(s, u.id, "settings_changed", f"removed slide{n}"); s.commit()
    return {}
