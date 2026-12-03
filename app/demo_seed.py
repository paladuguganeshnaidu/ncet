"""Opt-in synthetic demo through normal authenticated APIs (no direct DB writes).

Usage: python -m app.demo_seed --live
Set NCET_DEMO_ADMIN_USERNAME/PASSWORD, NCET_DEMO_HOD_USERNAME/PASSWORD,
NCET_DEMO_PRINCIPAL_USERNAME/PASSWORD and NCET_DEMO_IQAC_USERNAME/PASSWORD
privately. Never put credentials in this file or in command-line arguments.
"""
import os
import secrets
import sys
import time
from contextlib import ExitStack

import httpx

ORIGIN = "https://ncet-verifyflow.onrender.com"
DEPT = "Computer Applications"
ROWS = [
    ("1NC99BCA901DEMO", "Ananya Rao (Demo)", "Computer Applications", 3, "Campus Helpdesk Assistant", ["Python","SQL","FastAPI","Git","REST APIs","HTML","CSS","JavaScript","Linux","PostgreSQL"]),
    ("1NC99BCA902DEMO", "Karthik Shetty (Demo)", "Computer Applications", 5, "Library Resource Finder", ["JavaScript","HTML","CSS","React","Node.js","Express","MongoDB","Git","UI Design","REST APIs"]),
    ("1NC99BCA903DEMO", "Meghana Reddy (Demo)", "Computer Applications", 7, "Student Event Planner", ["Python","Pandas","Git","Flask","SQLite","Excel","Data Visualization","HTML","CSS","Testing"]),
    ("1NC99BCA904DEMO", "Nikhil Gowda (Demo)", "Computer Applications", 1, "Study Notes Organizer", ["Java","SQL","Git","Spring Boot","HTML","CSS","JDBC","OOP","JUnit","Linux"]),
    ("1NC99BCA905DEMO", "Aishwarya Kumar (Demo)", "Computer Applications", 3, "Attendance Analytics Dashboard", ["Python","Pandas","NumPy","SQL","Power BI","Excel","Matplotlib","Git","Statistics","Data Cleaning"]),
    ("1NC99BCA906DEMO", "Rohan Prasad (Demo)", "Computer Applications", 5, "Campus Lost and Found", ["React","TypeScript","Firebase","CSS","Git","Figma","JavaScript","REST APIs","Accessibility","Testing"]),
    ("1NC99BCA907DEMO", "Deepika Nair (Demo)", "Computer Applications", 7, "Digital Lab Manual", ["HTML","CSS","JavaScript","Markdown","Git","Figma","Python","Technical Writing","Accessibility","Responsive Design"]),
    ("1NC99BCA908DEMO", "Varun Bhat (Demo)", "Computer Applications", 1, "Expense Tracker", ["Java","Kotlin","Android","SQLite","Git","OOP","UI Design","REST APIs","Testing","Gradle"]),
    ("1NC99BCA909DEMO", "Sneha Patil (Demo)", "Computer Applications", 3, "Placement Preparation Portal", ["Python","Django","PostgreSQL","HTML","CSS","JavaScript","Git","Docker","REST APIs","Testing"]),
    ("1NC99BCA910DEMO", "Manoj Reddy (Demo)", "Computer Applications", 5, "Course Feedback Dashboard", ["Python","Flask","SQL","Pandas","Chart.js","HTML","CSS","JavaScript","Git","Data Visualization"]),
    ("1NC99BCA911DEMO", "Ishita Menon (Demo)", "Computer Applications", 7, "College Club Directory", ["React","Node.js","TypeScript","MongoDB","Git","CSS","Figma","REST APIs","Testing","Accessibility"]),
    ("1NC99BCA912DEMO", "Arjun Nayak (Demo)", "Computer Applications", 1, "Quiz Practice Platform", ["Python","FastAPI","PostgreSQL","JavaScript","HTML","CSS","Git","Docker","Pytest","REST APIs"]),
    ("1NC99CS901DEMO", "Sanjana Hegde (Demo)", "Computer Science & Engineering", 3, "Document Search Prototype", ["Python","Embeddings","Docker","PyTorch","Transformers","RAG","FastAPI","Vector Search","Git","SQL"]),
    ("1NC99CS902DEMO", "Vikram Rao (Demo)", "Computer Science & Engineering", 5, "Network Monitoring Dashboard", ["Python","Linux","Networking","Wireshark","SQL","Docker","Git","FastAPI","Prometheus","Grafana"]),
    ("1NC99CS903DEMO", "Neha Joshi (Demo)", "Computer Science & Engineering", 7, "Image Classification Lab", ["Python","PyTorch","NumPy","OpenCV","scikit-learn","Matplotlib","Git","CUDA","Pandas","Jupyter"]),
    ("1NC99CS904DEMO", "Harish Kumar (Demo)", "Computer Science & Engineering", 1, "Cloud Cost Explorer", ["Python","AWS","Docker","Linux","Git","Terraform","SQL","FastAPI","Pandas","CI/CD"]),
    ("1NC99CS905DEMO", "Pooja Reddy (Demo)", "Computer Science & Engineering", 3, "Accessible Campus Maps", ["TypeScript","React","CSS","Figma","Git","Accessibility","GeoJSON","Node.js","Testing","REST APIs"]),
    ("1NC99CS906DEMO", "Siddharth Jain (Demo)", "Computer Science & Engineering", 5, "Code Review Assistant", ["Python","LLMs","Prompt Engineering","Git","FastAPI","Docker","Pytest","Linux","JSON","REST APIs"]),
    ("1NC99ME901DEMO", "Aditya Kulkarni (Demo)", "Mechanical Engineering", 7, "Workshop Inventory Tracker", ["CAD","Python","Excel","SolidWorks","AutoCAD","SQL","Git","Engineering Drawing","MATLAB","Data Analysis"]),
    ("1NC99ME902DEMO", "Kavya Desai (Demo)", "Mechanical Engineering", 1, "Thermal Analysis Lab", ["MATLAB","Python","ANSYS","Excel","CAD","Thermodynamics","Data Analysis","Simulation","Technical Writing","Git"]),
    ("1NC99ME903DEMO", "Rahul Hegde (Demo)", "Mechanical Engineering", 3, "Robotics Assembly Prototype", ["SolidWorks","Arduino","C++","CAD","Python","Sensors","Robotics","Git","MATLAB","Prototyping"]),
    ("1NC99ME904DEMO", "Tanvi Prakash (Demo)", "Mechanical Engineering", 5, "Energy Monitoring Prototype", ["Python","MATLAB","Excel","Arduino","Sensors","CAD","Data Visualization","SQL","Git","Simulation"]),
    ("1NC99ME905DEMO", "Pranav Shetty (Demo)", "Mechanical Engineering", 7, "Maintenance Planning Tool", ["Excel","Python","SQL","CAD","SolidWorks","Data Analysis","Git","Project Planning","MATLAB","Technical Writing"]),
    ("1NC99ME906DEMO", "Nandita Rao (Demo)", "Mechanical Engineering", 1, "Design Optimization Study", ["CAD","ANSYS","MATLAB","Python","SolidWorks","Simulation","Excel","Data Analysis","Git","Engineering Drawing"]),
]
STAFF = "demo.verifyflow.faculty"
EXTRA_STAFF = (("demo.verifyflow.faculty2", "Lakshmi Rao (Demo Faculty)"), ("demo.verifyflow.faculty3", "Suresh Bhat (Demo Faculty)"), ("demo.verifyflow.faculty4", "Priya Menon (Demo Faculty)"))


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
    # The opt-in Render runner uses loopback HTTP only; production cookies remain Secure externally.
    if isinstance(c, httpx.Client) and str(c.base_url).startswith("http://127.0.0.1:"):
        for cookie in c.cookies.jar:
            if cookie.name == "ncet_session":
                cookie.secure = False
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
        reserved = {row[0].lower() for row in ROWS} | {STAFF} | {u for u, _ in EXTRA_STAFF}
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
        faculty = [(staff, staff_data)]
        for username, name in EXTRA_STAFF:
            password = secrets.token_urlsafe(30)
            data = check(admin, "POST", "/api/users", 201, json={"username": username, "display_name": name, "role": "staff", "department": DEPT, "password": password})
            member, _ = session(stack, factory, username, password, "staff")
            faculty.append((member, data))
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
                "full_name": name, "about": "Fictional demonstration profile for the VerifyFlow pilot. Exploring " + project.lower() + " through hands-on academic practice. Skills and projects are illustrative, not verified qualifications.",
                "skills": skills, "interests": ["Academic projects", "Team collaboration", "Problem solving", skills[0]],
                "projects": [{"title": project, "description": "Illustrative academic project, not a real submission.", "technologies": skills}],
                "publish": True})
            check(anon, "GET", "/api/bca/directory/" + usn)
            check(anon, "GET", "/students/profile/" + usn)
            check(s, "PUT", "/api/community/me", json={"bio": "Demo student profile; fictional data.", "skills": ", ".join(skills)[:220]})
            post = check(s, "POST", "/api/community/posts", 201, json={
                "title": "[DEMO] " + project, "description": "Synthetic academic collaboration example for demonstrating the department project board.",
                "help_needed": "Looking for help with testing and documentation."})
            posts.append(post["id"])
            subjects = ("Lab timetable clarification", "Library resource request", "Practice assessment schedule", "Project submission format", "Software lab access", "Workshop schedule")
            case = check(s, "POST", "/api/bca/cases", 201, json={
                "category": ("academics", "documentation", "examinations", "request", "facilities", "other")[i % 6], "subject": "[DEMO] " + subjects[i % len(subjects)],
                "description": "Fictional student service request for demonstrating the workflow. No actual complaint is being made."})
            cases.append(case["reference"])
            check(s, "GET", "/api/bca/cases/" + case["reference"])
            check(s, "GET", "/api/alerts/inbox")
        check(students[0], "GET", "/api/bca/cases/" + cases[1], 404)
        check(students[1], "POST", f"/api/community/posts/{posts[0]}/comments", 201, json={"message": "[DEMO] I can help with test cases and documentation."})
        for i, state in ((1, "in_review"), (2, "resolved"), (3, "closed"), (5, "in_review"), (6, "resolved"), (7, "closed"), (9, "resolved"), (10, "in_review")):
            check(hod, "POST", f"/api/bca/cases/{cases[i]}/messages", json={"message": "[DEMO] Request acknowledged; example response only."})
            check(hod, "PATCH", f"/api/bca/cases/{cases[i]}/status", json={"status": state, "note": "[DEMO] Illustrative status transition."})
        check(principal, "GET", f"/api/bca/cases/{cases[0]}", 403)
        check(hod, "PUT", f"/api/bca/students/{ROWS[0][0]}/priority", json={"stars": 2})
        names = ["demo-" + name + ".pdf" for name in ("academic-report", "lab-inventory", "course-outcomes", "lesson-plan", "attendance-summary", "project-review", "library-review", "seminar-report", "assessment-plan", "workshop-summary", "department-plan", "quality-checklist")]
        created = check(hod, "POST", "/api/tasks/batches", 201, data={"title": "[DEMO] Department academic records"},
                        files=[("files", (name, pdf_bytes(name), "application/pdf")) for name in names])
        tasks = check(hod, "GET", "/api/tasks")["items"]
        ids = [t["id"] for t in tasks if t["batch_id"] == created["batch_id"]]
        if len(ids) != len(names):
            raise RuntimeError("Task batch readback mismatch")
        rules = [{"id": "header", "title": "Mandatory heading", "type": "required_heading", "required": True, "value": "Academic Report", "instructions": ""}]
        for n, (_, data) in enumerate(faculty):
            check(hod, "POST", "/api/tasks/assign", json={"task_ids": ids[n*3:(n+1)*3], "staff_id": data["id"], "notes": "[DEMO] Prepare a sample academic report.", "rules": rules})
        check(staff, "GET", f"/api/tasks/{ids[0]}/reference")
        check(staff, "POST", f"/api/tasks/{ids[0]}/submit", 201, files={"file": ("demo-completed.pdf", pdf_bytes("Sample completion"), "application/pdf")})
        check(hod, "POST", f"/api/tasks/{ids[1]}/hold", params={"hold": "true"})
        check(staff, "POST", f"/api/tasks/{ids[2]}/submit", 201, files={"file": ("demo-completed-2.pdf", pdf_bytes("Sample completion two"), "application/pdf")})
        doc_ids = []
        for title in ("Academic audit sample", "Course outcomes sample", "Lab inventory sample", "Lesson plan sample", "Workshop report sample", "Project review sample", "Library review sample", "Seminar report sample", "Attendance summary sample", "Quality checklist sample"):
            result = check(staff, "POST", "/api/documents", 201, data={"title": "[DEMO] " + title, "category": "Academic Audit",
                           "year": "2026-27", "description": "Fictional academic document for demonstration only."},
                           files={"file": ("demo-report.pdf", pdf_bytes(title), "application/pdf")})
            doc_ids.append(result["id"])
            check(staff, "GET", f"/api/documents/{result['id']}/file")
        for c, paths in ((admin, ("/api/users", "/api/audit", "/api/bca/students")),
                         (hod, ("/api/bca/cases", "/api/tasks/dashboard", "/api/tasks/staff")),
                         (staff, ("/api/tasks", "/api/tasks/notifications/inbox", "/api/documents")),
                         (principal, ("/api/bca/oversight", "/api/community/posts")),
                         (iqac, ("/api/documents", "/api/community/posts"))):
            for path in paths:
                check(c, "GET", path)
        if os.getenv("NCET_DEMO_SEED_ONCE") == "synthetic-v2":
            # Only approve after the genuine worker moves the synthetic item to a reviewable state.
            pending_docs = set(doc_ids)
            pending_tasks = {ids[0], ids[2]}
            for _ in range(18):
                records = check(hod, "GET", "/api/documents")["items"]
                for item in records:
                    if item["id"] in pending_docs and item["status"] in ("pending", "manual_review"):
                        check(hod, "POST", f"/api/documents/{item['id']}/review", json={"decision": "approved", "note": "[DEMO] Approved sample only; not an official academic record."})
                        pending_docs.remove(item["id"])
                records = check(hod, "GET", "/api/tasks")["items"]
                for item in records:
                    if item["id"] in pending_tasks and item["state"] in ("awaiting_hod", "manual_review", "correction_required"):
                        check(hod, "POST", f"/api/tasks/{item['id']}/decide", json={"decision": "approved", "note": "[DEMO] Manual review of synthetic task only."})
                        pending_tasks.remove(item["id"])
                if not pending_docs and not pending_tasks:
                    break
                time.sleep(5)
            print(f"DEMO WORKER READBACK: {len(doc_ids)-len(pending_docs)} documents and {2-len(pending_tasks)} tasks approved; remaining worker items {len(pending_docs)+len(pending_tasks)}", flush=True)
            check(principal, "GET", "/api/documents")
            check(iqac, "GET", "/api/tasks")
        print("DEMO QA COMPLETE: synthetic records created; browser clicks and external AI accuracy require separate verification.", flush=True)
        return True


def main():
    if "--live" not in sys.argv:
        raise SystemExit("Explicit --live required. Read module instructions first.")
    base = ORIGIN
    if "--render-local" in sys.argv:
        if os.getenv("NCET_DEMO_SEED_ONCE") != "synthetic-v2":
            raise SystemExit("Private opt-in flag required for Render-local execution.")
        base = "http://127.0.0.1:" + str(int(os.getenv("PORT", "10000")))
        with httpx.Client(base_url=base, timeout=5, trust_env=False) as probe:
            for _ in range(90):
                try:
                    if probe.get("/healthz").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(2)
            else:
                raise SystemExit("Demo seed skipped: local API did not become healthy.")
    run(lambda: httpx.Client(base_url=base, headers={"Origin": ORIGIN}, timeout=90, trust_env=False))


if __name__ == "__main__":
    main()
