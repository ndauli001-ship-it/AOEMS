from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import *
from .programmes import fill, check_enrolment, check_offering
from .deps import admin, db, log, ready

router = APIRouter(prefix="/api")

class FacultyIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
class DepartmentIn(FacultyIn):
    faculty_id: int
    hod_id: int
class ProgrammeIn(FacultyIn):
    level: Literal["Certificate", "Diploma", "Bachelor", "Masters", "PhD"]
    department_id: int
class CourseIn(FacultyIn):
    code: str = Field(min_length=2, max_length=20)
    credits: int = Field(ge=1, le=60)
    department_id: int
class OfferingIn(BaseModel):
    course_id: int
    programme_id: int
    academic_year: str = Field(pattern=r"^\d{4}/\d{4}$")
    semester: int = Field(ge=1, le=3)
    year_of_study: int = Field(ge=1, le=7)
class EnrolIn(BaseModel):
    offering_id: int
    student_id: int
class AllocateIn(BaseModel):
    offering_id: int
    lecturer_id: int

row = lambda o: {c.name: getattr(o, c.name) for c in o.__table__.columns}

def require(s, model, key, role=None):
    obj = s.get(model, key)
    if not obj or (role and (obj.role != role or not obj.active)):
        raise HTTPException(422, f"Choose a valid {role or model.__name__.lower()}")
    return obj

def save(s, user, obj):
    try:
        s.add(obj); s.flush()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "That record already exists or refers to a missing one")
    log(s, user.id, "created", obj.__tablename__); s.commit()
    return row(obj)

def register(path, model, schema):
    def create(d: schema, a=Depends(admin), s=Depends(db)):
        data = d.model_dump()
        if "hod_id" in data: require(s, User, data["hod_id"], "hod")
        if "student_id" in data: require(s, User, data["student_id"], "student")
        for key, ref in (("faculty_id", Faculty), ("department_id", Department), ("course_id", Course),
                         ("programme_id", Programme), ("offering_id", Offering)):
            if key in data: require(s, ref, data[key])
        if model is Offering:
            check_offering(s, data["course_id"], data["programme_id"])
        if model is Enrolment:
            check_enrolment(s, data["offering_id"], data["student_id"])
        made = save(s, a, model(**data))
        if model is Offering and fill(s, s.get(Offering, made["id"])):
            s.commit()
        return made
    def listing(_=Depends(admin), s=Depends(db)):
        return [row(o) for o in s.scalars(select(model))]
    router.post("/" + path, status_code=201)(create)
    router.get("/" + path)(listing)

for spec in (("faculties", Faculty, FacultyIn), ("departments", Department, DepartmentIn),
             ("programmes", Programme, ProgrammeIn), ("courses", Course, CourseIn),
             ("offerings", Offering, OfferingIn), ("enrolments", Enrolment, EnrolIn)):
    register(*spec)

def scoped(s, u):
    q = select(Offering, Course).join(Course, Course.id == Offering.course_id)
    if u.role == "hod":
        q = q.join(Department, Department.id == Course.department_id).where(Department.hod_id == u.id)
    elif u.role == "lecturer":
        q = q.join(Allocation, Allocation.offering_id == Offering.id).where(Allocation.lecturer_id == u.id)
    elif u.role == "student":
        q = q.join(Enrolment, Enrolment.offering_id == Offering.id).where(Enrolment.student_id == u.id)
    return q

def names(s, model, column, offering):
    q = select(User.name).join(model, getattr(model, column) == User.id).where(model.offering_id == offering)
    return list(s.scalars(q))

@router.get("/my/offerings")
def mine(u=Depends(ready), s=Depends(db)):
    reg = dict(s.execute(select(Profile.user_id, Profile.reg_no)).all())
    def roll(oid):
        q = select(User).join(Enrolment, Enrolment.student_id == User.id).where(Enrolment.offering_id == oid).order_by(User.name)
        return [{"id": x.id, "name": x.name, "reg_no": reg.get(x.id, "")} for x in s.scalars(q)]
    settings = {x.key: x.value for x in s.scalars(select(Setting).where(Setting.key.in_(["current_year", "current_semester"])))}
    year, term = settings.get("current_year"), settings.get("current_semester")
    def staff(oid):
        q = select(User).join(Allocation, Allocation.lecturer_id == User.id).where(Allocation.offering_id == oid)
        return [{"id": x.id, "name": x.name} for x in s.scalars(q)]
    return [{"year": o.academic_year, "semester": o.semester, "staff": staff(o.id), "current": (not year or o.academic_year == year) and (not term or str(o.semester) == term), "roll": [] if u.role == "student" else roll(o.id), "id": o.id, "label": f"{c.code} {c.name}, {o.academic_year} semester {o.semester}",
             "lecturers": names(s, Allocation, "lecturer_id", o.id),
             "students": None if u.role == "student" else names(s, Enrolment, "student_id", o.id)}
            for o, c in s.execute(scoped(s, u))]

@router.get("/lecturers")
def lecturers(u=Depends(ready), s=Depends(db)):
    if u.role not in ("admin", "hod"):
        raise HTTPException(403, "Not allowed")
    q = select(User).where(User.role == "lecturer", User.active)
    return [{"id": x.id, "name": x.name} for x in s.scalars(q)]

@router.post("/allocations", status_code=201)
def allocate(d: AllocateIn, u=Depends(ready), s=Depends(db)):
    if u.role not in ("admin", "hod") or d.offering_id not in [o.id for o, _ in s.execute(scoped(s, u))]:
        raise HTTPException(403, "This course offering is outside your department")
    require(s, User, d.lecturer_id, "lecturer")
    return save(s, u, Allocation(**d.model_dump()))
