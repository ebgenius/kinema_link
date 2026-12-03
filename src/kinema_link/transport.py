"""Zenoh client transport. Samples are handed to Blender by native ring queues."""

import json

DEFAULT_ENDPOINT = "tcp/127.0.0.1:7447"


def connect(endpoint):
    import zenoh

    config = zenoh.Config()
    for key, value in {
        "mode": "client",
        "connect/endpoints": [endpoint],
        "connect/timeout_ms": 1000,
        "connect/exit_on_failure": True,
        "listen/endpoints": [],
        "scouting/multicast/enabled": False,
        "scouting/gossip/enabled": False,
    }.items():
        config.insert_json5(key, json.dumps(value))
    return zenoh.open(config)


def subscribe(session, key):
    from zenoh.handlers import RingChannel

    return session.declare_subscriber(key, RingChannel(1))


def publisher(session, key, *, block=False):
    from zenoh import CongestionControl, Encoding

    congestion = CongestionControl.BLOCK if block else CongestionControl.DROP
    return session.declare_publisher(
        key, encoding=Encoding.APPLICATION_CDR, congestion_control=congestion
    )
