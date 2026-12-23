import os
import time

import httpx

client = httpx.Client(base_url=os.getenv("BASE_URL", "http://localhost:8080") + "/api/", timeout=60)
for i in range(20):
    try:
        secret = (
            client.post(
                "login", json=dict(email="admin@mesh.test", password=os.environ["ADMIN_PASSWORD"])
            )
            .raise_for_status()
            .json()["token"]
        )
        client.headers["Authorization"] = "Bearer " + secret
        break
    except httpx.HTTPError:
        time.sleep(3)
else:
    raise RuntimeError("Admin sign-in failed")
for mode in ("success", "delayed", "failure"):
    print(mode, client.post("traffic", params={"count": 3, "mode": mode}).raise_for_status().json())
