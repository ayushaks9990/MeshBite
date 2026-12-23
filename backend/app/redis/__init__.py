import json
import os
import time

from prometheus_client import Histogram

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

duration = Histogram("dm_redis_seconds", "Redis operation")
cache = (
    redis.Redis.from_url(
        os.environ["REDIS_URL"],
        decode_responses=True,
        socket_timeout=0.4,
        socket_connect_timeout=0.3,
        retry=Retry(NoBackoff(), 0),
    )
    if os.getenv("REDIS_URL")
    else None
)


@duration.time()
def call(method, *args, **kwargs):
    if cache is not None:
        try:
            return getattr(cache, method)(*args, **kwargs)
        except redis.RedisError:
            return None


BUCKET = """
local t=tonumber(ARGV[1])
local n=tonumber(ARGV[2])
local b=redis.call('hmget',KEYS[1],'t','b')
local left=math.min(n,(tonumber(b[2]) or n)+math.max(0,t-(tonumber(b[1]) or t))*n/60)
if left<1 then return 0 end
redis.call('hset',KEYS[1],'t',t,'b',left-1)
redis.call('expire',KEYS[1],120)
return 1
"""


def limit(key, n):
    return call("eval", BUCKET, 1, "ratelimit:" + key, time.time(), n)


def reserve(driver, oid):
    return call(
        "eval",
        """if redis.call('set',KEYS[1],ARGV[1],'NX','EX',31) then return 1 end
    if redis.call('get',KEYS[1])==ARGV[1] then return 1 end return 0""",
        1,
        f"driver:reservation:{driver}",
        oid,
    )


def release(driver, oid):
    call(
        "eval",
        "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end return 0",
        1,
        f"driver:reservation:{driver}",
        oid,
    )


def geo(kind, id, lat, lng):
    call("geoadd", kind + ":locations", [lng, lat, str(id)])


def near(kind, lat, lng, radius):
    return [
        int(x)
        for x in call(
            "geosearch",
            kind + ":locations",
            longitude=lng,
            latitude=lat,
            radius=radius,
            unit="km",
            sort="ASC",
        )
        or []
    ]


def put(key, obj, ttl=60):
    call("set", key, json.dumps(obj), ex=ttl)


def get(key):
    data = call("get", key)
    return json.loads(data) if data else None
