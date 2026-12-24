# JobBoard — Campus Placement & Recruitment Portal

A full-stack campus placement management platform connecting **students**, **recruiting companies**, and **placement cell administrators** in a single workflow—from company onboarding and eligibility-gated job drives to semantic resume matching, interview scheduling, and automated reporting.

**Live Demo:** [jobboard-placement-portal.onrender.com](https://jobboard-placement-portal.onrender.com/)

---

## Core Capabilities

### For Students
- **Eligibility-Filtered Drive Discovery** — Browse approved placement drives filtered automatically by CGPA cutoff, eligible department/branch, and application deadlines.
- **Semantic Resume Matching** — Upload a PDF resume (up to 5 MB) to extract skills and compute a cosine-similarity match score against each drive using `all-MiniLM-L6-v2` embeddings (`Great` > 75%, `Good` 50–75%, `Weak` < 50%).
- **Application Lifecycle Tracking** — Apply to eligible drives, withdraw pending applications, track shortlist/selection updates, view placement history, and export application history to CSV.

### For Companies (Recruiters)
- **Drive Publishing & Management** — Create placement drives with role details, required skills, eligible branches, minimum CGPA, compensation, open postings, and deadlines; close drives when hiring finishes.
- **Applicant Screening & Interviews** — Review applicant profiles and resumes, update application statuses (`shortlisted`, `selected`, `rejected`), schedule interviews with date/time/location, and export applicant rosters as CSV.
- **Monthly Placement Reports** — Automated monthly HTML placement summaries delivered via email.

### For Placement Cell Admins
- **Approval Governance** — Approve or reject newly registered companies and submitted placement drives before they go live to students.
- **Placement Analytics** — Track total students, companies, drives, placed counts, and average/median salary packages across campus.
- **User & Reminder Controls** — Search students/companies, activate or deactivate user accounts, view placed student records, and trigger interview reminder emails.

---

## Architecture & Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Vue.js, ES6+ JavaScript, HTML5, Bootstrap 5 |
| **Backend API** | Flask, Flask-SQLAlchemy, Flask-Login, Flask-Limiter, Flask-Caching, Flask-Mail |
| **Database** | SQLite (`portal.db`) |
| **Resume Parsing & Matching** | `pypdf` (up to 5 pages), `FastEmbed` (`sentence-transformers/all-MiniLM-L6-v2`) |
| **Background Jobs & Scheduling** | Celery, Celery Beat, Redis |
| **Testing & Quality** | Pytest (116 tests), Pytest-Flask, Ruff, Black, GitHub Actions |
| **Deployment** | Docker, Docker Compose, Gunicorn, Render |

### Key Design Details
- **Access Control & Security:** Session-based authentication (`Flask-Login`) with `@role_required` route guards, password hashing via `werkzeug.security`, IP-based login rate limiting (`Flask-Limiter`, 5 attempts/minute), and mandatory `SECRET_KEY` and `ADMIN_PASSWORD` environment configuration (no hardcoded defaults).
- **Resume Similarity Scoring:** `backend/resume_parser.py` extracts text from uploaded PDFs and matches skills against a seed vocabulary plus skills parsed from active drives. `backend/matching.py` embeds student skills/branch and drive details with `all-MiniLM-L6-v2` to rank drive fit. *(Note: similarity scores are advisory fit indicators and do not override hard eligibility rules; scanned/image-only PDFs without selectable text are not parsed.)*
- **Asynchronous Processing:** Long-running CSV exports, interview reminder emails, and scheduled monthly company reports run out-of-band via Celery workers backed by Redis, with task status polling endpoints.
- **Caching:** `Flask-Caching` uses `SimpleCache` by default and can switch to `RedisCache` via environment configuration.

---

## Data Model

```
User (id, email, password_hash, role, contact_no, is_active)
 ├── StudentProfile (id, name, user_id, dept, dob, year, cgpa, resume_path)
 │    └── Application (application_id, student_id, drive_id, status, appl_date)
 │         └── Interview (interview_id, company_id, student_id, application_id, date, time, location, status)
 └── CompanyProfile (id, name, user_id, website, field, location, approval_status)
      └── PlacementDrive (drive_id, company_id, jobtitle, job_desc, open_postings, skills, branches, cgpa_above, salary, deadline, status)
```

---

## API Overview

| Prefix | Responsibilities |
|---|---|
| `/auth` | `POST /register`, `POST /login` (rate-limited), `GET /check`, `POST /logout` |
| `/student` | Dashboard metrics, company browsing/search, all/eligible drives with match scores, profile & resume upload/download, apply/withdraw, placement history, CSV export & status |
| `/company` | Dashboard metrics, create/close drives, applicant review, application status updates, interview scheduling, CSV export & status |
| `/admin` | Analytics dashboard, student/company search & listing, company & drive approval, user activation toggle, placement records, interview reminders |

---

## Local Setup

### Prerequisites
- Python 3.10+
- Redis (optional; required only for Celery background workers/beat and shared rate-limit storage)
- MailHog or an SMTP server (optional; for testing email delivery)

### 1. Clone and Install
```bash
git clone https://github.com/chay123-crypto/JobBoard-Placement-Portal.git
cd JobBoard-Placement-Portal
python -m venv venv
# Windows PowerShell: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Required Environment Variables
```powershell
# Windows PowerShell
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:ADMIN_PASSWORD = Read-Host "Choose initial admin password"
```

```bash
# macOS / Linux
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export ADMIN_PASSWORD="choose-a-strong-unique-password"
```

Optional environment variables:
- `REDIS_URL` / `RATELIMIT_STORAGE_URI` — Redis connection URI for Celery and shared rate limiting (defaults to in-memory rate limiting).
- `CACHE_TYPE` / `CACHE_REDIS_URL` — Set `CACHE_TYPE=RedisCache` to back `Flask-Caching` with Redis instead of `SimpleCache`.

### 3. Initialize the Database
```bash
python -m backend.init_db
```
Creates `portal.db` and the admin account (`admin@placement.in`) using `ADMIN_PASSWORD`.

To include demo student/company accounts and a sample approved drive (also available via one-click login on the UI):
```bash
python -m backend.init_db --seed-demo
```
- Demo Student: `demo.student@placement.in` / `DemoAccess123!`
- Demo Company: `demo.company@placement.in` / `DemoAccess123!`

*(Demo credentials are public—do not use them for private or production data.)*

### 4. Start the Server
```bash
python app.py
```
Open `http://localhost:5000`.

To run background tasks alongside the web server:
```bash
celery -A backend.tasks.celery_app worker --loglevel=info
celery -A backend.celeryset beat --loglevel=info
```

---

## Docker & Deployment

### Docker Compose (App + Redis + MailHog + Celery)
```bash
docker compose up --build
```
Exposes the web app on port `5000` and MailHog web UI on port `8025`.

### Production / Render
The included `Dockerfile` initializes the database, seeds demo accounts, and serves the app with Gunicorn on port `5000`. Set `SECRET_KEY` and `ADMIN_PASSWORD` in your deployment environment variables. For persistent SQLite and resume storage across redeployments, attach a persistent disk or externalize the database and file store.

---

## Testing & CI

The test suite includes **116 Pytest tests** covering authentication, role-based access control, drive eligibility, application workflows, caching, semantic resume matching, and Celery tasks using an isolated in-memory SQLite database.

```bash
python -m pytest tests/ -v
```

GitHub Actions (`.github/workflows/integration.yml`) runs Ruff linting, Black formatting, and the full Pytest suite on every push and pull request to `main`.

---

## Project Structure

```
JobBoard-Placement-Portal/
├── app.py                     # Flask application factory and blueprint registration
├── backend/
│   ├── models/models.py       # SQLAlchemy models (User, StudentProfile, CompanyProfile, PlacementDrive, Application, Interview)
│   ├── routes/                # Role-scoped blueprints (auth, student, company, admin)
│   ├── matching.py            # FastEmbed semantic resume-to-drive similarity scoring
│   ├── resume_parser.py       # PDF text extraction and skill vocabulary matching
│   ├── tasks.py               # Celery async tasks (CSV exports, interview reminders, monthly reports)
│   ├── celeryset.py           # Celery and Beat schedule configuration
│   ├── cache.py               # Flask-Caching setup and invalidation helpers
│   ├── rate_limit.py          # Flask-Limiter configuration
│   ├── decorator.py           # Role-based access control decorator
│   └── init_db.py             # Database initialization and optional demo seeding
├── frontend/
│   ├── templates/index.html   # SPA entry template
│   └── static/                # Vue.js components, client routing, and styles
├── tests/                     # 116-test Pytest suite
├── bench/                     # Reproducible Locust load-test scripts and RESULTS.md
├── Dockerfile                 # Production container image (Gunicorn)
├── docker-compose.yml         # Multi-service local stack (web, Redis, MailHog, Celery)
└── requirements.txt           # Python dependencies
```

---

## Local Benchmark Results

Measured locally on WSL2 Ubuntu 26.04 LTS (Python 3.11.18, Gunicorn 21.2.0 with 4 `sync` workers, Intel i5-8250U, 16 GB host RAM) against an isolated SQLite database seeded with **10,000 students, 50 companies, 500 approved drives, and 29,907 applications** (`SEED = 42`). See [`bench/RESULTS.md`](bench/RESULTS.md) for commands and raw logs.

| Concurrency (60s each) | `GET /student/drives/eligible` Req/s | p50 (ms) | p95 (ms) | Error Rate |
|---:|---:|---:|---:|---:|
| 10 users | 0.66 (`0.83` agg) | 13,000 | 20,000 | 0.00% |
| 50 users | 0.29 (`1.26` agg) | 25,000 | 39,000 | 0.00% |
| 100 users | 0.00 (saturated) | — | — | 0 completed in 60s |

- **Primary bottleneck:** `GET /student/drives/eligible` is uncached and runs `FastEmbed` (`all-MiniLM-L6-v2`) inference over the student's PDF resume and all eligible drives on every request (`2.11s` of `2.13s` single-request latency = `98.9%` for 287 eligible drives).
