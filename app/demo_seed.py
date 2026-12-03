"""Opt-in synthetic demo through normal authenticated APIs (no direct DB writes).

Usage: python -m app.demo_seed --live
Set NCET_DEMO_ADMIN_USERNAME/PASSWORD, NCET_DEMO_HOD_USERNAME/PASSWORD,
NCET_DEMO_PRINCIPAL_USERNAME/PASSWORD and NCET_DEMO_IQAC_USERNAME/PASSWORD
privately. Never put credentials in this file or in command-line arguments.
"""
import os
import secrets
import sys
from contextlib import ExitStack

import httpx

ORIGIN = "https://ncet-verifyflow.onrender.com"
DEPT = "Computer Applications"
ROWS = [
    ("1NC99BCA901DEMO", "Ananya Rao (Demo)", DEPT, 3, "Campus Helpdesk Assistant", ["Python", "SQL", "FastAPI"]),
    ("1NC99BCA902DEMO", "Karthik Shetty (Demo)", DEPT, 5, "Library Resource Finder", ["JavaScript", "HTML", "CSS"]),
    ("1NC99BCA903DEMO", "Meghana Reddy (Demo)", DEPT, 5, "Student Event Planner", ["Python", "Pandas", "Git"]),
    ("1NC99BCA904DEMO", "Nikhil Gowda (Demo)", DEPT, 1, "Study Notes Organizer", ["Java", "SQL", "Git"]),
    ("1NC99CS901DEMO", "Sanjana Hegde (Demo)", "Computer Science & Engineering", 5, "Document Search Prototype", ["Python", "Embeddings", "Docker"]),
    ("1NC99ME901DEMO", "Aditya Kulkarni (Demo)", "Mechanical Engineering", 3, "Workshop Inventory Tracker", ["CAD", "Python", "Excel"]),
]
STAFF = "demo.verifyflow.faculty"


def check(c, method, path, status=200, **kwargs):
    r = c.request(method, path, **kwargs)
    if r.status_code != status:
        # No response bodies: account creation responses can contain secrets.
        raise RuntimeError(f"{method} {path}: expected {status}, got {r.status_code}")
    print(f"DEMO QA PASS {method} {path} ({status})", flush=True)
    return r.json() if "application/json" in r.headers.get("content-type", "") else r


def session(stack, factory, username, password, role):
    c = stack.enter_context(factory())
    data = check(c, "POST", "/api/auth/login", json={"username": username, "password": password, "role": role})
    if data["user"]["role"] != role:
        raise RuntimeError("Unexpected authenticated role")
    c.headers["X-CSRF-Token"] = data["csrf"]
    check(c, "GET", "/api/auth/me")
    return c, data["user"]


def configured(role):
    key = "NCET_DEMO_" + role.upper()
    username = os.environ.get(key + "_USERNAME") or os.environ.get("NCET_BOOTSTRAP_" + role.upper() + "_USERNAME")
    password = os.environ.get(key + "_PASSWORD") or os.environ.get("NCET_BOOTSTRAP_" + role.upper() + "_PASSWORD")
    if not username or not password:
        raise RuntimeError(f"Missing private {role} credentials")
    return username, password


def pdf_bytes(title):
    import pymupdf
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "DEMONSTRATION ONLY - NOT AN OFFICIAL RECORD", fontsize=13)
        page.insert_text((72, 120), title, fontsize=12)
        page.insert_text((72, 150), "Academic Report - Sample checklist and supporting notes.")
        return doc.tobytes()


def run(factory):
    with ExitStack() as stack:
        anon = stack.enter_context(factory())
        for path in ("/", "/healthz", "/app", "/students/portal", "/students/directory"):
            check(anon, "GET", path)
        check(anon, "GET", "/api/users", 401)
        admin, _ = session(stack, factory, *configured("admin"), "admin")
        hod, hod_user = session(stack, factory, *configured("hod"), "hod")
        principal, _ = session(stack, factory, *configured("principal"), "principal")
        iqac, _ = session(stack, factory, *configured("iqac"), "iqac")
        if hod_user["department"] != DEPT:
            raise RuntimeError("Configured HOD is not assigned to Computer Applications")
        accounts = check(admin, "GET", "/api/users")["items"]
        existing = {u["username"].lower() for u in accounts}
        reserved = {row[0].lower() for row in ROWS} | {STAFF}
        # Never overwrite real or partially seeded accounts.
        if existing & reserved:
            print("DEMO QA STOP: reserved demo accounts exist; no duplicate writes attempted.", flush=True)
            return False
        for c, paths in ((admin, ("/api/admin/integrations", "/api/audit", "/bca/manage")),
                         (hod, ("/complaints", "/api/bca/cases", "/api/tasks")),
                         (principal, ("/bca/oversight", "/api/bca/oversight", "/api/documents")),
                         (iqac, ("/api/documents", "/api/tasks"))):
            for path in paths:
                check(c, "GET", path)
        check(principal, "GET", "/api/users", 403)
        staff_password = secrets.token_urlsafe(30)
        staff_data = check(admin, "POST", "/api/users", 201, json={
            "username": STAFF, "display_name": "Ravi Prakash (Demo Faculty)", "role": "staff",
            "department": DEPT, "password": staff_password})
        staff, _ = session(stack, factory, STAFF, staff_password, "staff")
        batch = check(admin, "POST", "/api/bca/students/enroll", json={"students": [
            {"usn": usn, "full_name": name, "branch": dept, "semester": sem}
            for usn, name, dept, sem, _, _ in ROWS]})
        if batch["created"] != len(ROWS):
            raise RuntimeError("Enrollment count mismatch")
        creds = {row["usn"]: row["temporary_password"] for row in batch["credentials"]}
        students = []
        cases = []
        posts = []
        for i, (usn, name, dept, sem, project, skills) in enumerate(ROWS):
            s, _ = session(stack, factory, usn, creds[usn], "student")
            students.append(s)
            new_password = os.environ.get("NCET_DEMO_FIRST_STUDENT_PASSWORD") if i == 0 else None
            check(s, "POST", "/api/auth/change-password", json={
                "old_password": creds[usn], "new_password": new_password or secrets.token_urlsafe(30)})
            check(s, "GET", "/api/bca/me")
            check(s, "GET", "/api/users", 403)
            check(s, "PUT", "/api/bca/showcase/me", json={
                "full_name": name, "about": "Fictional demonstration profile for the VerifyFlow pilot.",
                "skills": skills, "interests": ["Software development", "Team projects"],
                "projects": [{"title": project, "description": "Illustrative academic project, not a real submission.", "technologies": skills}],
                "publish": False})
            check(s, "PUT", "/api/community/me", json={"bio": "Demo student profile; fictional data.", "skills": ", ".join(skills)})
            post = check(s, "POST", "/api/community/posts", 201, json={
                "title": "[DEMO] " + project, "description": "Synthetic academic collaboration example for demonstrating the department project board.",
                "help_needed": "Looking for help with testing and documentation."})
            posts.append(post["id"])
            subjects = ("Lab timetable clarification", "Library resource request", "Practice assessment schedule", "Project submission format", "Software lab access", "Workshop schedule")
            case = check(s, "POST", "/api/bca/cases", 201, json={
                "category": "request", "subject": "[DEMO] " + subjects[i],
                "description": "Fictional student service request for demonstrating the workflow. No actual complaint is being made."})
            cases.append(case["reference"])
            check(s, "GET", "/api/bca/cases/" + case["reference"])
            check(s, "GET", "/api/alerts/inbox")
        check(students[0], "GET", "/api/bca/cases/" + cases[1], 404)
        check(students[1], "POST", f"/api/community/posts/{posts[0]}/comments", 201, json={"message": "[DEMO] I can help with test cases and documentation."})
        for i, state in ((1, "in_review"), (2, "resolved"), (3, "closed")):
            check(hod, "POST", f"/api/bca/cases/{cases[i]}/messages", json={"message": "[DEMO] Request acknowledged; example response only."})
            check(hod, "PATCH", f"/api/bca/cases/{cases[i]}/status", json={"status": state, "note": "[DEMO] Illustrative status transition."})
        check(principal, "GET", f"/api/bca/cases/{cases[0]}", 403)
        check(hod, "PUT", f"/api/bca/students/{ROWS[0][0]}/priority", json={"stars": 2})
        names = ["demo-academic-report.pdf", "demo-lab-inventory.pdf", "demo-course-outcomes.pdf"]
        created = check(hod, "POST", "/api/tasks/batches", 201, data={"title": "[DEMO] Department academic records"},
                        files=[("files", (name, pdf_bytes(name), "application/pdf")) for name in names])
        tasks = check(hod, "GET", "/api/tasks")["items"]
        ids = [t["id"] for t in tasks if t["batch_id"] == created["batch_id"]]
        if len(ids) != len(names):
            raise RuntimeError("Task batch readback mismatch")
        rules = [{"id": "header", "title": "Mandatory heading", "type": "required_heading", "required": True, "value": "Academic Report", "instructions": ""}]
        check(hod, "POST", "/api/tasks/assign", json={"task_ids": ids, "staff_id": staff_data["id"], "notes": "[DEMO] Prepare a sample academic report.", "rules": rules})
        check(staff, "GET", f"/api/tasks/{ids[0]}/reference")
        check(staff, "POST", f"/api/tasks/{ids[0]}/submit", 201, files={"file": ("demo-completed.pdf", pdf_bytes("Sample completion"), "application/pdf")})
        check(hod, "POST", f"/api/tasks/{ids[1]}/hold", params={"hold": "true"})
        for title in ("Academic audit sample", "Course outcomes sample"):
            result = check(staff, "POST", "/api/documents", 201, data={"title": "[DEMO] " + title, "category": "Academic Audit",
                           "year": "2026-27", "description": "Fictional academic document for demonstration only."},
                           files={"file": ("demo-report.pdf", pdf_bytes(title), "application/pdf")})
            check(staff, "GET", f"/api/documents/{result['id']}/file")
        for c, paths in ((admin, ("/api/users", "/api/audit", "/api/bca/students")),
                         (hod, ("/api/bca/cases", "/api/tasks/dashboard", "/api/tasks/staff")),
                         (staff, ("/api/tasks", "/api/tasks/notifications/inbox", "/api/documents")),
                         (principal, ("/api/bca/oversight", "/api/community/posts")),
                         (iqac, ("/api/documents", "/api/community/posts"))):
            for path in paths:
                check(c, "GET", path)
        print("DEMO QA COMPLETE: synthetic records created; external AI, worker completion and browser clicks require separate verification.", flush=True)
        return True


def main():
    if "--live" not in sys.argv:
        raise SystemExit("Explicit --live required. Read module instructions first.")
    run(lambda: httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, timeout=90))


if __name__ == "__main__":
    main()
