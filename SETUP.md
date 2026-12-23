# DeliveryMesh AI · Setup and deployment

The same React application serves customers, kitchens, couriers and administrators. The sample deployment includes Bengaluru, Delhi, Hyderabad, Kolkata and Mumbai. Transactions use simulated money. Use fictional accounts and locations.

## Upgrade the existing Render deployment

The previous package paired a Static Site with a separate API host. A generated suffix on either service could break the configured origins. This release bundles React into the Docker Web Service. **Use the public URL of the Web Service, even if its name contains “api”.** The old Static Site address will not automatically redirect.

1. Back up the database and retain your existing `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET` and `ADMIN_PASSWORD`. No service deletion or database reset is required.
2. Extract the ZIP. Copy the **contents** of `deliverymesh-ai` into your existing Git checkout. Keep `.git` and `.env`. Confirm that `render.yaml`, `backend` and `frontend` are siblings at the repository root. Include the dotfiles, particularly `.dockerignore`.
3. In PowerShell at the repository root, review and push the changes to the branch connected to Render.

~~~powershell
git status
git add -- .dockerignore .gitattributes .gitignore .env.example .github backend frontend seed scripts nginx tests docs monitoring simulator load-tests verification docker-compose.yml render.yaml alembic.ini pyproject.toml README.md ARCHITECTURE.md SETUP.md
git diff --cached --stat
git commit -m "Serve the multi-city storefront and API through one Render origin"
git push
~~~

4. In [Render](https://dashboard.render.com/), open the existing **Docker Web Service**. Keep the repository root as the build context and use `./backend/Dockerfile`. Leave Root Directory and Docker Command blank. The last build stage includes the React files. Leave the health path at `/health`. No `VITE_API_URL` or `ORIGINS` value is required for this deployment. Keep your current database and Key Value connections.
5. If the service is Blueprint-managed, inspect the proposed sync before applying it. The legacy static frontend is no longer in the Blueprint. Preserve the database and Key Value instance. If a sync would create duplicate resources, deploy the connected web service directly and check its existing service names.
6. Wait for the latest commit to go live. If automatic deploys are off, use **Manual Deploy → Deploy latest commit**. Open the URL Render shows on the web service. Test `/health` and then `/` on **that same host**. Update bookmarks and portfolio links. Keep the old site until the replacement is verified.
7. The migration and seed run at startup. Additional sample markets install once. Existing prices and historical orders are preserved. Browser sign-ins and local carts are scoped to the old host, so you might need to sign in again.

## New Render deployment

1. Create a GitHub repository with `render.yaml` at its root. The optional Windows helper `powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\publish.ps1` runs from a new extracted folder and creates a private repository using GitHub CLI. For an existing repository follow the upgrade steps above.
2. Open [Render Blueprints](https://dashboard.render.com/blueprints), connect the repository and choose the branch containing this release.
3. Review one Docker Web Service, one PostgreSQL database with pgvector and one Key Value instance. The Blueprint requests free plans. Check the displayed estimate, eligibility and quotas before deploying. Avoid creating a second stack if you already have a deployment.
4. The Blueprint supplies internal data-store connections and generates `JWT_SECRET` and `ADMIN_PASSWORD`. The backend also accepts an optional `GROQ_API_KEY`. Do not publish credentials. Admin login uses `admin@mesh.test`.
5. Use the Docker web service URL for the storefront, `/docs` for FastAPI and `/health` for readiness. The first launch must migrate the database and provision sample branches and drivers.
6. Select **Deliver to → Service area → Indiranagar, Bengaluru**. Save the pin, add Basil Margherita, choose successful payment and place the order. Verify that the status advances to delivered.

| Symptom | Check |
| --- | --- |
| Old red design or “Service unavailable or starting” | You may have opened the old Static Site. Open the URL under the Docker Web Service and compare its deployed commit with GitHub. |
| `/health` returns HTML | Confirm that this is the Docker host. The endpoint should return JSON with `ok` set to true. |
| `/health` is unavailable | Inspect deployment logs for a failed build, an expired database, missing vector support, invalid credentials or migration failures. Check the first error in the logs. |
| Health is good but the menu fails | Visit `/api/storefront?lat=12.9784&lng=77.6408` on the same host. Expect JSON objects named `shops` and `dishes`. Inspect the HTTP status and backend logs. |
| A chosen pin has no restaurants | Select a configured service area. For custom areas, register an open kitchen and nearby drivers as well. |
| Tracking pauses after inactivity | A sleeping service pauses its worker. Open the service and allow the worker to resume due actions. |

Free plans have limits and can change. Check [Render free hosting](https://render.com/docs/free) for current retention and sleep rules. Back up data before expiry. See the [Blueprint reference](https://render.com/docs/blueprint-spec) for service configuration.

## Try it locally

Install Docker Desktop with Compose v2 and use Linux containers. Allow about 16 GB of host RAM for the complete development stack. Run these commands from the directory containing this file.

~~~powershell
Copy-Item .env.example .env
docker compose up --build
~~~

Open [DeliveryMesh](http://localhost:8080) after the worker and proxy start. [API docs](http://localhost:8080/docs), [Prometheus](http://localhost:9090) and [Grafana](http://localhost:3000) are local. In Grafana, use admin and the GRAFANA_PASSWORD in .env. The app administrator is admin@mesh.test with the local ADMIN_PASSWORD in .env. All published Docker ports bind to loopback. Keep these development defaults off public machines. Run `docker compose down` to stop without deleting volumes.

1. Pick a sample restaurant, add a dish and open the cart. Guest checkout creates an isolated account automatically. Keep the Park Street pin for the first run.
2. Select success, delayed callback or failure. A successful automatic order normally takes about 40 seconds on a warm local stack. Open **Orders** to resume tracking. Leave a review after delivery.
3. Try “spicy chicken under ₹300” or “vegetarian for two under ₹500” with **Ask Miso**. The price cap covers food. Delivery is calculated at checkout.
4. For a manual run use separate browser profiles for a restaurant, a driver and a customer. Use **Switch account** to register each. Keep all three near Park Street. Add an available dish in the restaurant dashboard. Order from that newly registered restaurant. In the kitchen accept and start cooking. Accept the driver offer within 30 seconds, then mark the dish ready in the kitchen. The driver can confirm pickup, start delivery and complete it or select **Simulate route** after the kitchen marks it ready. Separate profiles keep sign-ins independent.
5. The admin can manage accounts, restaurants, food, zones and live orders, and generate successful, delayed or failed sample orders. The optional command `docker compose --profile simulate run --rm simulator` submits three of each type.

### Optional hosted integrations

- For generative reranking, review summaries and restricted support tool selection, set GROQ_API_KEY on the backend only. GROQ_MODEL defaults to openai/gpt-oss-20b. Set an available model from your [Groq console](https://console.groq.com/docs/models) if needed. Without credentials the interface uses deterministic matching, review counts and order facts. With credentials, search text, candidate menu data, submitted questions or relevant review text can be sent to Groq. Never submit personal data.
- For managed Kafka, precreate workflow, status, positions and failures with two partitions per topic on an isolated broker. Set KAFKA_COMPACT=1, KAFKA_BOOTSTRAP=host:port, KAFKA_USER and KAFKA_PASSWORD on the backend. Use a SASL over TLS endpoint, and set KAFKA_MECHANISM and KAFKA_CA if required. The CA is the actual PEM string. Verify your provider allows the client and group counts. Deploy with an empty backlog and keep the same mode for in-flight orders. No automatic transport switch occurs during a broker outage.
- For public traffic beyond a low-volume demo choose an appropriate map tile provider. The current Leaflet layer uses [OSM tiles](https://operations.osmfoundation.org/policies/tiles/) with visible attribution. Do not bulk-download tiles. Direct image sources appear in frontend/PHOTOS.txt.

## Testing

Use a **fresh disposable database and Redis instance** for the integration tests. They create records and alter timers. Never run them against a public deployment. The CI workflow supplies an isolated example. With Python 3.12, PostgreSQL 16 plus vector, Redis 6.2+ and the required environment variables set, run these commands at the project root.

~~~powershell
$env:PYTHONPATH = "backend;."
python -m pip install -r backend/requirements.txt pytest ruff
python -m alembic upgrade head
python seed/seed_database.py
python -m pytest -q tests
ruff check backend seed simulator tests load-tests
Set-Location frontend
npm ci
npm run build
~~~

Required values are DATABASE_URL, REDIS_URL, JWT_SECRET (at least 32 random characters) and ADMIN_PASSWORD. On Linux use PYTHONPATH=backend:. instead. Stop independent workers while running Pytest. For a running Compose deployment use `docker compose exec -T -e BASE_URL=http://nginx api1 python tests/live.py` instead.

### Reproduce the load test

Use a separate disposable Compose project because provisioning registers 100 online drivers. With the services up, run this on the host in PowerShell. Keep driver tokens out of source control.

~~~powershell
python -m pip install locust
$env:DM_DRIVERS = Get-Content -Raw load-tests/provision.py | docker compose exec -T api1 python -
locust -f load-tests/locustfile.py --headless -H http://localhost:8080 -u 300 -r 30 -t 38s --csv results
Remove-Item Env:DM_DRIVERS
~~~

See [the engineering notes](ARCHITECTURE.md) for the state machine, fault model, measured performance and limits.

### Browser smoke test

With Compose running and a clean demonstration catalogue, install the optional Playwright package with `python -m pip install playwright`, then run `python -m playwright install chromium` and `python tests/browser_smoke.py`. Override WEB_URL to exercise a deployed frontend. The test creates one simulated delivery. It avoids requests to the public tile server.

To test the new assistant and its cart flow, run `python tests/assistant_browser.py` against a fresh demo. The test loads all 12 featured photos, checks six viewport widths, filters the catalogue, swaps a burger, submits a simulated order and opens tracking through Miso. The tests assume unchanged sample prices.

## Enable Miso with Groq

1. Create a key in the [Groq console](https://console.groq.com/keys). Treat it as a backend secret. Leave the field blank for local matching.
2. **Compose** — Set `GROQ_API_KEY` in the root `.env` file. Keep `GROQ_MODEL=openai/gpt-oss-20b` or set a supported JSON-capable chat model. Run `docker compose up -d --build` to apply the configuration.
3. **Render** — Open the FastAPI Web Service, choose **Environment → Add Environment Variable**, enter `GROQ_API_KEY` and its secret value, then save and redeploy the backend. Set `GROQ_MODEL` in the Blueprint if switching models. The browser never needs this secret.
4. Open **Ask Miso** and try “Veg for two under ₹500”. A **Menu guide · Groq** label indicates that at least one returned ID matched the allowed candidates. A plain **Menu guide** uses local ranking. Sorting by speed or price, finding swaps and tracking orders run locally even with credentials.
5. If the label never appears, check the environment on the running backend, provider model availability and quota. A provider timeout, malformed response or exhausted model budget falls back to the local menu. With Groq enabled, menu queries and short follow-up context may leave the server. Keep personal data out of messages.

## Test the Render image locally

Running this test requires Docker Desktop, a disposable database and Redis. These commands create an isolated Compose network and start only the database and cache. Use a fresh project name if you already have a project called `meshcheck`. Set the local development secrets from `.env.example` or use your own matching values. Never use these example secrets for public services.

~~~powershell
docker compose -p meshcheck up -d --wait postgres redis
docker build -f backend/Dockerfile -t deliverymesh-render .
docker run --rm -p 127.0.0.1:10000:10000 --network meshcheck_default --env-file .env -e DATABASE_URL=postgresql://mesh:deliverydev@postgres:5432/mesh -e REDIS_URL=redis://redis:6379/0 deliverymesh-render
~~~

The example assumes the local PostgreSQL password remains `deliverydev`. Update the example connection if you changed it. In a second terminal open [the combined app](http://127.0.0.1:10000) or run `python tests/render_browser.py` with Playwright and Chromium installed. The test intercepts the first catalogue request, verifies automatic recovery and completes an order in Bengaluru. Stop the image with Ctrl+C, then use `docker compose -p meshcheck down`.
