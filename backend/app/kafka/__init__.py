import os

GROUPS = {
    "creation": "orders.created",
    "payments": "payments.requested",
    "lifecycle": "payments.completed",
    "dispatch": "restaurants.accepted",
    "delivery": "drivers.assigned",
    "history": "drivers.locations",
    "notifications": "orders.status",
    "analytics": "orders.status",
    "refund": "payments.refunds",
    "inspection": "events.dlq",
}


def physical(topic):
    if os.getenv("KAFKA_COMPACT") == "1":
        return {
            "orders.status": "status",
            "events.dlq": "failures",
            "drivers.locations": "positions",
        }.get(topic, "workflow")
    return topic
