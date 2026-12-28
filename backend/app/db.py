import os
from datetime import datetime, timezone
from sqlalchemy import create_engine, ForeignKey, String, JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///./dev.db"))
Session = sessionmaker(engine, expire_on_commit=False)
ROLES = ("admin", "hod", "lecturer", "student")
now = lambda: datetime.now(timezone.utc).replace(tzinfo=None)

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    role: Mapped[str] = mapped_column(String(10))
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool] = mapped_column(default=True)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]

class LoginSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime]

class Audit(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50))
    record: Mapped[str] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(default=now)

from sqlalchemy import UniqueConstraint

class Faculty(Base):
    __tablename__ = "faculties"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)

class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculties.id"))
    hod_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

class Programme(Base):
    __tablename__ = "programmes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    level: Mapped[str] = mapped_column(String(20))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))

class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    credits: Mapped[int]
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))

class Offering(Base):
    __tablename__ = "offerings"
    __table_args__ = (UniqueConstraint("course_id", "programme_id", "academic_year", "semester"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    programme_id: Mapped[int] = mapped_column(ForeignKey("programmes.id"))
    academic_year: Mapped[str] = mapped_column(String(9))
    semester: Mapped[int]
    year_of_study: Mapped[int]

class Allocation(Base):
    __tablename__ = "allocations"
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), primary_key=True)
    lecturer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)

class Enrolment(Base):
    __tablename__ = "enrolments"
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)

from sqlalchemy import LargeBinary

class Policy(Base):
    __tablename__ = "grading_policies"
    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    ca_max: Mapped[int]

class Assessment(Base):
    __tablename__ = "assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(150))
    max_marks: Mapped[float]
    deadline: Mapped[datetime]
    instructions: Mapped[str] = mapped_column(String(4000), default="")
    released: Mapped[bool] = mapped_column(default=False)

class Mark(Base):
    __tablename__ = "marks"
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    score: Mapped[float]
    feedback: Mapped[str] = mapped_column(String(2000), default="")

class Submission(Base):
    __tablename__ = "submissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(200))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    at: Mapped[datetime] = mapped_column(default=now)

class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(String(4000))
    options: Mapped[list] = mapped_column(JSON)
    answer: Mapped[str] = mapped_column(String(1000))
    marks: Mapped[float]

class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    instructions: Mapped[str] = mapped_column(String(4000), default="")
    starts: Mapped[datetime]
    ends: Mapped[datetime]
    minutes: Mapped[int]
    questions: Mapped[list] = mapped_column(JSON)  # snapshot, so later bank edits change nothing
    released: Mapped[bool] = mapped_column(default=False)

class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (UniqueConstraint("exam_id", "student_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    deadline: Mapped[datetime]
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    submitted_at: Mapped[datetime | None]
    score: Mapped[float | None]
    incidents: Mapped[int] = mapped_column(default=0)

class ResultSheet(Base):
    __tablename__ = "result_sheets"
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(10))  # submitted, returned, verified, published
    comment: Mapped[str] = mapped_column(String(1000), default="")
    rows: Mapped[list] = mapped_column(JSON)

class WrittenMarks(Base):
    __tablename__ = "written_marks"
    attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id"), primary_key=True)
    marks: Mapped[dict] = mapped_column(JSON)

class Announcement(Base):
    __tablename__ = "announcements"
    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int | None] = mapped_column(ForeignKey("offerings.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(String(3000))
    at: Mapped[datetime] = mapped_column(default=now)

from sqlalchemy import Text

class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(Text)

class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    reg_no: Mapped[str] = mapped_column(String(40), unique=True)

class ExamState(Base):
    __tablename__ = "exam_states"  # exams without a row predate approval and count as published
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    kind: Mapped[str] = mapped_column(String(20), default="Test")
    comment: Mapped[str] = mapped_column(String(500), default="")

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(String(300))
    link: Mapped[str] = mapped_column(String(80))
    read: Mapped[bool] = mapped_column(default=False)
    at: Mapped[datetime] = mapped_column(default=now)

class AnnouncementRole(Base):
    __tablename__ = "announcement_roles"
    announcement_id: Mapped[int] = mapped_column(ForeignKey("announcements.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(10))

class Curriculum(Base):
    __tablename__ = "curriculum"
    programme_id: Mapped[int] = mapped_column(ForeignKey("programmes.id"), primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    year_of_study: Mapped[int]
    semester: Mapped[int]

class StudentProgramme(Base):
    __tablename__ = "student_programmes"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("programmes.id"))
    year_of_study: Mapped[int]

class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(2000))
    read: Mapped[bool] = mapped_column(default=False)
    at: Mapped[datetime] = mapped_column(default=now)

class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(1000))
    response: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(10))  # open, escalated, rejected, reopened, done
    at: Mapped[datetime] = mapped_column(default=now)

class Photo(Base):
    __tablename__ = "photos"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)

class SignOff(Base):
    __tablename__ = "sign_offs"  # HOD approval of one examination's marks
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(10))  # submitted, approved, returned
    comment: Mapped[str] = mapped_column(String(500), default="")

class AnswerMode(Base):
    __tablename__ = "answer_modes"
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(6))  # Type or Upload

class TypedAnswer(Base):
    __tablename__ = "typed_answers"
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(default=now)

class QuestionFile(Base):
    __tablename__ = "question_files"
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True)
    filename: Mapped[str] = mapped_column(String(200))
    data: Mapped[bytes] = mapped_column(LargeBinary)

class Snapshot(Base):
    __tablename__ = "snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    at: Mapped[datetime] = mapped_column(default=now, index=True)

class CameraPass(Base):
    __tablename__ = "camera_passes"  # consent given by the student, or an exemption given by staff
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    exempt: Mapped[bool] = mapped_column(default=False)
    at: Mapped[datetime] = mapped_column(default=now)

class LateMark(Base):
    __tablename__ = "late_marks"
    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(500))
    note: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(10), default="hod")  # hod, admin, open, entered, done, rejected
    until: Mapped[datetime | None]
    ca: Mapped[float | None]
    ue: Mapped[float | None]
    at: Mapped[datetime] = mapped_column(default=now)

class PlanItem(Base):
    __tablename__ = "plan_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    weight: Mapped[float]
    exam_id: Mapped[int | None] = mapped_column(ForeignKey("exams.id"))
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessments.id", ondelete="SET NULL"))

class PlanState(Base):
    __tablename__ = "plan_states"
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(10))  # submitted, approved, returned
    comment: Mapped[str] = mapped_column(String(500), default="")

class ExamNotice(Base):
    __tablename__ = "exam_notices"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id"))
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # postponed, cancelled
    title: Mapped[str] = mapped_column(String(150))
    reason: Mapped[str] = mapped_column(String(500))
    old_start: Mapped[datetime]
    new_start: Mapped[datetime | None]
    at: Mapped[datetime] = mapped_column(default=now)
