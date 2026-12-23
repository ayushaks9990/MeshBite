# DeliveryMesh AI engineering notes

## Two deployment modes

The local browser connects to NGINX on port 8080. NGINX sends static requests to frontend:80 and balances API and WebSocket handshakes between api1:8000 and api2:8000. A WebSocket stays on the selected instance. The X-Replica response header identifies the serving process. Internal services use postgres:5432, redis:6379 and kafka:9092. The init job runs the migration and the sample seed before the API starts. A separate Python worker process owns the durable timers, outbox publisher and Kafka consumers. Each group runs as a separate asynchronous task. This is a modular backend with two web replicas and a shared worker process.

The final stage of backend/Dockerfile combines a Node-built React bundle with the API image. On Render, one NGINX process listens on PORT. It serves the compiled application from /srv/public, proxies HTTP API and WebSocket routes to a private Uvicorn listener on 127.0.0.1:8000 (8001 if PORT equals 8000), and keeps metrics private. The startup script waits for a successful database health check before opening the public port. Requests stay on the browser origin, so Render-generated hostname suffixes require no matching between services. The shell entrypoint starts a worker in the same container and exits if a child terminates so the host can restart it. PostgreSQL stores durable work. Without KAFKA_BOOTSTRAP the worker dispatches outbox entries directly into the normal handlers in a database transaction. This mode does not create a Kafka broker. Redis is a cache and signal channel. Admin metrics are authenticated. The Prometheus endpoints are private to the local stack.

## Checkout and payment

1. The API issues a short-lived JWT after verifying a salted scrypt password. Tokens expire in 24 hours. A guest uses a fresh customer record. Staff registrations have their own restaurant or driver identity. The server loads the current active account and checks the role and resource owner for every protected operation.
2. The quote reads the shop, service zone and available dishes. Each dish uses a whole rupee price. The API estimates delivery duration using straight-line distance, prep time, demand and supply. The checkout transaction repeats these checks, validates the expected total and saves immutable line items.
3. A transaction-scoped advisory lock serializes checkout for one customer. A unique (customer, ikey) constraint and a payload fingerprint make repeated submissions safe. The same key with a different payload returns 409. Use the same Idempotency-Key after a timeout.
4. Each transition updates the order under a row lock and adds audit and outbox entries in the same transaction. The simulated gateway produces a payment result. Conditional updates prevent a second charge. Late callbacks after cancellation cannot revive an order.
5. Pending payment can fail, be cancelled or become confirmed. Valid subsequent states are accepted, preparing, driver offered, driver assigned, ready, picked up, out for delivery and delivered. The UI labels are human-readable forms of the stored states. Accepted means the kitchen agreed. The preparing transition starts dispatch.
6. Before pickup a paid cancellation, restaurant rejection, unavailable item or exhausted dispatch changes the order to refund pending. The refund handler inserts at most one refund, marks the payment refunded and finalizes the order. An unpaid cancellation voids the attempt. No real payment details are collected.

## Dispatch and tracking

Redis GEO indexes stores and drivers. Driver ranking considers distance, pickup travel compared with prep time and completed jobs. Only online, active and unassigned drivers within 12 km qualify. Automatic demonstrations use the sample driver pool. Manual orders use registered drivers. A rejected driver cannot be offered the same order twice.

An atomic Lua reservation lasts 31 seconds. An offer expires after 30 seconds. A compare-and-delete operation releases only the matching reservation. Row locks and partial unique indexes ensure one active or offered job per driver and one current driver per order. On Redis loss the database still arbitrates dispatch. An unsuccessful search retries after four seconds, and five unsuccessful attempts lead to cancellation and refund.

WebSocket authentication uses the first message rather than a URL token. Clients subscribe to one authorized order or their own notification channel. Redis Pub/Sub accelerates refresh. Periodic reads recover missed signals, and the UI polls if the connection closes. Driver coordinates are hidden before acceptance and after completion. The simulated route interpolates from kitchen to destination over about 18 seconds. This is an accelerated visualization, not street routing. The displayed ETA is a normal-speed estimate. The manual GPS control submits a single location with user permission. Location history is sampled about every three seconds during delivery.

## Event processing

| Logical topic | Group | Effect |
| --- | --- | --- |
| orders.created | creation | Request payment |
| payments.requested | payments | Simulate the gateway |
| payments.completed | lifecycle | Confirm or fail the order |
| restaurants.accepted | dispatch | Offer a driver when preparation begins |
| drivers.assigned | delivery | Record the assignment acknowledgement |
| drivers.locations | history | Insert sampled positions |
| orders.status | notifications, analytics | Save notifications and increment counters |
| payments.refunds | refund | Compensate a paid order |
| events.dlq | inspection | Record failed event IDs for the administrator |

The single local KRaft broker creates three partitions per topic. Delivery is at least once. The publisher marks a row sent after the broker acknowledges it. A crash in the gap can republish it. Every consumer inserts (group, event ID) in the same PostgreSQL transaction as its effect before committing its offset. Mutations also check the expected version. Status events and history remain append-only. A transient handler failure gets four retries with exponential backoff. On exhaustion a dead letter references the original outbox ID. An operator must inspect and resolve dead letters. Poison messages outside the application event schema are outside the tested failure model.

Compact mode maps logical topics into workflow, status, positions and failures. Consumers filter by the logical topic in the event. Order events use order IDs as partition keys and sampled locations use driver IDs. Use a dedicated database and broker together so the outbox ID sequence stays consistent with retained events.

## Search, data and operating limits

The seed includes 30 customers, 100 restaurant branches, 1,060 menu listings in 12 categories, 88 drivers, 50 addresses, 500 past orders, five moving deliveries, 300 reviews and nine zones in five cities. The moving orders finish after startup. These counts describe a fresh seed and change with use. The application uses fictional names and illustrative food photos.

The local encoder builds 64-dimensional vectors from word hashes and culinary synonym features. PostgreSQL pgvector ranks candidates. Explicit dietary, keyword and per-serving budget filters narrow the results. Prior purchases adjust the scores. Groq optionally reranks a candidate list and summarizes feedback. Generated IDs only affect the order of real entries. Support uses a three-function allowlist over a previously authorized order. Never treat menu tags as verified nutrition or allergen information.

Redis caches menus and discovery results. A write invalidates the menu and increments the catalogue generation. Restaurant discovery caches a coordinate response for eight seconds. The customer storefront combines eligible shops and dishes in one 15-second response. A zone update also bumps the catalogue version. Redis loss weakens rate limiting and cache freshness. A local cart copy helps recovery. Operational limits include single-node dependencies, no disaster-recovery automation, open demo registration, bearer tokens in browser storage, no email verification and no automated retention cleanup for guests or event history. Set DEMO_MODE=0 to disable new guest sessions. Use fictitious data. Review registration, privacy, abuse controls, TLS, observability and backups before any real commerce.

## Verification record before the storefront upgrade

The previous build was exercised using local processes, including PostgreSQL 16 with vector, Redis 6.2, Apache Kafka 3.9.1 in KRaft mode, NGINX, FastAPI and Chromium. The host lacked Docker. Local Compose networking was reproduced using loopback ports and a static file server. Neither the Docker image build nor a live Render deployment was verified by these tests.

- Eleven integration tests passed in a fresh Python environment. Coverage includes parallel retry keys, mismatched totals, unauthorized HTTP and WebSocket access, payment failure, late and duplicate callbacks, manual dispatch contention, declines, expiry, reassignment, cancellation, refunds, Redis fallback, dead letters, reviews, search and admin access.
- The live client retried successful, failed and delayed checkouts with the same keys. The successful jobs finished with different drivers. Full Kafka and the database worker passed. A separate compact Kafka run recovered after forced worker termination and restart.
- NGINX alternated between both API processes and continued on the survivor. A browser order finished with a worker restart. Chromium also exercised guest checkout, restaurant registration and menu creation, driver updates, admin traffic generation and customer sign-up. External map tiles were stubbed in browser tests. No real Groq call, managed broker, public DNS, TLS or hosted service capacity was tested.
- Both YAML files passed validation against published JSON schemas. A fresh npm install and TypeScript production build succeeded. GitHub Actions includes Docker builds and a distributed smoke test for a runner with Docker.

### Local performance sample before the storefront upgrade

One 38-second Locust run ramped to 200 shoppers and 100 drivers at 30 users per second, with two native FastAPI processes behind NGINX. Shoppers browsed a warm catalogue and menus. Couriers updated their coordinates, primarily while idle. These figures include ramp-up and do not measure checkout throughput, ongoing Kafka processing under load or public network latency.

| Operation | Requests | Failures | Mean requests/s | Approximate p95 |
| --- | ---: | ---: | ---: | ---: |
| Restaurant list | 10,100 | 0 | 267.3 | 110 ms |
| Menu | 2,475 | 0 | 65.5 | 86 ms |
| Position | 6,700 | 0 | 177.3 | 230 ms |
| All requests | 19,275 | 0 | 510.1 | 180 ms |

The earlier baseline measured 300 ms overall p95. The second run used short-lived catalogue responses, connection reuse and a faster HTTP stack. Both runs are short samples on shared compute. The average location update rate fell below the proposed 200/sec target. The two-second assignment and tracking latency targets remain unverified. Raw Locust CSVs are in the verification directory.

## Storefront and Miso update

The public `GET /api/dishes` route returns small cards from available dishes at open, active kitchens. Changing a menu invalidates its Redis entry and increments the catalogue version. The card cache is versioned and has a 45-second TTL. Uploaded photos use a separate `/api/photos/{mid}` endpoint so search does not download a collection of base64 strings. The original menu route remains compatible with restaurant editing. The featured migration adds a nullable, unique rank. Twelve featured dishes per city use separate rank ranges. In the v3 migration a seed ledger tracks additional markets. A transaction-scoped lock serializes startup. The seed inserts missing markets without replacing edits to existing branches.

`POST /api/chat` takes a customer JWT, message, coordinates, a bounded menu follow-up and optional cart item quantities. The router selects one read-only agent. Recommendations respect the zone, 12 km radius, available dishes, recognized food terms and per-person cap. Only the menu guide may send the search text and up to sixteen shortlisted records to Groq. Menu IDs are validated against the shortlist. Generated follow-up questions must pass a word and length check. Order support performs an ownership check through the ordinary tracking code. The savings agent uses current prices at one restaurant. It compares a single substitution at equal quantity, preserving category and vegetarian classification. It cannot establish ingredient safety or compare portion sizes.

The Redis token bucket admits 30 chat requests and eight model calls per user per minute with an initial burst. When the provider quota check is unavailable, menu ranking stays local. Prometheus exposes `dm_assistant_turns_total` by agent and source and `dm_assistant_seconds` by agent. The frontend holds the chat in memory and resets it on account changes. A suggested swap must match the current cart before confirmation. PostgreSQL validates prices again at checkout.

The default storefront looks up an area from the selected pin and considers restaurants within 12 km. Checkout repeats coverage and distance checks, then verifies that the requested dishes still belong to that restaurant. The customer can choose an address, a listed service area, GPS or a map pin. The sample catalogues repeat across cities. Couriers and restaurant records are separate for each city. The five historical moving orders and seeded reviews belong to the original market.

The combined startup path has a dedicated regression test in tests/render_browser.py. It simulates an initial HTTP 503 and checks automatic recovery, city selection, persistence after reload, checkout and WebSocket delivery on the same host. The browser tests stub external map tiles. Integration tests mock the Groq contract. The earlier Locust results do not measure this build.
