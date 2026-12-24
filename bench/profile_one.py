"""Measure single-request stage breakdown for GET /student/drives/eligible."""

import os
import sys
import time
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.matching import compute_match_scores, get_model  # noqa: E402
from backend.models.models import PlacementDrive, StudentProfile, db  # noqa: E402
from bench.wsgi import app  # noqa: E402

if __name__ == "__main__":
    get_model()
    with app.app_context():
        st = StudentProfile.query.first()
        t0 = time.perf_counter()
        drives = PlacementDrive.query.all()
        today = date.today()
        age = today.year - st.dob.year - ((today.month, today.day) < (st.dob.month, st.dob.day))
        elig = [
            d
            for d in drives
            if not (
                st.cgpa < d.cgpa_above
                or st.dept not in d.branches.split(",")
                or (d.age_cat and d.age_cat < age)
            )
        ]
        t1 = time.perf_counter()
        compute_match_scores(st, elig, db.session)
        t2 = time.perf_counter()
        _ = [d.company.name for d in elig]
        t3 = time.perf_counter()
        print(
            f"total_drives={len(drives)} eligible={len(elig)} "
            f"db_filter={t1 - t0:.4f}s compute_match_scores={t2 - t1:.4f}s "
            f"n_plus_1_company={t3 - t2:.4f}s total={t3 - t0:.4f}s"
        )
