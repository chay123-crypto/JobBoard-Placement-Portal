"""Seed a standalone benchmark database for JobBoard-Placement-Portal.

Creates:
- 50 approved companies
- 500 approved placement drives
- 10,000 student users/profiles (with readable PDF resumes)
- ~25,000 realistic applications

Uses a fixed random seed (42) and writes to bench/bench.db by default.
"""

import argparse
import os
import random
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from app import create_app  # noqa: E402
from backend.models.models import (  # noqa: E402
    Application,
    CompanyProfile,
    PlacementDrive,
    StudentProfile,
    User,
    db,
)

SEED = 42
DEPARTMENTS = ["CSE", "IT", "ECE", "EEE", "MECH"]
SKILL_POOLS = [
    ["Python", "Flask", "SQL", "Docker", "REST API", "Git"],
    ["Python", "Machine Learning", "Pandas", "NumPy", "Scikit-learn", "SQL"],
    ["JavaScript", "TypeScript", "React", "Vue", "HTML", "CSS"],
    ["Java", "Spring", "PostgreSQL", "Linux", "Docker", "AWS"],
    ["C++", "Operating Systems", "Computer Networks", "SQL", "Linux", "Git"],
]
ROLE_TITLES = [
    "Software Engineer",
    "Backend Developer",
    "Data Analyst",
    "ML Engineer",
    "Frontend Engineer",
    "DevOps Engineer",
    "Full Stack Developer",
    "QA Automation Engineer",
]


def _make_minimal_pdf(text_lines: list[str]) -> bytes:
    """Build a minimal valid single-page PDF containing selectable text."""
    escaped = []
    for i, line in enumerate(text_lines):
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        y = 740 - i * 18
        escaped.append(f"BT /F1 12 Tf 50 {y} Td ({safe}) Tj ET")
    stream_data = "\n".join(escaped).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        f"4 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
        + stream_data
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(buf)


def create_sample_resumes(resume_dir: Path) -> list[str]:
    resume_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for idx, skills in enumerate(SKILL_POOLS):
        pdf_path = resume_dir / f"resume_profile_{idx}.pdf"
        lines = [
            f"Candidate Resume Profile {idx + 1}",
            "Education: B.Tech Computer Science and Engineering, CGPA: 8.5",
            f"Technical Skills: {', '.join(skills)}",
            "Experience: Built REST APIs, data pipelines, and automated test suites.",
        ]
        pdf_path.write_bytes(_make_minimal_pdf(lines))
        paths.append(str(pdf_path.resolve()))
    return paths


def seed_benchmark_db(
    db_path: Path,
    num_students: int = 10_000,
    num_companies: int = 50,
    num_drives: int = 500,
    apps_per_student_max: int = 5,
) -> None:
    t0 = time.perf_counter()
    rng = random.Random(SEED)

    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    resume_paths = create_sample_resumes(db_path.parent / "resumes")

    app, _ = create_app(
        {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.resolve()}",
            "SECRET_KEY": "bench-seed-secret",
            "ADMIN_PASSWORD": "bench-admin-password",
            "RATELIMIT_ENABLED": False,
        }
    )

    shared_pw_hash = generate_password_hash("BenchPassword123!")

    with app.app_context():
        # 1. Seed companies (users + profiles)
        company_users = []
        for i in range(1, num_companies + 1):
            company_users.append(
                User(
                    email=f"company_{i:03d}@bench.local",
                    password_hash=shared_pw_hash,
                    role="company",
                    contact_no=f"80000{i:05d}",
                    is_active=True,
                )
            )
        db.session.add_all(company_users)
        db.session.flush()

        companies = []
        fields = ["Software", "FinTech", "Analytics", "Cloud", "Semiconductors"]
        cities = ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Gurugram"]
        for i, u in enumerate(company_users, start=1):
            companies.append(
                CompanyProfile(
                    name=f"BenchCorp {i:03d}",
                    user_id=u.id,
                    website=f"https://benchcorp{i}.example.com",
                    field=rng.choice(fields),
                    location=rng.choice(cities),
                    approval_status="approved",
                )
            )
        db.session.add_all(companies)
        db.session.flush()

        # 2. Seed 500 approved drives
        drives = []
        now = datetime.now()
        for i in range(1, num_drives + 1):
            comp = companies[(i - 1) % len(companies)]
            branch_count = rng.randint(2, 4)
            branches = ",".join(rng.sample(DEPARTMENTS, branch_count))
            skills = ", ".join(rng.choice(SKILL_POOLS))
            title = rng.choice(ROLE_TITLES)
            drives.append(
                PlacementDrive(
                    company_id=comp.id,
                    jobtitle=f"{title} #{i}",
                    job_desc=f"Work on scalable {title.lower()} systems using {skills}.",
                    open_postings=rng.randint(2, 20),
                    skills=skills,
                    branches=branches,
                    cgpa_above=round(rng.uniform(6.0, 8.5), 1),
                    salary=round(rng.uniform(6.0, 28.0), 1),
                    age_cat=rng.choice([24, 25, 26]),
                    deadline=now + timedelta(days=rng.randint(15, 90)),
                    status="approved",
                )
            )
        db.session.add_all(drives)
        db.session.flush()

        # 3. Seed 10,000 students (users + profiles)
        student_users = []
        for i in range(1, num_students + 1):
            student_users.append(
                User(
                    email=f"student_{i:05d}@bench.local",
                    password_hash=shared_pw_hash,
                    role="student",
                    contact_no=f"9{i:09d}",
                    is_active=True,
                )
            )
        db.session.add_all(student_users)
        db.session.flush()

        students = []
        for i, u in enumerate(student_users, start=1):
            students.append(
                StudentProfile(
                    name=f"Student {i:05d}",
                    user_id=u.id,
                    dept=rng.choice(DEPARTMENTS),
                    dob=date(rng.randint(2002, 2005), rng.randint(1, 12), rng.randint(1, 28)),
                    year=rng.choice([3, 4]),
                    cgpa=round(rng.uniform(6.0, 9.8), 2),
                    resume_path=resume_paths[(i - 1) % len(resume_paths)],
                )
            )
        db.session.add_all(students)
        db.session.flush()

        # 4. Seed realistic applications (eligible drives per student, up to apps_per_student_max)
        # Index drives by branch for fast realistic matching
        drives_by_branch = {d: [] for d in DEPARTMENTS}
        for dr in drives:
            for b in dr.branches.split(","):
                drives_by_branch[b].append(dr)

        statuses = ["applied", "applied", "applied", "shortlisted", "rejected", "selected"]
        applications = []
        for st in students:
            pool = [d for d in drives_by_branch[st.dept] if st.cgpa >= d.cgpa_above]
            if not pool:
                continue
            k = min(len(pool), rng.randint(1, apps_per_student_max))
            for dr in rng.sample(pool, k):
                applications.append(
                    Application(
                        student_id=st.id,
                        drive_id=dr.drive_id,
                        status=rng.choice(statuses),
                    )
                )
        db.session.bulk_save_objects(applications)
        db.session.commit()

        elapsed = time.perf_counter() - t0
        print(
            f"Seeded {db_path}: {num_students} students, {num_companies} companies, "
            f"{num_drives} approved drives, {len(applications)} applications in {elapsed:.2f}s"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(Path(__file__).resolve().parent / "bench.db"))
    args = parser.parse_args()
    seed_benchmark_db(Path(args.db))
