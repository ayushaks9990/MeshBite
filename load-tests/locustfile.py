"""Use only on disposable local infrastructure after provisioning the driver pool."""

import json
import os
import random

from locust import HttpUser, constant_pacing, task

pool = iter(json.loads(os.getenv("DM_DRIVERS", "[]")))


class Shopper(HttpUser):
    weight = 2
    wait_time = constant_pacing(2 / 3)

    @task(3)
    def nearby(self):
        self.client.get("/api/restaurants")

    @task
    def menus(self):
        r = self.client.get("/api/restaurants")
        if r.ok and r.json():
            self.client.get("/api/menu/" + str(random.choice(r.json())["id"]), name="/api/menu/:id")


class Courier(HttpUser):
    weight = 1
    wait_time = constant_pacing(0.5)

    def on_start(self):
        self.d = next(pool)

    @task
    def position(self):
        self.client.put(
            "/api/drivers/" + str(self.d["id"]),
            name="/api/drivers/:id",
            headers={"Authorization": "Bearer " + self.d["token"]},
            json=dict(lat=22.552 + random.uniform(-0.005, 0.005), lng=88.353, online=True),
        )
