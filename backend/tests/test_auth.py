import os
os.environ.update(DATABASE_URL="sqlite:////tmp/t.db", ADMIN_EMAIL="a@x.tz", ADMIN_PASSWORD="Temporary-Pass-1!", TEMP_PASSWORD="Temporary-Pass-1!", ALLOW_EMAIL_LOGIN="1", INITIAL_PASSWORD="Temporary-Pass-1!")
from fastapi.testclient import TestClient
from app.db import Base, engine
from app.main import app

def test_first_login_and_roles():
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    with TestClient(app) as c:
        old, new = "Temporary-Pass-1!", "Brand-New-Pass-2!"
        assert c.post("/api/login", json={"email": "a@x.tz", "password": old}).status_code == 200
        assert c.get("/api/users").status_code == 403
        assert c.post("/api/password", json={"current": old, "new": new, "confirm": new}).status_code == 200
        s = {"email": "s@x.tz", "name": "Asha", "role": "student", "reg_no": "IUO/2026/0001"}
        assert c.post("/api/users", json=s).status_code == 201
        c.post("/api/logout")
        c.post("/api/login", json={"email": "s@x.tz", "password": old})
        c.post("/api/password", json={"current": old, "new": new, "confirm": new})
        assert c.get("/api/users").status_code == 403
