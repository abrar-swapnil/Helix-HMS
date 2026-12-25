import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATABASE_URL"] = "postgresql+psycopg://postgres:@127.0.0.1:52544/postgres"
os.environ["APP_ENV"] = "development"
os.environ["OTP_MODE"] = "demo"
os.environ["STAFF_SIGNUP_CODE"] = ""
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"
os.environ["FRONTEND_DIST"] = os.path.join(tempfile.gettempdir(), "nodist")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

c = TestClient(app)
c.headers.update({"X-Requested-With": "helix"})


def reg(role, u, email=None):
    p = {"role": role, "username": u, "password": "Str0ngPass!", "phone": "+880170000001"}
    if email:
        p["email"] = email
    r = c.post("/api/auth/register", json=p)
    d = r.json()
    if "challengeId" not in d:
        r2 = c.post("/api/auth/login", json={"username": u, "password": "Str0ngPass!", "role": role})
        print("login existing", r2.status_code)
        return r2.json()
    v = c.post("/api/auth/verify-otp", json={"challengeId": d["challengeId"], "code": d["devCode"]})
    print("verify", v.status_code)
    return v.json()


reg("admin", "padmin", "a@h.c")
reg("receptionist", "prec", "r@h.c")
r = c.post("/api/patients", json={"name": "Smoke Patient", "age": 40, "phone": "+880170000099",
                                 "gender": "female", "bloodType": "O+", "address": "1 Road"})
print("create patient:", r.status_code, r.text[:120])
pat = c.get("/api/patients").json()[0]
cc = TestClient(app)
cc.headers.update({"X-Requested-With": "helix"})
r2 = cc.post("/api/auth/register", json={"role": "patient", "username": "smokepat", "password": "Str0ngPass!",
                                        "phone": "+880170000099", "email": "smokepat@h.com"})
print("patient register:", r2.status_code, r2.text[:200])
d = r2.json()
if "challengeId" in d:
    v = cc.post("/api/auth/verify-otp", json={"challengeId": d["challengeId"], "code": d["devCode"]})
    print("verify:", v.status_code, v.text[:200])
else:
    r3 = cc.post("/api/auth/login", json={"username": "smokepat", "password": "Str0ngPass!", "role": "patient"})
    print("login:", r3.status_code, r3.text[:200])
pdf = b"%PDF-1.4 test"
r4 = cc.post(f"/api/patients/{pat['id']}/documents", files={"file": ("note.txt", pdf, "text/plain")}, data={"notes": "x"})
print("upload:", r4.status_code, r4.text[:300])
r5 = cc.get(f"/api/patients/{pat['id']}/documents")
print("list docs:", r5.status_code, r5.text[:200])
if r5.status_code == 200 and r5.json():
    did = r5.json()[0]["id"]
    r6 = cc.get(f"/api/patients/{pat['id']}/documents/{did}")
    print("download:", r6.status_code, len(r6.content), r6.content == pdf)