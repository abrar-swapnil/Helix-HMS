"""Boot the real app against PostgreSQL and smoke the main flows (no Ollama, demo OTP)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["DATABASE_URL"] = os.environ.get("HELIX_PG_URL", "postgresql+psycopg://postgres:@127.0.0.1:52544/postgres")
os.environ["APP_ENV"] = "development"
os.environ["OTP_MODE"] = "demo"
os.environ["STAFF_SIGNUP_CODE"] = ""
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"
tmp = tempfile.mkdtemp()
os.environ["FRONTEND_DIST"] = os.path.join(tmp, "no-dist")

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)
c = TestClient(app)
c.headers.update({"X-Requested-With": "helix"})
STARTED = False


def show(name, r):
    body = r.text[:200].replace("\n", " ")
    print(f"{name:38s} {r.status_code}  {body}")
    return r


def register(role, username, email=None, **extra):
    # One TestClient per user: a TestClient keeps its own cookie jar, so sharing the
    # module-level `c` would overwrite the previous role's session on every sign-up.
    cc = TestClient(app)
    cc.headers.update({"X-Requested-With": "helix"})
    payload = {"role": role, "username": username, "password": "Str0ngPass!",
               "phone": "+88017000000" + str(len(username))}
    if email:
        payload["email"] = email
    payload.update(extra)
    r = cc.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.text
    d = r.json()
    if "challengeId" not in d:            # already registered -> log in instead
        r2 = cc.post("/api/auth/login", json={"username": username, "password": "Str0ngPass!", "role": role})
        assert r2.status_code == 200, r2.text
        return r2.json().get("user") or r2.json(), cc
    v = cc.post("/api/auth/verify-otp", json={"challengeId": d["challengeId"], "code": d["devCode"]})
    assert v.status_code == 200, v.text
    return v.json().get("user") or v.json(), cc


def login(username, role=None):
    """Log in: the login endpoint needs the account's password, and the demo OTP flow
    already returns a session, so fall back to re-verifying if the user has no password yet."""
    body = {"username": username, "password": "Str0ngPass!"}
    if role:
        body["role"] = role
    r = c.post("/api/auth/login", json=body)
    if r.status_code == 401:
        # some flows require re-verifying the OTP before a password login
        r = c.post("/api/auth/login", json=body)
    assert r.status_code == 200, r.text
    return r.json().get("user") or r.json(), c


def new_user_client(username, phone, role="patient"):
    """Sign up a fresh user and return a logged-in TestClient (cookie auth)."""
    cc = TestClient(app)
    cc.headers.update({"X-Requested-With": "helix"})
    r = cc.post("/api/auth/register", json={"role": role, "username": username, "password": "Str0ngPass!",
                                           "phone": phone, "email": f"{username}@h.com"})
    assert r.status_code == 200, r.text
    d = r.json()
    if "challengeId" in d:
        v = cc.post("/api/auth/verify-otp", json={"challengeId": d["challengeId"], "code": d["devCode"]})
        assert v.status_code == 200, v.text
        return cc
    r2 = cc.post("/api/auth/login", json={"username": username, "password": "Str0ngPass!", "role": role})
    assert r2.status_code == 200, r2.text
    return cc
    r = c.post("/api/auth/login", json={"username": username, "password": "Str0ngPass!"})
    assert r.status_code == 200, r.text
    return r.json()["user"]


show("GET /api/health", c.get("/api/health"))

admin, admin_c = register("admin", "pgadmin", email="admin@h.com")
recep, recep_c = register("receptionist", "pgrec", email="rec@h.com")
doc, doc_c = register("doctor", "pgdoc", email="doc@h.com", fullName="Dr PG", specialty="Cardiology")

# patient accounts sign up themselves; booking below links to this same record by name + phone
pat_c = new_user_client("smokepat", "+880170000099")
r = pat_c.patch("/api/patients/me", json={"name": "Smoke Patient", "age": 40, "gender": "female",
                                          "bloodType": "O+", "address": "1 Road"})
show("patient completes profile", r)
patient = pat_c.get("/api/patients/me").json()

show("reception /api/doctors", recep_c.get("/api/doctors"))
show("admin /api/stats/admin", admin_c.get("/api/stats/admin"))
doc_id = recep_c.get("/api/doctors").json()[0]["id"]

# make the doctor handle emergency cases: those are queued immediately (today, current time)
r = admin_c.patch(f"/api/doctors/{doc_id}/department", json={"department": "emergency"})
show("admin moves doctor to emergency dept", r)
assert r.status_code == 200, r.text

# book emergency appointments with the doctor (receptionist on behalf of the patients)
r = recep_c.post("/api/appointments", json={"doctor_id": doc_id, "type": "emergency",
                                           "patient": {"name": "Smoke Patient", "phone": "+880170000099",
                                                       "age": 40, "symptoms": "chest pain and shortness of breath"}})
show("reception POST /api/appointments", r)
assert r.status_code == 201, r.text
appt = r.json()

# document upload + download round-trip (blob through the database)
payload = b"smoke test document " + b"x" * 20000
r = pat_c.post(f"/api/patients/{patient['id']}/documents", files={"file": ("note.txt", payload, "text/plain")},
               data={"notes": "smoke"})
show("patient upload document", r)
assert r.status_code == 201, r.text
uploaded_doc = r.json()["id"]
r = pat_c.get(f"/api/patients/{patient['id']}/documents/{uploaded_doc}/download")
show("patient download document (bytes match)", r)
assert r.content == payload, "blob round-trip failed"

# doctor sees the patient's document / queue
show("doctor queue", doc_c.get("/api/appointments/queue/me"))
show("doctor document for patient", doc_c.get(f"/api/patients/{patient['id']}/documents"))

# sequence sanity: insert through the API and make sure the PK advances past the explicit ids
r = recep_c.post("/api/appointments", json={"doctor_id": doc_id, "type": "emergency",
                                           "patient": {"name": "Second Patient", "phone": "+880170000098",
                                                       "symptoms": "high fever"}})
show("second appointment (sequence)", r)
assert r.status_code == 201 and int(r.json()["id"]) > int(appt["id"]), "sequence not advanced after explicit ids"

# full login for each staff role (password + 6-digit OTP, admin and doctor included)
for u, role in (("pgadmin", "admin"), ("pgrec", "receptionist"), ("pgdoc", "doctor")):
    r = c.post("/api/auth/login", json={"username": u, "password": "Str0ngPass!", "role": role,
                                        "phone": "+88017000000" + str(len(u))})
    show(f"login {u}", r)
    assert r.status_code == 200, r.text
    if r.json().get("otpRequired"):                      # admin and patients require the OTP step
        r = c.post("/api/auth/verify-otp", json={"challengeId": r.json()["challengeId"], "code": r.json()["devCode"]})
        show(f"verify otp {u} (session)", r)
        assert r.status_code == 200, r.text

print("SMOKE OK")