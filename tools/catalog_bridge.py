"""Attach Kinema Link to an existing Kinema Catalog RViz or Gazebo viewer."""

import argparse
import errno
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import zenoh

TOOLS = Path(__file__).resolve().parent
# Load Link's bounded CDR reader without importing the Blender package.
sys.path.insert(0, str(TOOLS.parent / "src" / "kinema_link"))
import cdr  # noqa: E402


def viewers():
    rows = subprocess.check_output(
        ["docker", "ps", "--no-trunc", "--format", "{{json .}}"], text=True
    )
    for row in rows.splitlines():
        item = json.loads(row)
        if not item["Image"].startswith("kinema-catalog:"):
            continue
        cid = item["ID"]
        config = json.loads(
            subprocess.check_output(["docker", "inspect", "--format", "{{json .Config}}", cid])
        )
        env = dict(pair.split("=", 1) for pair in config["Env"] if "=" in pair)
        robot = env.get("KINEMA_ROBOT")
        viewer = env.get("KINEMA_VIEWER")
        if (
            config["Cmd"] == ["/catalog/docker/entrypoint.sh"]
            and robot
            and viewer in ("rviz", "gz")
        ):
            yield cid, item["Names"], robot, viewer


def select(viewers, container, robot):
    matches = [
        row
        for row in viewers
        if (not container or row[0].startswith(container) or row[1] == container)
        and (not robot or row[2] == robot)
    ]
    if not matches:
        raise SystemExit("No matching running catalog viewer. Start kinema_catalog.sh first.")
    if len(matches) > 1:
        raise SystemExit("Multiple matching viewers. Use --list and choose --container NAME.")
    return matches[0]


def pose(payload):
    state = cdr.decode("JOINT_STATE", payload)
    if not state.names or len(set(state.names)) != len(state.names):
        raise ValueError("Expected unique joint names")
    positions = dict(zip(state.names, state.position, strict=True))
    return json.dumps(positions, allow_nan=False).encode() + b"\n"


def stream(process, session, key):
    # This runs in the standalone host tool. Keep the latest pose, but never
    # coalesce a disconnect with the next client's first pose.
    changed = threading.Condition()
    clients = set()
    pose_clients = set()
    latest = None
    release = False

    def transport(event):
        nonlocal latest, release
        with changed:
            if event.kind == zenoh.SampleKind.PUT:
                clients.add(event.transport.zid)
            else:
                clients.discard(event.transport.zid)
                # A replacement's open event can precede the old client's close.
                # A connection opened since the last pose cannot keep it alive.
                pose_clients.discard(event.transport.zid)
                if not pose_clients:
                    latest = None
                    release = True
                    changed.notify()

    def update(sample):
        nonlocal latest
        with changed:
            # Delivery can trail the last transport's disconnect notification.
            if clients and sample.kind == zenoh.SampleKind.PUT:
                pose_clients.update(clients)
                latest = sample
                changed.notify()

    warn = 0
    with (
        session.info.declare_transport_events_listener(transport, history=True),
        session.declare_subscriber(key, update),
    ):
        while process.poll() is None:
            with changed:
                if not release and latest is None:
                    changed.wait(timeout=0.5)
                reset, sample = release, latest
                release, latest = False, None

            # A blank line keeps the receiver alive for static poses. An empty
            # object gives control back before forwarding a replacement pose.
            line = b"{}\n" if reset else b""
            if sample is not None:
                try:
                    line += pose(sample.payload.to_bytes())
                except ValueError as error:
                    if time.monotonic() >= warn:
                        print(f"Ignoring invalid JointState: {error}", file=sys.stderr)
                        warn = time.monotonic() + 2
            # Docker can exit during the wait. Windows reports a closed pipe as
            # EINVAL. Use unbuffered writes so close() never retries a failed flush.
            data = memoryview(line or b"\n")
            while data:
                try:
                    written = process.stdin.write(data)
                except OSError as error:
                    if isinstance(error, BrokenPipeError) or (
                        sys.platform == "win32" and error.errno == errno.EINVAL
                    ):
                        return
                    raise
                data = data[written:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="show running catalog viewers")
    parser.add_argument("--container", help="container name or ID prefix")
    parser.add_argument("--robot", help="require this catalog entry ID")
    parser.add_argument("--port", type=int, default=7447, help="host loopback Zenoh port")
    parser.add_argument("--key", default="joint_states")
    parser.add_argument("--probe", action="store_true", help="check for matching motion on /tf")
    args = parser.parse_args()
    if args.list:
        for cid, name, robot, viewer in viewers():
            print(cid[:12], name, robot, viewer)
        return
    if not 1 <= args.port <= 65535 or not args.key or "*" in args.key:
        parser.error("Use a valid port and a concrete Zenoh key")
    cid, name, robot, viewer = select(viewers(), args.container, args.robot)
    print(f"{name} ({cid[:12]}) - {robot} in {viewer}", flush=True)
    command = ["docker", "exec", "-i", cid, "bash", "/ros_entrypoint.sh", "python3", "-u", "-c"]
    if args.probe:
        probe = TOOLS / "zenoh-benchmark" / "probe.py"
        return subprocess.call([*command, probe.read_text(encoding="utf-8")])

    endpoint = f"tcp/127.0.0.1:{args.port}"
    config = zenoh.Config.from_json5(
        json.dumps(
            {
                "mode": "peer",
                "listen": {"endpoints": [endpoint]},
                "scouting": {"multicast": {"enabled": False}, "gossip": {"enabled": False}},
            }
        )
    )
    receiver = (TOOLS / "catalog_receiver.py").read_text(encoding="utf-8")
    with zenoh.open(config) as session:
        print(f"Listening on {endpoint}, key {args.key}. Ctrl+C to detach.", flush=True)
        with subprocess.Popen([*command, receiver], stdin=subprocess.PIPE, bufsize=0) as process:
            try:
                stream(process, session, args.key)
            except KeyboardInterrupt:
                pass
        return process.returncode


if __name__ == "__main__":
    sys.exit(main())
