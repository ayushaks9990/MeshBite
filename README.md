<p align="center">
  <img src="docs/cover.jpg" width="100%" alt="DeliveryMesh AI — Multi-city ordering, dispatch and live tracking">
</p>
<p align="center">
  <a href="https://deliverymesh-api-dm7429-niy0.onrender.com/">
    <img src="https://img.shields.io/badge/LIVE_DEMO-Launch_DeliveryMesh_AI-059669?style=for-the-badge&logo=render&logoColor=white" alt="Live Demo">

  </a>
  <a href="https://deliverymesh-api-dm7429-niy0.onrender.com/docs">
    <img src="https://img.shields.io/badge/API_DOCUMENTATION-Swagger-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="API Documentation">
  </a>
</p>

<p align="center">
  <a href="https://deliverymesh-api-dm7429-niy0.onrender.com/">Live Demo</a> &nbsp; / &nbsp;
  <a href="#run-locally">Local Setup</a> &nbsp; / &nbsp;
  
  <a href="#deploy-on-render">Render Deployment</a> &nbsp; / &nbsp;
  <a href="#order-lifecycle">Architecture</a> &nbsp; / &nbsp;
  <a href="#assistant">Miso</a> &nbsp; / &nbsp;
  <a href="#verification">Verification</a>
</p>

# DeliveryMesh AI

DeliveryMesh connects customers, restaurant operators, couriers and administrators through a single ordering platform. The React storefront shows nearby kitchens. FastAPI verifies prices and availability, coordinates dispatch and streams order updates to each authorized participant.

**Five demo cities** &nbsp; · &nbsp; **100 restaurant branches** &nbsp; · &nbsp; **1,060 menu listings** &nbsp; · &nbsp; **88 simulated couriers**

Choose **Deliver to → Service area** to switch between Bengaluru, Delhi, Hyderabad, Kolkata and Mumbai. The sample catalogue repeats across branches, with 212 listings per city. Add other coverage areas from the admin dashboard, then register restaurants and drivers nearby. A map pin alone does not create a delivery network.

> Payments and travel are simulated. The system writes orders, reserves drivers, processes events and streams status changes through real application services. Use fictional customer details.

## Run locally

Use Docker Desktop with Compose v2 and Linux containers. The complete stack is designed for a development machine with roughly 16 GB of RAM. Run from the folder containing `docker-compose.yml`.

~~~powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
~~~

On macOS or Linux, use `test -f .env || cp .env.example .env` for the first line.

[Storefront](http://localhost:8080) &nbsp; · &nbsp; [API reference](http://localhost:8080/docs) &nbsp; · &nbsp; [Prometheus](http://localhost:9090) &nbsp; · &nbsp; [Grafana](http://localhost:3000)

### First order

1. Select **Indiranagar, Bengaluru** and save the delivery location.
2. Add the featured Basil Margherita. Review the delivery fee in **Cart**.
3. Select **Successful payment**, place the order and open **Orders** to follow the courier. A sample kitchen accepts orders automatically.
4. Repeat with **Failed payment**. Check that the failed order never receives a driver.

For manual fulfillment, sign into separate browser profiles as a restaurant, driver and customer in the same area. Follow the [role walkthrough](SETUP.md#try-it-locally) to test acceptance, preparation and pickup.

## Deploy on Render

The [Blueprint](render.yaml) runs the React production build, NGINX, FastAPI and an outbox worker in **one Docker Web Service**. PostgreSQL and Key Value run separately. The browser uses the host it loaded for both API and WebSocket requests, so a generated hostname suffix requires no code change.

**Upgrading a two-service deployment?** Push the updated files to the connected branch and redeploy the existing Docker Web Service. Open its public root URL. The legacy Static Site is a separate deployment and can continue showing the old build. Keep your database and secrets. See [the upgrade checklist](SETUP.md#upgrade-the-existing-render-deployment).

**First deployment?** Connect the repository at [Render Blueprints](https://dashboard.render.com/blueprints). Review the services and estimated cost. Deploy, check `/health` for `{"ok":true}`, then visit `/` on the same host. The [deployment guide](SETUP.md#new-render-deployment) covers the environment, startup and troubleshooting.

## Order lifecycle

~~~mermaid
flowchart TD
    client["React · customer and operations views"] <-->|"HTTP and WebSockets"| gateway["NGINX"]
    gateway --> api["FastAPI · checkout and authorization"]
    api --> db[("PostgreSQL · orders and outbox")]
    api <--> cache[("Redis · reservations and Pub/Sub")]
    db --> relay["Outbox relay"]
    relay -->|"Local Compose"| broker["Kafka"]
    broker --> workers["Workflow handlers"]
    relay -->|"Default Render deployment"| workers
    workers --> db
    workers --> cache
    classDef core fill:#103f32,stroke:#103f32,color:#fff
    classDef data fill:#e9f4e2,stroke:#689577,color:#103f32
    class gateway,api,workers core
    class db,cache data
~~~

| Engineering decision | Behavior under failure | Implementation |
| --- | --- | --- |
| Idempotent checkout | A retry returns the original order. A changed payload with the same key returns a conflict. | [Orders](backend/app/orders/) |
| Transactional outbox | Each status change commits with its pending event. The relay can retry publication after a restart. | [Workers](backend/workers/) |
| Driver reservation | Redis Lua reserves an offer. PostgreSQL constraints prevent conflicting active assignments. | [Dispatch](backend/app/dispatch/) |
| Compensating actions | A paid cancellation or rejected ticket can trigger a simulated refund. | [Workflow engine](backend/workers/engine.py) |
| Authorized tracking | A customer can only subscribe to their own orders. Missed updates can be recovered from stored state. | [Tracking](backend/app/tracking/) |

The [architecture notes](ARCHITECTURE.md) document the two deployment modes, database boundaries, consumer groups, retry policy and known limits.

## Assistant

**Miso** routes requests to [three read-only agents](backend/app/ai/agents.py). A model cannot submit an order, edit a cart or issue a refund.

| Request | Result |
| --- | --- |
| “Veg for two under ₹500” followed by “Faster” | The menu guide finds eligible nearby dishes within the food budget, then sorts by estimated delivery time. |
| “Save on my cart” | The savings agent compares same-kitchen alternatives with the same category and vegetarian classification. A swap requires confirmation. |
| “Track my order” | Order support verifies ownership and reads the latest status from PostgreSQL. |

Groq can rerank a shortlist of known menu records. The default local matcher works without a key. Keep `GROQ_API_KEY` on the server. See [configuration and data handling](SETUP.md#enable-miso-with-groq). Menu tags cannot establish allergen safety.

## Verification

| Check | Scope |
| --- | --- |
| [Integration suite](tests/test_platform.py) | Concurrent checkout, duplicate callbacks, driver contention, access control, failure recovery, menu updates and city boundaries |
| [Render browser test](tests/render_browser.py) | Simulated 503, automatic recovery, location persistence, same-origin WebSockets and delivery |
| [Assistant browser test](tests/assistant_browser.py) | Desktop and mobile widths, food images, search, cart substitution and tracking |
| [CI](.github/workflows/ci.yml) | Python checks, React compilation, Docker builds, distributed smoke test and combined image test |

[Testing instructions](SETUP.md#testing) · [Historical load results and limits](ARCHITECTURE.md#local-performance-sample-before-the-storefront-upgrade) · [Image credits](frontend/PHOTOS.txt)

The historical load test used a smaller catalogue. Run a new benchmark before drawing capacity conclusions for this version. Free hosting can sleep or expire. This repository is a demonstration environment for engineering and evaluation.
