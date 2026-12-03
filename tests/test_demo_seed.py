from fastapi.testclient import TestClient
from app.main import app
from app.database import DBSession, User
from app.demo_seed import run, ROWS, STAFF


def test_demo_seed_api_roundtrip_and_duplicate_guard(monkeypatch):
    with DBSession() as db:
        hod = db.query(User).filter_by(username="hod").one()
        hod.department = "Computer Applications"
        db.commit()
    for role in ("admin", "hod", "principal", "iqac"):
        monkeypatch.setenv(f"NCET_DEMO_{role.upper()}_USERNAME", role)
        monkeypatch.setenv(f"NCET_DEMO_{role.upper()}_PASSWORD", "SecurePassword-123!")
    assert run(lambda: TestClient(app))
    with DBSession() as db:
        assert db.query(User).filter(User.username.in_([r[0].lower() for r in ROWS])).count() == len(ROWS)
        assert db.query(User).filter_by(username=STAFF, role="staff").count() == 1
    assert not run(lambda: TestClient(app))
