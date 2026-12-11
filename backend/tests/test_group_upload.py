"""Uploading a group's documents: visible to that group (and the uploader), refused for groups you're not in."""
from app.db import connect
from tests.test_platform import login, user_id


def test_upload_to_own_group_only():
    admin = login("gu-admin@x.test", "admin")
    gid = admin.post("/api/groups", json={"name": "Baristas"}).json()["id"]
    inside = login("gu-in@x.test")
    outside = login("gu-out@x.test")
    assert admin.post(f"/api/groups/{gid}/members", json={"email": "gu-in@x.test"}).status_code in (200, 201)

    assert inside.get("/api/groups/mine").json() == [{"name": "Baristas", "principal": "group:baristas"}]
    assert outside.get("/api/groups/mine").json() == []
    r = inside.post("/api/upload", files={"file": ("shift-guide.md", b"# Shift guide\nTamp at 15 kg.")}, data={"visibility": "group:baristas"})
    assert r.status_code == 200, r.text
    with connect() as conn:
        allowed = conn.execute("SELECT allowed FROM documents WHERE name = 'shift-guide.md'").fetchone()[0]
    assert set(allowed) == {"group:baristas", "gu-in@x.test"}
    bad = outside.post("/api/upload", files={"file": ("x.md", b"# x")}, data={"visibility": "group:baristas"})
    assert bad.status_code == 422 and user_id("gu-out@x.test")
