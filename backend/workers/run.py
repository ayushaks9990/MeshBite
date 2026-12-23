import asyncio
import json
import logging
import os
import signal
import ssl
import time

from app.database import db, one, sql
from app.kafka import GROUPS, physical
from app.redis import put
from prometheus_client import Gauge, start_http_server
from workers.engine import consume, dead, tick

log = logging.getLogger("worker")
lag = Gauge("dm_lag", "Consumer lag", ["group", "partition"])


def next_event(c):
    return one(
        c,
        "select * from outbox_events where not sent and due<=%s order by id limit 1 for update skip locked",
        time.time(),
    )


def sent(c, e):
    sql(c, "update outbox_events set sent=true where id=%s", e["id"])


def local():
    with db.begin() as c:
        e = next_event(c)
        if not e:
            return False
        try:
            with c.begin_nested():
                for group in GROUPS:
                    consume(c, group, e)
        except Exception:
            log.exception("Outbox processing failed")
            if e["attempts"] < 4:
                sql(
                    c,
                    "update outbox_events set attempts=attempts+1,due=%s where id=%s",
                    time.time() + 2 ** e["attempts"],
                    e["id"],
                )
                return True
            dead(c, e, group)
        sent(c, e)
        return True


def handle(group, e):
    with db.begin() as c:
        consume(c, group, e)


async def listen(group, opts):
    from aiokafka import AIOKafkaConsumer, TopicPartition

    consumer = AIOKafkaConsumer(
        physical(GROUPS[group]),
        **opts,
        group_id="dm-" + group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    try:
        await consumer.start()
        async for msg in consumer:
            e = json.loads(msg.value)
            for attempt in range(5):
                try:
                    await asyncio.to_thread(handle, group, e)
                    break
                except Exception:
                    log.exception("Event failed")
                    if attempt < 4:
                        await asyncio.sleep(2**attempt)
                    else:
                        with db.begin() as c:
                            dead(c, e, group)
            tp = TopicPartition(msg.topic, msg.partition)
            await consumer.commit({tp: msg.offset + 1})
            lag.labels(group, str(msg.partition)).set(
                max(0, (consumer.highwater(tp) or 0) - msg.offset - 1)
            )
    finally:
        await consumer.stop()


async def publish(opts):
    from aiokafka import AIOKafkaProducer

    p = AIOKafkaProducer(**opts, enable_idempotence=True)
    try:
        await p.start()
        while True:
            with db.begin() as c:
                e = next_event(c)
                if e:
                    key = e["body"]["driver"] if e["topic"] == "drivers.locations" else e["entity"]
                    await p.send_and_wait(
                        physical(e["topic"]), json.dumps(e).encode(), key=str(key).encode()
                    )
                    sent(c, e)
            if not e:
                await asyncio.sleep(0.18)
    finally:
        await p.stop()


async def timers(kafka):
    beat = 0
    while True:
        if time.time() > beat:
            put("worker:heartbeat", time.time(), 15)
            beat = time.time() + 5
        busy = await asyncio.to_thread(tick)
        if not kafka:
            busy = await asyncio.to_thread(local) or busy
        if not busy:
            await asyncio.sleep(0.25)


async def supervise(fn, *args):
    while True:
        try:
            await fn(*args)
        except Exception:
            log.exception("Worker restarting")
            await asyncio.sleep(3)


async def run():
    hosts = os.getenv("KAFKA_BOOTSTRAP")
    tasks = [asyncio.create_task(supervise(timers, bool(hosts)))]
    if hosts:
        opts = dict(bootstrap_servers=hosts)
        if os.getenv("KAFKA_USER"):
            opts.update(
                security_protocol="SASL_SSL",
                ssl_context=ssl.create_default_context(cadata=os.getenv("KAFKA_CA") or None),
                sasl_mechanism=os.getenv("KAFKA_MECHANISM", "PLAIN"),
                sasl_plain_username=os.environ["KAFKA_USER"],
                sasl_plain_password=os.environ["KAFKA_PASSWORD"],
            )
        tasks.append(asyncio.create_task(supervise(publish, opts)))
        for group in GROUPS:
            tasks.append(asyncio.create_task(supervise(listen, group, opts)))
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    start_http_server(9101, addr=os.getenv("METRIC_BIND", "127.0.0.1"))
    asyncio.run(run())
