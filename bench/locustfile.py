"""Locust load test for GET /student/drives/eligible.

Each simulated user logs in once during on_start with a distinct seeded
student account, then repeatedly requests GET /student/drives/eligible.
"""

import itertools
import threading

from locust import HttpUser, between, task

_counter = itertools.count(1)
_lock = threading.Lock()


class StudentUser(HttpUser):
    wait_time = between(0.1, 0.3)

    def on_start(self):
        with _lock:
            idx = ((next(_counter) - 1) % 10_000) + 1
        self.email = f"student_{idx:05d}@bench.local"
        resp = self.client.post(
            "/auth/login",
            json={"email": self.email, "password": "BenchPassword123!"},
            name="/auth/login",
        )
        if resp.status_code != 200:
            resp.failure(f"Login failed for {self.email}: {resp.status_code} {resp.text}")

    @task
    def get_eligible_drives(self):
        with self.client.get(
            "/student/drives/eligible",
            name="/student/drives/eligible",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Unexpected status {resp.status_code}")
