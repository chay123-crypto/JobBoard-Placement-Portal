# JobBoard-Placement-Portal Benchmark Results

## Environment

- **Host OS:** Microsoft Windows 11 Home Single Language (Build 22000)
- **Benchmark Runtime OS:** Ubuntu 26.04 LTS (WSL2)
- **CPU:** Intel(R) Core(TM) i5-8250U @ 1.60GHz (4 cores, 8 logical processors)
- **RAM:** 16,249 MB (~16 GB) host / 7.7 GiB allocated to WSL2
- **Python:** 3.11.18 (WSL2 `uv` virtualenv)
- **Server:** Gunicorn 21.2.0 (`-w 4`, `sync` workers, `--timeout 120`, bound to `127.0.0.1:5000`)
- **Load Generator:** Locust 2.20.1 (headless, 60s per concurrency tier after 12-request warm-up)
- **Database:** Isolated SQLite (`~/jb-bench/bench.db`, 6.16 MB)

## Endpoint Inspection (`GET /student/drives/eligible`)

- **Caching:** **Not cached.** Unlike `/student_dashboard`, `/view_companies`, `/all_drives`, `/student/<id>/placement`, and `/<id>/info`, `eligible()` in `backend/routes/student.py` has no `@cache.cached(...)` decorator.
- **Per-request embeddings:** **Yes.** Every call invokes `compute_match_scores(student, eligible_drives, db.session)` in `backend/matching.py`, which reads and parses the student's PDF resume (`pypdf`), queries `PlacementDrive.skills`, and runs `FastEmbed` (`sentence-transformers/all-MiniLM-L6-v2`) inference over `[student_text] + [job_text(drive) ...]` on every request.
- **Rate limiting note:** Login rate limiting (`@limiter.limit("5 per minute")` on `/auth/login`) was disabled in `bench/wsgi.py` (`RATELIMIT_ENABLED = False`) for benchmark setup only; application source files were not modified.

## Dataset Size

Generated deterministically with `bench/seed.py` (`SEED = 42`):
- **Students:** 10,000
- **Approved Companies:** 50
- **Approved Drives:** 500
- **Applications:** 29,907

## Exact Commands

```bash
# 1. Seed isolated benchmark database
SECRET_KEY=bench-only-secret-key ADMIN_PASSWORD=bench-admin-password \
  ~/.venvs/jb-bench/bin/python bench/seed.py --db ~/jb-bench/bench.db

# 2. Run Gunicorn (4 sync workers) + warmup + Locust (10, 50, 100 users, 60s each)
bash bench/run_bench.sh

# 3. Single-request stage breakdown
SECRET_KEY=bench-only-secret-key ADMIN_PASSWORD=bench-admin-password \
  BENCH_DB_PATH=/home/admin2/jb-bench/bench.db \
  FASTEMBED_CACHE_PATH=/home/admin2/jb-bench/fastembed_cache \
  ~/.venvs/jb-bench/bin/python bench/profile_one.py
```

## Raw Results

### Locust Load Test (`60s` per tier, `wait_time = between(0.1, 0.3)`)

| Concurrency | Endpoint | Requests | Failures | Error Rate | Req/s | p50 (ms) | p95 (ms) | Max (ms) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 10 users | `POST /auth/login` | 10 | 0 | 0.00% | 0.17 | 780 | 1,300 | 1,314 |
| 10 users | `GET /student/drives/eligible` | 39 | 0 | 0.00% | 0.66 | 13,000 | 20,000 | 22,973 |
| 10 users | **Aggregated** | **49** | **0** | **0.00%** | **0.83** | **12,000** | **20,000** | **22,973** |
| 50 users | `POST /auth/login` | 50 | 0 | 0.00% | 0.97 | 14,000 | 18,000 | 18,473 |
| 50 users | `GET /student/drives/eligible` | 15 | 0 | 0.00% | 0.29 | 25,000 | 39,000 | 38,941 |
| 50 users | **Aggregated** | **65** | **0** | **0.00%** | **1.26** | **16,000** | **34,000** | **38,941** |
| 100 users | **Aggregated** | **0** | **0** | **N/A (0 completed in 60s)** | **0.00** | **N/A** | **N/A** | **N/A** |

> At 100 concurrent users (spawned at 50/s), all 4 sync Gunicorn workers were saturated by concurrent `POST /auth/login` password-hash verification and `GET /student/drives/eligible` ONNX embedding inference, so 0 requests completed within the 60s test window before Locust stopped.

### Single-Request Stage Breakdown (`bench/profile_one.py`)

Measured on `student_00001@bench.local` with 287 eligible drives out of 500 total drives (warm FastEmbed model):

```text
total_drives=500 eligible=287 db_filter=0.0066s compute_match_scores=2.1054s n_plus_1_company=0.0159s total=2.1279s
```

- `compute_match_scores` accounts for **98.9%** (`2.1054s` of `2.1279s`) of single-request latency.

## Identified Bottlenecks (Not Modified)

1. **Per-request ONNX embedding inference in `GET /student/drives/eligible` (`backend/matching.py:compute_match_scores`):** Every request re-parses the student's PDF resume (`pypdf`), reloads skill vocabulary from DB, and runs `all-MiniLM-L6-v2` embeddings for the student plus all eligible drives (287 drives = `2.11s` CPU on a single request), saturating 4 sync Gunicorn workers at 10+ concurrent users (`p50 = 13s–25s`, `0.29–0.66 req/s`, and `0` completions in 60s at 100 users).
2. **No response or embedding caching on `GET /student/drives/eligible`:** Unlike other student GET routes, `/student/drives/eligible` has no `@cache.cached` decorator, and drive embeddings are not precomputed/cached when drives are created/approved.
3. **Unfiltered `PlacementDrive.query.all()` + N+1 `drive.company.name` queries (`backend/routes/student.py:298,313`):** Loads all drives instead of SQL-filtering `status="approved"`, CGPA, and deadline, and triggers a lazy `CompanyProfile` query per eligible drive (`0.0159s` for 287 drives).
4. **Password hashing contention under burst logins:** Simultaneous `/auth/login` bursts across 50–100 users compete with embedding inference for the 4 sync worker processes (`POST /auth/login` p50 rose from `780ms` at 10 users to `14,000ms` at 50 users).
