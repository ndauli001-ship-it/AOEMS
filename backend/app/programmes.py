from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from .db import *
from .deps import admin, db, log

router = APIRouter(prefix="/api")

class CurriculumIn(BaseModel):
    programme_id: int
    course_id: int
    year_of_study: int = Field(ge=1, le=7)
    semester: int = Field(ge=1, le=3)

class PlaceIn(BaseModel):
    student_ids: list[int] = Field(min_length=1)
    programme_id: int
    year_of_study: int = Field(ge=1, le=7)

def check_offering(s, course_id, programme_id):
    # programmes without a curriculum yet are not restricted
    if s.scalar(select(Curriculum.course_id).where(Curriculum.programme_id == programme_id).limit(1)) and not s.get(Curriculum, (programme_id, course_id)):
        raise HTTPException(422, "This course is not in that programme's curriculum")

def check_enrolment(s, offering_id, student_id):
    place, offering = s.get(StudentProgramme, student_id), s.get(Offering, offering_id)
    if place and offering and place.programme_id != offering.programme_id:
        raise HTTPException(422, f"{s.get(User, student_id).name} belongs to a different programme")

@router.get("/curriculum")
def curriculum(_=Depends(admin), s=Depends(db)):
    return [{"programme_id": x.programme_id, "course_id": x.course_id, "year_of_study": x.year_of_study, "semester": x.semester}
            for x in s.scalars(select(Curriculum).order_by(Curriculum.year_of_study, Curriculum.semester))]

@router.post("/curriculum", status_code=201)
def add_course(d: CurriculumIn, a=Depends(admin), s=Depends(db)):
    if not s.get(Programme, d.programme_id) or not s.get(Course, d.course_id):
        raise HTTPException(422, "Choose a valid programme and course")
    s.merge(Curriculum(**d.model_dump())); log(s, a.id, "curriculum_added", f"p:{d.programme_id} c:{d.course_id}"); s.commit()
    return {}

@router.delete("/curriculum/{pid}/{cid}")
def remove_course(pid: int, cid: int, a=Depends(admin), s=Depends(db)):
    s.execute(delete(Curriculum).where(Curriculum.programme_id == pid, Curriculum.course_id == cid))
    log(s, a.id, "curriculum_removed", f"p:{pid} c:{cid}"); s.commit()
    return {}

@router.get("/student-programmes")
def places(_=Depends(admin), s=Depends(db)):
    return [{"user_id": x.user_id, "programme_id": x.programme_id, "year_of_study": x.year_of_study} for x in s.scalars(select(StudentProgramme))]

@router.put("/student-programmes")
def place(d: PlaceIn, a=Depends(admin), s=Depends(db)):
    if not s.get(Programme, d.programme_id) or any(not (u := s.get(User, i)) or u.role != "student" for i in d.student_ids):
        raise HTTPException(422, "Choose students and a valid programme")
    for i in set(d.student_ids):
        place_student(s, i, d.programme_id, d.year_of_study)
    log(s, a.id, "students_placed", f"programme:{d.programme_id} count:{len(d.student_ids)}"); s.commit()
    return {}

@router.post("/offerings/{oid}/register-class")
def register_class(oid: int, a=Depends(admin), s=Depends(db)):
    o = s.get(Offering, oid)
    if not o:
        raise HTTPException(404, "Course offering not found")
    q = select(StudentProgramme.user_id).join(User, User.id == StudentProgramme.user_id).where(
        User.active, StudentProgramme.programme_id == o.programme_id, StudentProgramme.year_of_study == o.year_of_study)
    new = [i for i in s.scalars(q) if not s.get(Enrolment, (oid, i))]
    s.add_all(Enrolment(offering_id=oid, student_id=i) for i in new)
    log(s, a.id, "class_registered", f"offering:{oid} count:{len(new)}"); s.commit()
    return {"imported": len(new)}

def fill(s, o):
    """Registers every student of the offering's programme and year. Returns how many were added."""
    if not o:
        return 0
    q = select(StudentProgramme.user_id).join(User, User.id == StudentProgramme.user_id).where(
        User.active, StudentProgramme.programme_id == o.programme_id, StudentProgramme.year_of_study == o.year_of_study)
    new = [i for i in s.scalars(q) if not s.get(Enrolment, (o.id, i))]
    s.add_all(Enrolment(offering_id=o.id, student_id=i) for i in new)
    s.flush()
    return len(new)

def place_student(s, uid, programme_id, year):
    """Puts a student in a programme and registers them for its courses in the current year and semester."""
    if not s.get(Programme, programme_id) or not 1 <= year <= 7:
        raise HTTPException(422, "Choose a programme and year of study")
    s.merge(StudentProgramme(user_id=uid, programme_id=programme_id, year_of_study=year))
    leave_old(s, uid, programme_id)
    q = select(Offering).where(Offering.programme_id == programme_id, Offering.year_of_study == year)
    now_year, term = s.get(Setting, "current_year"), s.get(Setting, "current_semester")
    if now_year and now_year.value:
        q = q.where(Offering.academic_year == now_year.value)
    if term and term.value.isdigit():
        q = q.where(Offering.semester == int(term.value))
    for o in s.scalars(q):
        if not s.get(Enrolment, (o.id, uid)):
            s.add(Enrolment(offering_id=o.id, student_id=uid))
    s.flush()

def leave_old(s, uid, programme_id):
    """Drops courses of other programmes, but never one where the student already has work or results."""
    q = select(Enrolment).join(Offering, Offering.id == Enrolment.offering_id).where(Enrolment.student_id == uid, Offering.programme_id != programme_id)
    for e in s.scalars(q).all():
        work = select(Assessment.id).where(Assessment.offering_id == e.offering_id)
        exams = select(Exam.id).where(Exam.offering_id == e.offering_id)
        sheet = s.get(ResultSheet, e.offering_id)
        if (s.scalar(select(Mark.student_id).where(Mark.student_id == uid, Mark.assessment_id.in_(work)).limit(1))
                or s.scalar(select(Submission.id).where(Submission.student_id == uid, Submission.assessment_id.in_(work)).limit(1))
                or s.scalar(select(Attempt.id).where(Attempt.student_id == uid, Attempt.exam_id.in_(exams)).limit(1))
                or (sheet and any(r["student_id"] == uid for r in sheet.rows))):
            continue
        s.delete(e)
    s.flush()

class CourseHere(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=150)
    credits: int = Field(ge=1, le=60)
    year_of_study: int = Field(ge=1, le=7)
    semester: int = Field(ge=1, le=3)

class Open(BaseModel):
    academic_year: str = Field(pattern=r"^\d{4}/\d{4}$")
    year_of_study: int = Field(ge=1, le=7)
    semester: int = Field(ge=1, le=3)

def put_course(s, programme_id, d):
    """Creates the course if its code is new, then places it in the programme."""
    programme = s.get(Programme, programme_id)
    if not programme:
        raise HTTPException(422, "Choose a programme")
    code = d.code.strip().upper()
    course = s.scalar(select(Course).where(Course.code == code))
    if not course:
        course = Course(code=code, name=d.name.strip(), credits=d.credits, department_id=programme.department_id)
        s.add(course); s.flush()
    s.merge(Curriculum(programme_id=programme_id, course_id=course.id, year_of_study=d.year_of_study, semester=d.semester))
    s.flush()

@router.post("/programmes/{pid}/courses", status_code=201)
def add_programme_course(pid: int, d: CourseHere, a=Depends(admin), s=Depends(db)):
    put_course(s, pid, d)
    log(s, a.id, "curriculum_added", f"p:{pid} {d.code}"); s.commit()
    return {}

@router.post("/programmes/{pid}/open")
def open_semester(pid: int, d: Open, a=Depends(admin), s=Depends(db)):
    rows = s.scalars(select(Curriculum).where(Curriculum.programme_id == pid, Curriculum.year_of_study == d.year_of_study, Curriculum.semester == d.semester)).all()
    if not rows:
        raise HTTPException(422, "Add courses to this year and semester first")
    made = 0
    for x in rows:
        keys = dict(course_id=x.course_id, programme_id=pid, academic_year=d.academic_year, semester=d.semester)
        if not s.scalar(select(Offering.id).filter_by(**keys)):
            o = Offering(year_of_study=d.year_of_study, **keys)
            s.add(o); s.flush(); fill(s, o); made += 1
    log(s, a.id, "semester_opened", f"p:{pid} y:{d.year_of_study} s:{d.semester} n:{made}"); s.commit()
    return {"opened": made}
