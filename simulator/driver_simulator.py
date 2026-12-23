"""Activate a simulated route for an accepted job with food ready for pickup."""

import os

import httpx

with httpx.Client(
    base_url=os.getenv("BASE_URL", "http://localhost:8080") + "/api/",
    headers={"Authorization": "Bearer " + os.environ["DRIVER_TOKEN"]},
) as client:
    for o in client.get("orders").raise_for_status().json():
        if o["status"] == "ready":
            print(client.post(f"orders/{o['id']}/simulate").raise_for_status().json()["status"])
