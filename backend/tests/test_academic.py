import tests.test_auth  # sets the test environment
from fastapi.testclient import TestClient
from app.db import Base, engine
from app.main import app

OLD, NEW = "Temporary-Pass-1!", "Brand-New-Pass-2!"

def sign_in(email):
    c = TestClient(app)
    c.post("/api/login", json={"email": email, "password": OLD})
    assert c.post("/api/password", json={"current": OLD, "new": NEW, "confirm": NEW}).status_code == 200
    return c

def test_scoping():
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    with TestClient(app):
        a = sign_in("a@x.tz")
    def add(path, **body):
        r = a.post("/api/" + path, json=body)
        assert r.status_code == 201, r.text
        return r.json()["id"] if "id" in r.json() else None
    ids = {e: add("users", email=f"{e}@x.tz", name=e * 2, role=role, reg_no="IUO/2026/0009" if role == "student" else f"STF/000{i}")
           for i, (e, role) in enumerate([("h", "hod"), ("o", "hod"), ("l", "lecturer"), ("s", "student")])}
    f = add("faculties", name="Science")
    d = add("departments", name="Computing", faculty_id=f, hod_id=ids["h"])
    p = add("programmes", name="BSc IT", level="Bachelor", department_id=d)
    c = add("courses", code="IT101", name="Intro", credits=10, department_id=d)
    o = add("offerings", course_id=c, programme_id=p, academic_year="2026/2027", semester=1, year_of_study=1)
    add("enrolments", offering_id=o, student_id=ids["s"])
    lecturer, other = sign_in("l@x.tz"), sign_in("o@x.tz")
    assert lecturer.get("/api/my/offerings").json() == []
    body = {"offering_id": o, "lecturer_id": ids["l"]}
    assert other.post("/api/allocations", json=body).status_code == 403
    assert sign_in("h@x.tz").post("/api/allocations", json=body).status_code == 201
    assert lecturer.get("/api/my/offerings").json()[0]["students"] == ["ss"]
    assert lecturer.get("/api/courses").status_code == 403

    base = f"/api/offerings/{o}/assessments"
    item = {"kind": "Test", "title": "Test 1", "max_marks": 30, "deadline": "2099-01-01T10:00"}
    aid = lecturer.post(base, json=item).json()["id"]
    assert lecturer.post(base, json={**item, "max_marks": 11}).status_code == 422
    student = TestClient(app)
    student.post("/api/login", json={"email": "s@x.tz", "password": OLD})
    student.post("/api/password", json={"current": OLD, "new": NEW, "confirm": NEW})
    up = f"/api/assessments/{aid}/submission"
    assert student.post(up, files={"file": ("a.pdf", b"x")}).status_code == 201
    assert student.post(up, files={"file": ("a.exe", b"x")}).status_code == 422
    put = f"/api/assessments/{aid}/marks/{ids['s']}"
    assert lecturer.put(put, json={"score": 31}).status_code == 422
    assert lecturer.put(put, json={"score": 25}).status_code == 200
    assert student.get(base).json()["items"][0]["marks"] == []
    lecturer.post(f"/api/assessments/{aid}/release")
    assert student.get(base).json()["items"][0]["marks"][0]["score"] == 25
    assert lecturer.put(put, json={"score": 1}).status_code == 409

    q = lecturer.post(f"/api/offerings/{o}/questions", json={"kind": "Multiple choice", "text": "2+2?", "options": "3;4", "answer": "4", "marks": 2})
    assert q.status_code == 201, q.text
    ex = lecturer.post(f"/api/offerings/{o}/exams", json={"title": "Mid", "starts": "2020-01-01T00:00", "ends": "2099-01-01T00:00",
                       "minutes": 30, "question_ids": [q.json()["id"]]}).json()["id"]
    head = TestClient(app)
    head.post("/api/login", json={"email": "h@x.tz", "password": NEW})
    def publish(eid):
        url = f"/api/exams/{eid}/workflow"
        assert student.post(f"/api/exams/{eid}/start").status_code == 409
        for who, action in ((lecturer, "submit"), (head, "approve"), (lecturer, "publish")):
            assert who.post(url, json={"action": action}).status_code == 200
    publish(ex)
    t = student.post(f"/api/exams/{ex}/start").json()
    assert "answer" not in t["questions"][0]
    assert student.put(f"/api/attempts/{t['id']}/answers", json={"answers": {str(q.json()["id"]): "4"}}).status_code == 200
    assert student.post(f"/api/exams/{ex}/start").json()["answers"]  # recovered
    assert student.post(f"/api/attempts/{t['id']}/submit").status_code == 200
    assert student.post(f"/api/exams/{ex}/start").status_code == 409
    assert lecturer.get(f"/api/offerings/{o}/exams").json()[0]["attempts"][0]["score"] == 2

    w = lecturer.post(f"/api/offerings/{o}/questions", json={"kind": "Essay", "text": "Explain", "marks": 10}).json()["id"]
    ex2 = lecturer.post(f"/api/offerings/{o}/exams", json={"title": "UE", "starts": "2020-01-01T00:00", "ends": "2099-01-01T00:00",
                        "minutes": 30, "question_ids": [w]}).json()["id"]
    publish(ex2)
    t2 = student.post(f"/api/exams/{ex2}/start").json()
    student.post(f"/api/attempts/{t2['id']}/submit")
    assert lecturer.put(f"/api/attempts/{t2['id']}/marking", json={"marks": {str(w): 11}}).status_code == 422
    assert lecturer.put(f"/api/attempts/{t2['id']}/marking", json={"marks": {str(w): 5}}).status_code == 200
    from app.db import Exam, Session
    with Session() as s:
        s.get(Exam, ex2).released = True; s.commit()
    assert lecturer.post(f"/api/exams/{ex}/release").status_code == 409
    with Session() as s:
        s.get(Exam, ex).released = True; s.commit()
    lecturer.post(base, json={**item, "title": "Test 2", "max_marks": 10})
    res = f"/api/offerings/{o}/results"
    assert lecturer.post(res, json={"exam_id": ex2}).status_code == 422  # unreleased CA
    second = lecturer.get(base).json()["items"][1]["id"]
    lecturer.put(f"/api/assessments/{second}/marks/{ids['s']}", json={"score": 10})
    lecturer.post(f"/api/assessments/{second}/release")
    assert lecturer.post(res, json={"exam_id": ex2}).status_code == 200
    assert student.get(res).json()["rows"] == []
    ok = {"action": "approve"}
    assert a.post(res + "/decision", json=ok).status_code == 409  # HOD comes first
    hod = TestClient(app)
    hod.post("/api/login", json={"email": "h@x.tz", "password": NEW})
    assert hod.post(res + "/decision", json=ok).status_code == 200
    assert a.post(res + "/decision", json=ok).status_code == 200
    mine = student.get(res).json()["rows"][0]
    assert (mine["ca"], mine["ue"], mine["total"], mine["grade"]) == (35, 30, 65, "B+")
    why = {"reason": "My essay marks look wrong"}
    assert student.post(f"/api/offerings/{o}/reviews", json=why).status_code == 201
    rid = lecturer.get("/api/reviews").json()[0]["id"]
    url = f"/api/reviews/{rid}/decision"
    assert a.post(url, json={"action": "reopen"}).status_code == 409
    assert lecturer.post(url, json={"action": "escalate", "response": "Agreed"}).status_code == 200
    assert a.post(url, json={"action": "reopen"}).status_code == 200
    assert student.get(res).json()["rows"] == []
    fix = {"student_id": ids["s"], "exam_id": ex2, "score": 8, "reason": "Essay re-marked"}
    assert lecturer.put(f"/api/offerings/{o}/corrections/exam", json=fix).status_code == 200
    assert lecturer.put(put, json={"score": 26}).status_code == 200  # CA mark unlocked
    assert lecturer.post(res, json={"exam_id": ex2}).status_code == 200
    assert lecturer.put(put, json={"score": 1}).status_code == 409
    assert hod.post(res + "/decision", json=ok).status_code == 200
    assert a.post(res + "/decision", json=ok).status_code == 200
    assert student.get(res).json()["rows"][0]["total"] == 84
    assert student.get("/api/reviews").json()[0]["status"] == "done"

    rep = f"/api/reports/results/{o}"
    assert student.get(rep).content.startswith(b"%PDF")
    assert lecturer.get(rep + "?format=xlsx").content.startswith(b"PK")
    assert lecturer.get(f"/api/reports/ca/{o}").status_code == 200
    assert student.get(f"/api/reports/ca/{o}").status_code == 403
    assert other.get(rep).status_code == 403
    assert a.get("/api/reports/audit").content.startswith(b"PK")
    assert lecturer.get("/api/reports/audit").status_code == 403

    reset = f"/api/users/{ids['s']}/reset"
    assert lecturer.post(reset).status_code == 403
    assert a.post(reset).status_code == 200
    assert student.get("/api/me").status_code == 401
    assert a.post(f"/api/users/{ids['l']}/active", json={"active": False}).status_code == 200
    assert lecturer.get("/api/me").status_code == 401

    a.post(f"/api/users/{ids['s']}/reset")
    again = TestClient(app)
    again.post("/api/login", json={"email": "s@x.tz", "password": OLD})
    again.post("/api/password", json={"current": OLD, "new": NEW, "confirm": NEW})
    seen = again.get(f"/api/reports/paper/{ex}").json()
    assert seen["items"][0]["correct"] == "4" and seen["items"][0]["got"] == 2
    assert again.get(f"/api/reports/paper/{ex}/pdf").content.startswith(b"%PDF")
    assert other.get(f"/api/reports/paper/{ex}").status_code == 403

    post = {"title": "Hello", "body": "Welcome all"}
    assert a.post("/api/announcements", json=post).status_code == 201
    assert again.post("/api/announcements", json=post).status_code == 403
    assert again.get("/api/announcements").json()[0]["title"] == "Hello"
    assert again.get("/api/performance").json()[0]["passed"] == 100
    assert again.get("/api/upcoming").status_code == 200

    assert a.put("/api/institution", json={"name": "Test University"}).status_code == 200
    assert TestClient(app).get("/api/public/institution").json()["name"] == "Test University"
    assert a.post("/api/institution/logo", files={"file": ("a.svg", b"<svg/>")}).status_code == 422
    acct = {"name": "Stu", "email": "s@x.tz", "role": "student", "reg_no": "iuo/2026/0007"}
    assert a.put(f"/api/users/{ids['s']}", json=acct).status_code == 200
    assert again.get("/api/my/profile").json()["reg_no"] == "IUO/2026/0007"
    assert a.put(f"/api/users/{ids['s']}", json={**acct, "role": "lecturer"}).status_code == 409
    assert again.put("/api/institution", json={}).status_code == 403

    assert again.get("/api/notifications").json()
    assert head.get("/api/reports/department").content.startswith(b"PK")
    qid = q.json()["id"]

    def file(text): return {"file": ("a.csv", text.encode())}
    r = a.post("/api/csv/users", files=file("name,email,role,number\nNew One,n@x.tz,student,IUO/2026/0100\n"))
    assert r.json()["imported"] == 1, r.text
    assert a.post("/api/csv/users", files=file("name,email,role,number\nBad,b@x.tz,student,12\n")).status_code == 422
    assert a.post("/api/csv/enrolments", files=file("course_code,academic_year,semester,reg_no\nIT101,2026/2027,1,IUO/2026/0100\n")).status_code == 200
    assert a.post("/api/csv/courses", files=file("code;name;credits;department\nIT102;Data;10;Computing\n")).json()["imported"] == 1
    fid = a.post("/api/faculties", json={"name": "Temp"}).json()["id"]
    assert a.put(f"/api/faculties/{fid}", json={"name": "Temp2"}).status_code == 200
    assert a.delete(f"/api/faculties/{fid}").status_code == 200
    assert TestClient(app).post("/api/login", json={"email": "iuo/2026/0100", "password": OLD}).status_code == 200

    place = {"student_ids": [ids["s"]], "programme_id": p, "year_of_study": 1}
    assert a.put("/api/student-programmes", json=place).status_code == 200
    assert a.post("/api/curriculum", json={"programme_id": p, "course_id": c, "year_of_study": 1, "semester": 1}).status_code == 201
    other_course = a.post("/api/courses", json={"code": "BA100", "name": "Trade", "credits": 8, "department_id": d}).json()["id"]
    wrong = {"course_id": other_course, "programme_id": p, "academic_year": "2027/2028", "semester": 1, "year_of_study": 1}
    assert a.post("/api/offerings", json=wrong).status_code == 422
    nxt = a.post("/api/offerings", json={**wrong, "course_id": c}).json()["id"]
    assert any(x["offering_id"] == nxt and x["student_id"] == ids["s"] for x in a.get("/api/enrolments").json())
    p2 = a.post("/api/programmes", json={"name": "BBA", "level": "Bachelor", "department_id": d}).json()["id"]
    o2 = a.post("/api/offerings", json={**wrong, "programme_id": p2}).json()["id"]
    assert a.post("/api/enrolments", json={"offering_id": o2, "student_id": ids["s"]}).status_code == 422

    nid = a.get("/api/announcements").json()[0]["id"]
    assert a.put(f"/api/announcements/{nid}", json={"title": "New title", "body": "Changed"}).status_code == 200
    assert a.delete(f"/api/announcements/{nid}").status_code == 200
    admin_id = a.get("/api/me").json()["id"]
    assert again.post(f"/api/chat/{admin_id}", json={"body": "Habari"}).status_code == 201
    assert a.get(f"/api/chat/{ids['s']}").json()[0]["body"] == "Habari"
    assert again.post(f"/api/chat/{ids['o']}", json={"body": "x"}).status_code == 403
    assert a.get(f"/api/reports/ca-sheet/{o}").json()["rows"][0][1].startswith("IUO/")
    assert a.get(f"/api/reports/class/{ex}").content.startswith(b"%PDF")
    assert a.get(f"/api/reports/ca-sheet/{o}?format=pdf").content.startswith(b"%PDF")
    assert again.get(f"/api/reports/ca-sheet/{o}").status_code == 403

    csv = {"file": ("s.csv", b"name,email,number\nZed One,z@x.tz,IUO/2026/0300\n")}
    assert a.post("/api/csv/students", files=csv).json()["imported"] == 1

    r = a.post("/api/users", json={"name": "Auto One", "email": "auto@x.tz", "role": "student", "reg_no": "IUO/2026/0400", "programme_id": p, "year_of_study": 1})
    assert r.status_code == 201, r.text
    rows = a.get("/api/enrolments").json()
    assert any(x["student_id"] == r.json()["id"] for x in rows)
    csv = {"file": ("s.csv", b"name,email,number\nAuto Two,two@x.tz,IUO/2026/0401\n")}
    assert a.post(f"/api/csv/students?programme_id={p}&year_of_study=1", files=csv).status_code == 200
    assert len(a.get("/api/enrolments").json()) > len(rows)

    def enrolled(uid): return {x["offering_id"] for x in a.get("/api/enrolments").json() if x["student_id"] == uid}
    auto = r.json()["id"]
    before = enrolled(auto)
    assert before
    a.put("/api/student-programmes", json={"student_ids": [auto, ids["s"]], "programme_id": p2, "year_of_study": 1})
    assert not before & enrolled(auto)  # no work yet: moved out of the old courses
    assert o in enrolled(ids["s"])      # has marks and results: kept
    from app.db import Exam as E, Offering as Of, ResultSheet, Session as Sn
    from app.results import build
    with Sn() as s:
        s.add(__import__("app.db").db.Enrolment(offering_id=o, student_id=auto))
        for x in list(s.query(__import__("app.db").db.Assessment).filter_by(offering_id=o)):
            s.merge(__import__("app.db").db.Mark(assessment_id=x.id, student_id=auto, score=1))
        for x in list(s.query(__import__("app.db").db.Enrolment).filter_by(offering_id=o)):
            if x.student_id not in (auto, ids["s"]):
                s.delete(x)
        s.flush()
        grades = {r["student_id"]: r["grade"] for r in build(s, s.get(Of, o), s.get(E, ex2))}
    assert grades[auto] == "Incomplete" and grades[ids["s"]] != "Incomplete"

    assert a.put("/api/institution", json={"student_format": "AAA/AAA/####/####"}).status_code == 200
    def add(email, num): return a.post("/api/users", json={"name": "Fmt", "email": email, "role": "student", "reg_no": num}).status_code
    assert add("f1@x.tz", "iuo/bit/2026/0001") == 201
    assert add("f2@x.tz", "IUO/2026/0002") == 422
    assert add("f3@x.tz", "IUO/B1T/2026/0003") == 422

    import os
    os.environ.pop("ALLOW_EMAIL_LOGIN")
    try:
        def login(key): return TestClient(app).post("/api/login", json={"email": key, "password": OLD}).status_code
        assert login("f1@x.tz") == 401
        assert login("IUO/BIT/2026/0001") == 200
    finally:
        os.environ["ALLOW_EMAIL_LOGIN"] = "1"

    import sys
    from app import logins
    sys.argv = ["x", "reset"]; logins.main()
    os.environ.pop("ALLOW_EMAIL_LOGIN")
    try:
        with Sn() as s:
            from app.db import Profile, User
            everyone = [(s.get(Profile, u.id).reg_no, u.role) for u in s.query(User).filter(User.role != "admin", User.active)]
        for number, role in everyone:  # every account signs in with its number and the temporary password
            c = TestClient(app)
            assert c.post("/api/login", json={"email": f" {number.lower()} ", "password": OLD + " "}).status_code == 200, number
            assert c.post("/api/password", json={"current": OLD, "new": "Another-Pass-77!", "confirm": "Another-Pass-77!"}).status_code == 200
    finally:
        os.environ["ALLOW_EMAIL_LOGIN"] = "1"

    pic = {"file": ("a.png", b"\x89PNG1234")}
    assert a.post("/api/me/photo", files=pic).status_code == 200
    me_id = a.get("/api/me").json()["id"]
    assert a.get(f"/api/users/{me_id}/photo").content.startswith(b"\x89PNG")
    assert a.post("/api/me/photo", files={"file": ("a.svg", b"<svg/>")}).status_code == 422

    os.environ.pop("INITIAL_PASSWORD")
    try:
        r = a.post("/api/users", json={"name": "Asha Mwamba", "email": "am@x.tz", "role": "student", "reg_no": "IUO/BIT/2026/0900"})
        assert r.json()["temporary_password"] == "MWAMBA", r.text
        assert TestClient(app).post("/api/login", json={"email": "IUO/BIT/2026/0900", "password": "MWAMBA"}).status_code == 200
    finally:
        os.environ["INITIAL_PASSWORD"] = OLD
    course = {"code": "new101", "name": "New course", "credits": 8, "year_of_study": 2, "semester": 1}
    assert a.post(f"/api/programmes/{p}/courses", json=course).status_code == 201
    term = {"academic_year": "2028/2029", "year_of_study": 2, "semester": 1}
    assert a.post(f"/api/programmes/{p}/open", json=term).json() == {"opened": 1}
    assert a.post(f"/api/programmes/{p}/open", json=term).json() == {"opened": 0}
    sheet = {"file": ("c.csv", b"code,name,credits,year_of_study,semester\nNEW102,Another,9,2,1\n")}
    assert a.post(f"/api/csv/programme_courses?programme_id={p}", files=sheet).json()["imported"] == 1

    teacher = TestClient(app)
    with Sn() as s:
        from app.db import Allocation, User
        from argon2 import PasswordHasher
        who = s.query(Allocation).filter_by(offering_id=o).first().lecturer_id
        u = s.get(User, who); u.active, u.must_change_password, u.password_hash = True, False, PasswordHasher().hash(OLD); email = u.email; s.commit()
    teacher.post("/api/login", json={"email": email, "password": OLD})
    head = "type,question,option_a,option_b,option_c,option_d,answer,marks\n"
    good = head + ",Capital of Tanzania?,Dodoma,Arusha,,,A,2\n,The sun is a star,,,,,true,\nESSAY,Explain RAM,,,,,,10\n,,,,,,,\n"
    r = teacher.post(f"/api/csv/questions?offering_id={o}", files={"file": ("q.csv", good.encode())})
    assert r.json().get("imported") == 3, r.text
    bad = teacher.post(f"/api/csv/questions?offering_id={o}", files={"file": ("q.csv", (head + "MCQ,Pick one,A1,B1,,,E,1\n").encode())})
    assert "A, B, C or D" in bad.json()["detail"]

    from app import signoff
    with Sn() as s:
        e = s.get(E, ex2); e.released = False; e.ends = __import__("app.db").db.now(); s.commit()
    url = f"/api/exams/{ex2}/signoff"
    head = TestClient(app)
    with Sn() as s:
        from app.db import Department
        boss = s.get(User, s.query(Department).filter_by(id=d).first().hod_id)
        boss.active, boss.must_change_password, boss.password_hash = True, False, PasswordHasher().hash(OLD); mail = boss.email; s.commit()
    head.post("/api/login", json={"email": mail, "password": OLD})
    assert teacher.post(f"/api/exams/{ex2}/release").status_code == 409
    assert teacher.post(url, json={"action": "send"}).status_code == 200
    assert head.post(url, json={"action": "approve"}).status_code == 200
    assert teacher.post(f"/api/exams/{ex2}/release").status_code == 200
    with Sn() as s:
        paper = s.query(__import__("app.db").db.Attempt).filter_by(exam_id=ex2).first().id
        s.get(E, ex2).released = False; s.commit()
    os.environ["ANTHROPIC_API_KEY"] = "test"
    signoff.ask_ai = lambda items: {i["id"]: {"mark": 99, "reason": "ok"} for i in items}
    got = teacher.post(f"/api/attempts/{paper}/ai-marks").json()
    assert all(v["mark"] <= 10 for v in got.values()), got

    new = {"kind": "Quiz", "title": "Typed quiz", "max_marks": 1, "deadline": "2099-01-01T10:00", "mode": "Type"}
    with Sn() as s:
        s.query(__import__("app.db").db.ResultSheet).delete()
        s.query(__import__("app.db").db.Assessment).filter_by(offering_id=o).delete()
        kid = s.query(__import__("app.db").db.Enrolment).filter_by(offering_id=o).first().student_id
        s.merge(__import__("app.db").db.Enrolment(offering_id=o, student_id=kid))
        k = s.get(User, kid); k.active, k.must_change_password, k.password_hash = True, False, PasswordHasher().hash(OLD); km = k.email; s.commit()
    pupil = TestClient(app); pupil.post("/api/login", json={"email": km, "password": OLD})
    made = teacher.post(base, json=new); assert made.status_code == 201, made.text
    q1 = made.json()["id"]
    assert pupil.post(f"/api/assessments/{q1}/typed", json={"text": "My answer"}).status_code == 201
    assert pupil.post(f"/api/assessments/{q1}/submission", files={"file": ("a.pdf", b"%PDF-1")}).status_code == 422
    teacher.post(f"/api/assessments/{q1}/release")
    assert teacher.post(f"/api/assessments/{q1}/unrelease", json={"reason": "Wrong mark"}).status_code == 200
    with Sn() as s:
        s.get(E, ex2).released = True; s.commit()
    assert teacher.post(f"/api/exams/{ex2}/unrelease", json={"reason": "Wrong mark"}).status_code == 200
    with Sn() as s:
        s.get(E, ex2).released = True; s.commit()
    assert TestClient(app).get(f"/api/reports/class/{ex}").status_code == 401
    assert a.get(f"/api/reports/class/{ex}?format=xlsx").content.startswith(b"PK")
    open("/tmp/class.pdf", "wb").write(a.get(f"/api/reports/class/{ex}").content)

    assert a.get(f"/api/reports/class/{ex}?view=1").headers["content-disposition"].startswith("inline")
    assert a.get(f"/api/reports/class/{ex}").headers["content-disposition"].startswith("attachment")

    with Sn() as s:
        D = __import__("app.db").db
        s.query(D.ResultSheet).delete()
        x = s.get(E, ex2); x.released = False; x.starts = D.now().replace(year=2020); x.ends = D.now()
        s.query(D.SignOff).filter_by(exam_id=ex2).delete()
        s.merge(D.Enrolment(offering_id=o, student_id=kid)); s.commit()
    give = {"student_id": kid, "minutes": 10, "reason": "Power cut in the lab"}
    assert pupil.post(f"/api/exams/{ex2}/extra", json=give).status_code == 403
    r = teacher.post(f"/api/exams/{ex2}/extra", json=give); assert r.status_code == 200, r.text
    again2 = pupil.post(f"/api/exams/{ex2}/start")  # resumes although the examination has closed
    assert again2.status_code == 200, again2.text
    assert pupil.get(f"/api/attempts/{again2.json()['id']}/time").json()["seconds"] > 500

    w = teacher.post(base, json={"kind": "Assignment", "title": "Essay work", "max_marks": 1, "deadline": "2099-01-01T10:00", "mode": "Upload", "instructions": "Answer all"})
    assert w.status_code == 201, w.text
    url = f"/api/assessments/{w.json()['id']}/question-file"
    assert teacher.post(url, files={"file": ("q.pdf", b"%PDF-1")}).status_code == 200
    assert pupil.post(url, files={"file": ("q.pdf", b"%PDF-1")}).status_code == 403
    assert pupil.get(url + "?view=1").headers["content-disposition"].startswith("inline")

    qa = teacher.post(f"/api/offerings/{o}/questions", json={"kind": "Multiple choice", "text": "Pick b", "options": "a;b", "answer": "a", "marks": 5}).json()["id"]
    paper_in = {"title": "Keyed", "starts": "2020-01-01T00:00", "ends": "2099-01-01T00:00", "minutes": 30, "question_ids": [qa], "total_marks": 4}
    assert teacher.post(f"/api/offerings/{o}/exams", json=paper_in).status_code == 422
    made = teacher.post(f"/api/offerings/{o}/exams", json={**paper_in, "marks": {qa: 4}, "sections": {qa: "B"}})
    assert made.status_code == 201, made.text
    kid_exam = made.json()["id"]
    with Sn() as s:
        D = __import__("app.db").db
        s.add(D.Attempt(exam_id=kid_exam, student_id=kid, deadline=D.now(), answers={str(qa): "b"}, submitted_at=D.now(), score=0)); s.commit()
    r = teacher.post(f"/api/exams/{kid_exam}/rekey", json={"question_id": qa, "answer": "b", "marks": 4, "reason": "Wrong key"})
    assert r.status_code == 200 and r.json()["changed"] == 1, r.text

    me_id = a.get("/api/me").json()["id"]
    before = a.get("/api/chat-unread").json()["count"]
    with Sn() as s:
        D = __import__("app.db").db
        s.query(D.Attempt).filter_by(student_id=kid).update({"submitted_at": D.now()}); s.commit()
    assert pupil.post(f"/api/chat/{me_id}", json={"body": "Hello admin"}).status_code == 201
    assert a.get("/api/chat-unread").json()["count"] == before + 1
    assert any(n["link"] == "messages" and not n["read"] for n in a.get("/api/notifications").json())
    a.get(f"/api/chat/{kid}")
    assert not any(n["link"] == "messages" and not n["read"] for n in a.get("/api/notifications").json())

    mon = teacher.get(f"/api/exams/{kid_exam}/monitor")
    assert mon.status_code == 200 and mon.json()["rows"], mon.text
    assert pupil.get(f"/api/exams/{kid_exam}/monitor").status_code == 403
    mate = a.post("/api/users", json={"name": "Class Mate", "email": "mate@x.tz", "role": "student", "reg_no": "IUO/BIT/2026/0950", "programme_id": p2, "year_of_study": 1}).json()["id"]
    a.put("/api/student-programmes", json={"student_ids": [kid, mate], "programme_id": p2, "year_of_study": 1})
    assert pupil.post(f"/api/chat/{mate}", json={"body": "Hi classmate"}).status_code == 201
    assert pupil.get("/api/chat").json()[0]["id"] == mate
    works = len(a.get(f"/api/offerings/{o}/assessments").json()["items"])
    with Sn() as s:
        teach = s.query(__import__("app.db").db.Allocation).filter_by(offering_id=o).first().lecturer_id
    assert a.delete(f"/api/allocations/{o}/{teach}").status_code == 200
    assert teacher.get(f"/api/offerings/{o}/assessments").status_code == 403
    assert len(a.get(f"/api/offerings/{o}/assessments").json()["items"]) == works > 0

    assert a.get("/api/tasks").status_code == 200
    assert isinstance(pupil.get("/api/tasks").json(), list)
    with Sn() as s:
        s.merge(__import__("app.db").db.SignOff(exam_id=kid_exam, status="returned", comment="Check Q1")); s.commit()
    assert all(x["action"] for x in a.get("/api/tasks").json())  # admin sees only what waits for the admin

    assert a.put("/api/institution", json={"camera_monitoring": "yes"}).status_code == 200
    with Sn() as s:
        D = __import__("app.db").db
        x = s.get(E, kid_exam); x.ends = D.now().replace(year=2099); s.merge(D.ExamState(exam_id=kid_exam, status="published"))
        s.query(D.Attempt).filter_by(exam_id=kid_exam).delete(); s.commit()
    assert pupil.post(f"/api/exams/{kid_exam}/start").status_code == 409
    assert pupil.post(f"/api/exams/{kid_exam}/camera-consent").status_code == 200
    aid = pupil.post(f"/api/exams/{kid_exam}/start").json()["id"]
    assert pupil.post(f"/api/attempts/{aid}/snapshot", files={"file": ("s.jpg", b"\xff\xd8\xff123")}).status_code == 200
    pid = a.get(f"/api/exams/{kid_exam}/camera").json()["rows"]
    pid = [r for r in pid if r["student_id"] == kid][0]["picture"]
    assert a.get(f"/api/snapshots/{pid}").status_code == 200 and pupil.get(f"/api/snapshots/{pid}").status_code == 403
    assert a.post(f"/api/exams/{kid_exam}/warn", json={"student_id": kid, "text": "Face the camera"}).status_code == 200
    assert pupil.get(f"/api/attempts/{aid}/time").json()["warning"] == "Face the camera"
    a.put("/api/institution", json={"camera_monitoring": ""})

    with Sn() as s:
        D = __import__("app.db").db
        s.query(D.ResultSheet).filter_by(offering_id=o).delete()
        s.add(D.ResultSheet(offering_id=o, status="published", comment="", rows=[]))
        t_id = s.query(D.User).filter_by(email=email).first().id
        s.merge(D.Allocation(offering_id=o, lecturer_id=t_id)); s.merge(D.Enrolment(offering_id=o, student_id=kid))
        hod_mail = mail; s.commit()
    ask = {"offering_id": o, "student_id": kid, "reason": "Marks were not entered"}
    assert teacher.post("/api/late-marks", json=ask).status_code == 201
    rid = head.get("/api/late-marks").json()[0]["id"]
    url = f"/api/late-marks/{rid}"
    assert teacher.put(url + "/marks", json={"ca": 30, "ue": 40}).status_code == 409
    assert head.post(url + "/decision", json={"action": "forward"}).status_code == 200
    assert a.post(url + "/decision", json={"action": "open"}).status_code == 200
    assert teacher.put(url + "/marks", json={"ca": 30, "ue": 40}).status_code == 200
    assert head.post(url + "/decision", json={"action": "confirm"}).status_code == 200
    assert a.get(f"/api/offerings/{o}/results").json()["rows"][0]["total"] == 70
    assert a.post(f"/api/programmes/{p2}/promote/1").json()["promoted"] >= 1

    with Sn() as s:
        D = __import__("app.db").db
        s.merge(D.Allocation(offering_id=o, lecturer_id=t_id))
        s.query(D.ResultSheet).filter_by(offering_id=o).delete()
        s.query(D.Assessment).filter_by(offering_id=o).delete(); s.commit()
    base_plan = f"/api/offerings/{o}/plan"
    assert teacher.post(base_plan, json={"name": "Test 1", "weight": 10}).status_code == 201
    assert teacher.post(base_plan, json={"name": "Too big", "weight": 31}).status_code == 422
    assert teacher.post(base_plan + "/decision", json={"action": "submit"}).status_code == 200
    assert teacher.post(base_plan, json={"name": "Later", "weight": 1}).status_code == 409
    assert head.post(base_plan + "/decision", json={"action": "approve"}).status_code == 200
    item = teacher.get(base_plan).json()["items"][0]["id"]
    with Sn() as s:
        x = s.get(E, kid_exam); x.released = True
        s.query(D.Attempt).filter_by(exam_id=kid_exam).delete()
        s.add(D.Attempt(exam_id=kid_exam, student_id=kid, deadline=D.now(), answers={}, submitted_at=D.now(), score=2)); s.commit()
    r = teacher.put(f"/api/plan-items/{item}/link", json={"exam_id": kid_exam})
    assert r.status_code == 200, r.text
    sheet = a.get(f"/api/reports/ca-sheet/{o}").json()
    assert 5.0 in [row[-1] for row in sheet["rows"]], sheet  # 2 of 4 marks scaled to 10
    later = {"title": "Soon", "starts": "2098-01-01T00:00", "ends": "2098-01-02T00:00", "minutes": 30, "question_ids": [qa]}
    soon = teacher.post(f"/api/offerings/{o}/exams", json=later).json()["id"]
    with Sn() as s:
        s.merge(D.ExamState(exam_id=soon, status="published")); s.commit()
    move = {"reason": "Power maintenance", "starts": "2098-02-01T09:00", "ends": "2098-02-01T11:00"}
    assert teacher.post(f"/api/exams/{soon}/postpone", json=move).status_code == 200
    assert teacher.post(f"/api/exams/{soon}/cancel", json={"reason": "Replaced by another"}).status_code == 200
    assert [n["kind"] for n in pupil.get("/api/exam-notices").json()][:2] == ["cancelled", "postponed"]
    assert pupil.post(f"/api/exams/{soon}/start").status_code == 409

    r = teacher.post(f"/api/reports/class/{kid_exam}/to-ca", json={"max_marks": 5})
    assert r.status_code == 409 and "CA plan" in r.json()["detail"], r.text
