"""StyleIQ load tests (Locust).

Two user classes, run separately so API capacity and model-inference capacity are measured independently:

* ``ApiUser`` - an authenticated person browsing: wardrobe, dashboard, recommendations, feedback, search,
  gap analysis and budget optimisation, with realistic think time (2-8 s between actions).
* ``ImageUploadUser`` - uploads garment photos and waits for background CV analysis to finish.

Seed users first:  backend/.venv/Scripts/python loadtest/seed_users.py --users 100
Run (headless):    locust -f loadtest/locustfile.py ApiUser --headless -u 50 -r 5 -t 2m --host http://127.0.0.1:8000

Terminology: a Locust "user" is a virtual user (VU) holding a session and thinking between requests, so
50 VUs != 50 simultaneous requests. Concurrent requests ~= throughput x mean latency (Little's law).
"""

from __future__ import annotations

import io
import itertools
import random
import time

from locust import HttpUser, between, events, task
from locust.exception import StopUser
from PIL import Image, ImageDraw

PASSWORD = "LoadTest2027"
OCCASIONS = ["college", "office", "everyday_casual", "dinner", "party", "wedding", "internship"]
_user_ids = itertools.count()
SEEDED_USERS = 100


class ApiUser(HttpUser):
    wait_time = between(2, 8)

    def on_start(self) -> None:
        email = f"loadtest-{next(_user_ids) % SEEDED_USERS}@example.com"
        token = None
        for _ in range(3):  # a failed login must not turn into a stream of meaningless 401s
            r = self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}, name="auth/login")
            if r.ok:
                token = r.json()["access_token"]
                break
        if token is None:
            raise StopUser()
        self.client.headers["Authorization"] = f"Bearer {token}"
        self.outfit_ids: list[str] = []

    @task(30)
    def wardrobe(self) -> None:
        self.client.get("/api/v1/wardrobe/items", name="wardrobe/list")

    @task(8)
    def search(self) -> None:
        self.client.get(f"/api/v1/wardrobe/items?q={random.choice(['navy', 'shirt', 'black', 'kurta'])}",
                        name="wardrobe/search")

    @task(10)
    def dashboard(self) -> None:
        self.client.get("/api/v1/analytics/dashboard", name="analytics/dashboard")

    @task(8)
    def profile(self) -> None:
        self.client.get("/api/v1/profile", name="profile")

    @task(20)
    def recommend(self) -> None:
        r = self.client.post("/api/v1/outfits/recommendations", name="outfits/recommendations",
                             json={"occasion": random.choice(OCCASIONS), "count": 4, "use_weather": False})
        if r.ok:
            self.outfit_ids = [o["id"] for o in r.json()["outfits"]]

    @task(8)
    def feedback(self) -> None:
        if self.outfit_ids:
            self.client.post(f"/api/v1/outfits/{random.choice(self.outfit_ids)}/feedback", name="outfits/feedback",
                             json={"kind": random.choice(["like", "dislike"])})

    @task(3)
    def gaps(self) -> None:
        self.client.post("/api/v1/insights/gaps", name="insights/gaps")

    @task(2)
    def optimise(self) -> None:
        self.client.post("/api/v1/optimization/runs", name="optimization/run",
                         json={"budget": random.choice([1500, 3000, 5000])})


def _garment_png(seed: int) -> bytes:
    rnd = random.Random(seed)
    img = Image.new("RGB", (480, 480), (236, 234, 230))
    d = ImageDraw.Draw(img)
    colour = tuple(rnd.randint(10, 245) for _ in range(3))
    d.polygon([(150, 100), (330, 100), (390, 170), (355, 195), (330, 170), (330, 410), (150, 410), (150, 170),
               (125, 195), (90, 170)], fill=colour)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class ImageUploadUser(HttpUser):
    """Measures the computer-vision pipeline: upload latency and time until analysis completes."""

    wait_time = between(5, 15)

    def on_start(self) -> None:
        email = f"loadtest-upload-{time.time_ns()}@example.com"
        r = self.client.post("/api/v1/auth/register", name="auth/register",
                             json={"email": email, "password": PASSWORD, "display_name": "Uploader"})
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    @task
    def upload_and_wait(self) -> None:
        start = time.perf_counter()
        r = self.client.post("/api/v1/wardrobe/items/upload", name="wardrobe/upload",
                             files=[("files", ("g.png", _garment_png(time.time_ns()), "image/png"))])
        if not r.ok or not r.json()["items"]:
            return
        item_id = r.json()["items"][0]["id"]
        for _ in range(240):
            status = self.client.get(f"/api/v1/wardrobe/items/{item_id}", name="wardrobe/item (poll)").json()["status"]
            if status != "processing":
                break
            time.sleep(1)
        events.request.fire(request_type="CV", name="upload -> analysed (end-to-end)", response_time=(
            time.perf_counter() - start) * 1000, response_length=0, exception=None, context={})
