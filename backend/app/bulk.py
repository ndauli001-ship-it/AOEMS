import csv, io
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from .academic import CourseIn, DepartmentIn, FacultyIn, OfferingIn, ProgrammeIn
from .db import *
from .questions import parse
from .programmes import CourseHere, put_course, fill, place_student, CurriculumIn, check_enrolment, check_offering
from .deps import admin, db, log, ready
from .ids import first_password, number

router = APIRouter(prefix="/api")
COLUMNS = {"faculties": "name", "departments": "name,faculty,hod_staff_id", "programmes": "name,level,department",
           "courses": "code,name,credits,department", "offerings": "course_code,programme,academic_year,semester,year_of_study",
           "enrolments": "course_code,academic_year,semester,reg_no", "users": "name,email,role,number", "students": "name,email,number", "lecturers": "name,email,number", "hods": "name,email,number",
           "questions": "type,question,option_a,option_b,option_c,option_d,answer,marks",
           "curriculum": "course_code,programme,year_of_study,semester", "programme_courses": "code,name,credits,year_of_study,semester", "placements": "reg_no,programme,year_of_study"}
MODELS = {"faculties": (Faculty, FacultyIn), "departments": (Department, DepartmentIn), "programmes": (Programme, ProgrammeIn),
          "courses": (Course, CourseIn), "offerings": (Offering, OfferingIn)}

@router.get("/csv/{kind}/template")
def template(kind: str, _=Depends(ready)):
    if kind not in COLUMNS:
        raise HTTPException(404, "Unknown list")
    return Response("\ufeff" + COLUMNS[kind] + "\r\n", media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'})

def read(file, kind):
    try:
        raw = file.file.read(2 * 1024 * 1024)
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")  # plain "CSV" saved by Excel on Windows
        head = text.split("\n", 1)[0]
        rows = list(csv.DictReader(io.StringIO(text), delimiter=";" if head.count(";") > head.count(",") else ","))
    except (UnicodeDecodeError, csv.Error):
        raise HTTPException(422, "Save the file as CSV (UTF-8) and try again")
    rows = [{(k or "").strip().lower(): v for k, v in r.items()} for r in rows]
    rows = [r for r in rows if any((v or "").strip() for k, v in r.items() if k)]
    needed = {"question"} if kind == "questions" else set(COLUMNS[kind].split(","))
    if not rows or len(rows) > 1000 or needed - set(rows[0]):
        raise HTTPException(422, f"Use the template. Columns: {COLUMNS[kind]} (1 to 1000 rows)")
    return [{k: (v or "").strip() for k, v in r.items() if k} for r in rows]

def ref(s, column, value):
    found = s.scalar(select(column.class_.id).where(func.lower(column) == value.lower()))
    if not found:
        raise ValueError(f"'{value}' not found")
    return found

def by_number(s, value):
    uid = s.scalar(select(Profile.user_id).where(Profile.reg_no == value.upper()))
    if not uid:
        raise ValueError(f"'{value}' not found")
    return uid

def build(s, kind, r, offering):
    if kind in ("students", "lecturers", "hods"):
        r, kind = {**r, "role": kind[:-1]}, "users"
    if kind == "users":
        role = r["role"].lower()
        if role not in ("student", "lecturer", "hod") or len(r["name"]) < 2 or "@" not in r["email"]:
            raise ValueError("check name, email and role")
        num, password = number(s, role, r["number"]), first_password(r["name"])
        from .main import ph
        u = User(name=r["name"], email=r["email"].lower(), role=role, password_hash=ph.hash(password))
        s.add(u); s.flush(); s.add(Profile(user_id=u.id, reg_no=num))
        return {"name": u.name, "login": num, "temporary_password": password}
    if kind == "curriculum":
        item = CurriculumIn(course_id=ref(s, Course.code, r["course_code"]), programme_id=ref(s, Programme.name, r["programme"]), year_of_study=r["year_of_study"], semester=r["semester"])
        s.merge(Curriculum(**item.model_dump()))
        return
    if kind == "placements":
        uid, year = by_number(s, r["reg_no"]), int(r["year_of_study"])
        if s.get(User, uid).role != "student" or not 1 <= year <= 7:
            raise ValueError("check the student and year of study")
        s.merge(StudentProgramme(user_id=uid, programme_id=ref(s, Programme.name, r["programme"]), year_of_study=year))
        return
    if kind == "enrolments":
        course = ref(s, Course.code, r["course_code"])
        oid = s.scalar(select(Offering.id).where(Offering.course_id == course, Offering.academic_year == r["academic_year"], Offering.semester == int(r["semester"])))
        uid = by_number(s, r["reg_no"])
        if not oid or s.get(User, uid).role != "student":
            raise ValueError("offering or student not found")
        check_enrolment(s, oid, uid)
        s.merge(Enrolment(offering_id=oid, student_id=uid))
        return
    if kind == "questions":
        s.add(Question(course_id=offering.course_id, **parse(r)))
        return
    data = dict(r)
    if "faculty" in data: data["faculty_id"] = ref(s, Faculty.name, data.pop("faculty"))
    if "department" in data: data["department_id"] = ref(s, Department.name, data.pop("department"))
    if "hod_staff_id" in data:
        data["hod_id"] = by_number(s, data.pop("hod_staff_id"))
        if s.get(User, data["hod_id"]).role != "hod":
            raise ValueError("that staff ID is not an HOD")
    if "programme" in data: data["programme_id"] = ref(s, Programme.name, data.pop("programme"))
    if "course_code" in data: data["course_id"] = ref(s, Course.code, data.pop("course_code"))
    model, schema = MODELS[kind]
    clean = schema(**data).model_dump()
    if kind == "offerings":
        check_offering(s, clean["course_id"], clean["programme_id"])
    obj = model(**clean)
    s.add(obj)
    if kind == "offerings":
        s.flush(); fill(s, obj)

@router.post("/csv/{kind}")
def upload(kind: str, file: UploadFile, offering_id: int = 0, programme_id: int = 0, year_of_study: int = 1, u=Depends(ready), s=Depends(db)):
    offering = None
    if kind == "questions":
        from .exams import lecturer
        offering = lecturer(s, u, offering_id)
    elif u.role != "admin" or kind not in COLUMNS:
        raise HTTPException(403, "Not allowed")
    made = []
    for n, r in enumerate(read(file, kind), 2):
        try:
            if kind == "programme_courses":
                put_course(s, programme_id, CourseHere(**r))
                made.append(None)
                continue
            made.append(build(s, kind, r, offering)); s.flush()
            if kind == "students" and programme_id:
                place_student(s, s.scalar(select(Profile.user_id).where(Profile.reg_no == made[-1]["login"])), programme_id, year_of_study)
        except (ValueError, ValidationError, HTTPException, IntegrityError) as e:
            s.rollback()
            why = e.detail if isinstance(e, HTTPException) else "already exists" if isinstance(e, IntegrityError) else f"column '{e.errors()[0]['loc'][-1]}': {e.errors()[0]['msg']}" if isinstance(e, ValidationError) else str(e)
            raise HTTPException(422, f"Nothing was imported. Row {n}: {why}")
    log(s, u.id, "csv_import", f"{kind}:{len(made)}"); s.commit()
    return {"imported": len(made), "credentials": [m for m in made if m]}

def commit(s, a, action, record):
    try:
        s.flush()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "It is in use by other records, or that name already exists")
    log(s, a.id, action, record); s.commit()
    return {}

def register(kind, model, schema):
    def edit(key: int, d: schema, a=Depends(admin), s=Depends(db)):
        obj = s.get(model, key)
        if not obj:
            raise HTTPException(404, "Not found")
        if kind == "offerings":
            check_offering(s, d.course_id, d.programme_id)
        for k, v in d.model_dump().items():
            setattr(obj, k, v)
        return commit(s, a, "edited", f"{kind}:{key}")
    def remove(key: int, a=Depends(admin), s=Depends(db)):
        obj = s.get(model, key)
        if not obj:
            raise HTTPException(404, "Not found")
        if kind == "offerings":
            if s.scalar(select(Enrolment.student_id).where(Enrolment.offering_id == key).limit(1)):
                raise HTTPException(409, "Remove the registered students first")
            s.execute(delete(Allocation).where(Allocation.offering_id == key))
        s.delete(obj)
        return commit(s, a, "deleted", f"{kind}:{key}")
    router.put(f"/{kind}/{{key}}")(edit)
    router.delete(f"/{kind}/{{key}}")(remove)

for name, (model, schema) in MODELS.items():
    register(name, model, schema)

@router.delete("/enrolments/{oid}/{uid}")
def unenrol(oid: int, uid: int, a=Depends(admin), s=Depends(db)):
    s.execute(delete(Enrolment).where(Enrolment.offering_id == oid, Enrolment.student_id == uid))
    return commit(s, a, "unenrolled", f"offering:{oid} student:{uid}")

class Ids(BaseModel):
    student_ids: list[int]

@router.post("/bulk/offerings/{oid}/students")
def pick(oid: int, d: Ids, a=Depends(admin), s=Depends(db)):
    new = [i for i in set(d.student_ids) if not s.get(Enrolment, (oid, i))]
    if not s.get(Offering, oid) or any(not (u := s.get(User, i)) or u.role != "student" for i in new):
        raise HTTPException(422, "Choose students and a valid course offering")
    for i in new:
        check_enrolment(s, oid, i)
    s.add_all(Enrolment(offering_id=oid, student_id=i) for i in new)
    commit(s, a, "bulk_enrol", f"offering:{oid} count:{len(new)}")
    return {"imported": len(new)}
