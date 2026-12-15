"""Run inside the stock catalog container via docker exec, with no files installed."""

import json
import math
import os
import signal
import sys
import time
import xml.etree.ElementTree as ET
from contextlib import suppress
from pathlib import Path


def joint_map(robot):
    """Order mimic chains so Gazebo gets targets for dependent controllers too."""
    actuated = set()
    pending = {}
    for joint in robot.findall("joint"):
        if joint.get("type") not in {"revolute", "continuous", "prismatic"}:
            continue
        name = joint.attrib["name"]
        mimic = joint.find("mimic")
        if mimic is None:
            actuated.add(name)
        else:
            pending[name] = (
                mimic.attrib["joint"],
                float(mimic.get("multiplier", 1)),
                float(mimic.get("offset", 0)),
            )
    ordered = {}
    while pending:
        ready = {k: v for k, v in pending.items() if v[0] in actuated or v[0] in ordered}
        if not ready:
            raise ValueError(f"Unresolved mimic joints: {sorted(pending)}")
        ordered.update(ready)
        for name in ready:
            del pending[name]
    if not actuated:
        raise ValueError("No actuated joints in the viewer's robot.urdf")
    return actuated, ordered


def expand(positions, actuated, mimics):
    if positions.keys() != actuated:
        raise ValueError(
            f"Missing {sorted(actuated - positions.keys())}, "
            f"unexpected {sorted(positions.keys() - actuated)}"
        )
    for name, (parent, multiplier, offset) in mimics.items():
        positions[name] = positions[parent] * multiplier + offset
    if not all(map(math.isfinite, positions.values())):
        raise ValueError("Non-finite joint position")
    return positions


def slider_pid():
    # The ros2 run wrapper is also present. Only stop the actual slider child.
    executable = (
        f"/opt/ros/{os.environ['ROS_DISTRO']}/lib/"
        "joint_state_publisher_gui/joint_state_publisher_gui"
    )
    matches = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            args = path.read_bytes().split(b"\0")
        except FileNotFoundError:
            continue
        if executable.encode() in args[:2]:
            matches.append(int(path.parent.name))
    if len(matches) != 1:
        raise SystemExit("Expected one catalog slider GUI. Wait for the viewer to finish starting.")
    return matches[0]


def resume_slider(pid):
    # Lyrical's ros2 run forwards SIGTERM during catalog cleanup. The GUI's
    # rclpy handler stops its ROS thread but leaves the Qt event loop running.
    # Only finish an already requested shutdown. On ordinary detach just resume.
    with suppress(ProcessLookupError, FileNotFoundError):
        try:
            status = Path(f"/proc/{pid}/status").read_text()
            for line in status.splitlines():
                if line.startswith(("SigPnd:", "ShdPnd:")):
                    pending = int(line.split()[1], 16)
                    if pending & (1 << (signal.SIGTERM - 1)):
                        os.kill(pid, signal.SIGINT)
                        break
        finally:
            os.kill(pid, signal.SIGCONT)


def publishers(node, topic):
    return {
        bytes(endpoint.endpoint_gid): endpoint.node_name
        for endpoint in node.get_publishers_info_by_topic(topic)
    }


def discover(node):
    """Pin endpoints before pausing the GUI, which can disappear from DDS discovery."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        descriptions = publishers(node, "/robot_description")
        joints = publishers(node, "/joint_states")
        if len(descriptions) > 1 or len(joints) > 2:
            raise SystemExit("Competing ROS publishers. Isolate the catalog viewer's ROS domain.")
        if (
            "robot_state_publisher" in descriptions.values()
            and set(joints.values()) == {"joint_state_publisher", node.get_name()}
        ):
            return next(iter(descriptions)), set(joints)
        time.sleep(0.1)
    raise SystemExit("Could not identify the catalog publishers. Check the viewer's ROS domain.")


def viewer_active(node, description, allowed):
    descriptions = publishers(node, "/robot_description")
    if description not in descriptions:
        # The launcher waits for the paused GUI during shutdown. Let finally resume it.
        return False
    if len(descriptions) > 1 or publishers(node, "/joint_states").keys() - allowed:
        raise SystemExit("Competing ROS publishers. Isolate the catalog viewer's ROS domain.")
    return True


def inputs():
    """Yield poses, {} on disconnect and None for a stationary pose."""
    import select

    # EOF normally ends the relay. The deadline covers a stalled Docker pipe.
    deadline = time.monotonic() + 5
    buffer = b""
    while time.monotonic() < deadline:
        if not select.select([sys.stdin], [], [], 0.1)[0]:
            yield None
            continue
        data = os.read(0, 65536)
        if not data:
            return
        deadline = time.monotonic() + 5
        *lines, buffer = (buffer + data).split(b"\n")
        for line in lines:
            if line:
                yield json.loads(line)


def receive(node, publisher, message, pid, joints):
    graph = discover(node)
    print(f"Ready for {len(joints[0])} actuated joints: {sorted(joints[0])}")
    held = None
    warn = check = 0
    try:
        for positions in inputs():
            now = time.monotonic()
            if now >= check:
                if not viewer_active(node, *graph):
                    return
                check = now + 0.5
            if positions == {}:
                if held is not None:
                    resume_slider(pid)
                    held = None
                    print("Catalog sliders restored")
                continue
            if positions is not None:
                try:
                    pose = expand(positions, *joints)
                except ValueError as error:
                    if now >= warn:
                        print(f"Ignoring mismatched pose: {error}", file=sys.stderr)
                        warn = now + 2
                    continue
                if held is None:
                    print("Blender controls /joint_states. Pausing catalog sliders.")
                    os.kill(pid, signal.SIGSTOP)
                held = pose
            if held is not None:
                # Keep TF current for static poses, late subscribers and timeline loops.
                message.header.stamp = node.get_clock().now().to_msg()
                message.name = list(held)
                message.position = list(held.values())
                publisher.publish(message)
    finally:
        if held is not None:
            resume_slider(pid)
            print("Catalog sliders restored")


def main():
    import fcntl

    import rclpy
    from sensor_msgs.msg import JointState

    root = Path("/tmp/kinema")
    if os.environ["KINEMA_VIEWER"] == "gz" and not (root / "gz_bridge.yaml").is_file():
        raise SystemExit("No Gazebo controllers yet. Wait for spawn or use Jazzy or newer.")
    joints = joint_map(ET.parse(root / "robot.urdf").getroot())
    with (root / "robot.urdf").open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A bridge is already attached to this viewer") from None
        pid = slider_pid()
        rclpy.init()
        try:
            node = rclpy.create_node("kinema_link_catalog")
            try:
                publisher = node.create_publisher(JointState, "/joint_states", 10)
                receive(node, publisher, JointState(), pid, joints)
            finally:
                node.destroy_node()
        finally:
            rclpy.try_shutdown()


if __name__ == "__main__":
    main()
