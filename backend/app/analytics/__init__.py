import time

from app.database import db, rows, val
from app.redis import call, get
from prometheus_client import Gauge, Histogram, generate_latest

latency = Histogram("dm_http_seconds", "API duration", ["route", "status"])
metric = Gauge("dm_operation", "Business metrics", ["name"])


def report(c, u):
    k = u["role"]
    where = {"restaurant": "where restaurant=%s", "driver": "where driver=%s", "admin": ""}[k]
    args = () if not where else (u["id"],)
    earned = "fee" if k == "driver" else "total-fee" if k == "restaurant" else "total"
    series = rows(
        c,
        f"""select to_char(to_timestamp(created),'YYYY-MM-DD') as day,count(*) orders,
    sum(case when status='delivered' then {earned} else 0 end) revenue from orders {where}
    group by 1 order by 1 desc limit 7""",
        *args,
    )
    result = dict(
        series=series[::-1],
        revenue=val(
            c,
            f"select coalesce(sum({earned}),0) from orders {where} {'and' if where else 'where'} status='delivered'",
            *args,
        ),
    )
    if k == "admin":
        result.update(
            redis=bool(call("ping")),
            worker=bool(get("worker:heartbeat")),
            backlog=val(c, "select count(*) from outbox_events where not sent"),
            counts=rows(c, "select status,count(*) n from orders group by 1"),
            failures=rows(
                c,
                "select id,body from outbox_events where topic='events.dlq' order by id desc limit 15",
            ),
        )
    return result


def metrics():
    metric.labels("pool_in_use").set(db.pool.checkedout())
    with db.begin() as c:
        for r in rows(c, "select status,count(*) n from orders group by 1"):
            metric.labels(r["status"]).set(r["n"])
        for name, q in [
            (
                "assignment_seconds",
                "select avg(a.started-o.created) from driver_assignments a join orders o on a.order_id=o.id",
            ),
            ("order_seconds", "select avg(updated-created) from orders where status='delivered'"),
            ("completion_ratio", "select avg((status='delivered')::int) from orders"),
            ("backlog", "select count(*) from outbox_events where not sent"),
        ]:
            metric.labels(name).set(val(c, q) or 0)
    metric.labels("scraped_at").set(time.time())
    return generate_latest()
