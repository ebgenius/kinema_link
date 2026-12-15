"""Attach Kinema Link to an existing Kinema Catalog RViz or Gazebo viewer."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import zenoh
from zenoh.handlers import RingChannel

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
    # A blank line keeps the receiver alive even when Blender holds a static pose.
    # An empty object gives control back when the last Zenoh client disconnects.
    subscriber = session.declare_subscriber(key, RingChannel(1))
    heartbeat = warn = 0
    while process.poll() is None:
        now = time.monotonic()
        sample = subscriber.try_recv()
        if now >= heartbeat:
            process.stdin.write(b"\n" if session.info.transports() else b"{}\n")
            process.stdin.flush()
            heartbeat = now + 0.5
        if sample is None or sample.kind != zenoh.SampleKind.PUT:
            time.sleep(0.004)
            continue
        try:
            line = pose(sample.payload.to_bytes())
        except ValueError as error:
            if now >= warn:
                print(f"Ignoring invalid JointState: {error}", file=sys.stderr)
                warn = now + 2
            continue
        process.stdin.write(line)
        process.stdin.flush()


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
        with subprocess.Popen([*command, receiver], stdin=subprocess.PIPE) as process:
            try:
                stream(process, session, args.key)
            except (KeyboardInterrupt, BrokenPipeError):
                pass
        return process.returncode


if __name__ == "__main__":
    sys.exit(main())
