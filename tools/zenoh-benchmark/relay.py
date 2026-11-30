"""Relay plain Zenoh JointState CDR into the native ROS 2 Zenoh graph."""

import math
import os
import sys
import time
import xml.etree.ElementTree as ET

import rclpy
import zenoh
from rclpy.node import Node
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import JointState
from zenoh.handlers import RingChannel

KEY = os.environ.get("KINEMA_ZENOH_KEY", "kinema_link/benchmark/joint_states")


class JointRelay(Node):
    def __init__(self, urdf, session):
        super().__init__("kinema_link_joint_relay")
        self.publisher = self.create_publisher(JointState, "joint_states", 10)
        self.subscriber = session.declare_subscriber(KEY, RingChannel(32))
        self.expected = {
            joint.attrib["name"] for joint in ET.parse(urdf).getroot().findall("joint")
            if joint.get("type") in {"revolute", "continuous", "prismatic"}
            and joint.find("mimic") is None
        }
        if not self.expected:
            raise ValueError("The chosen robot has no actuated joints")
        self.count = 0
        self.last = time.monotonic()
        self.latest = None
        self.create_timer(0.004, self.receive)
        self.create_timer(2.0, self.report_rate)
        self.get_logger().info(f"Waiting on {KEY} for {len(self.expected)} catalog joints")

    def receive(self):
        for _ in range(32):
            sample = self.subscriber.try_recv()
            if sample is None:
                break
            if sample.kind != zenoh.SampleKind.PUT:
                continue
            try:
                message = deserialize_message(sample.payload.to_bytes(), JointState)
                actual = set(message.name)
                if (
                    actual != self.expected or len(actual) != len(message.name)
                    or len(message.name) != len(message.position)
                    or not all(map(math.isfinite, message.position))
                ):
                    missing = ", ".join(sorted(self.expected - actual))
                    extra = ", ".join(sorted(actual - self.expected))
                    raise ValueError(f"JointState mismatch (missing: {missing}; extra: {extra})")
                self.publisher.publish(message)
                self.count += 1
                self.latest = (message.name[0], message.position[0])
            except (ValueError, RuntimeError) as error:
                self.get_logger().warning(str(error), throttle_duration_sec=2.0)

    def report_rate(self):
        now = time.monotonic()
        if self.count:
            joint, value = self.latest
            rate = self.count / (now - self.last)
            summary = f"{rate:.1f} Hz, {len(self.expected)} joints"
            self.get_logger().info(f"{summary}, {joint}={value:.3f}")
        self.count = 0
        self.last = now


def main():
    config = zenoh.Config.from_json5(
        '{mode:"client", connect:{endpoints:["tcp/router:7447"]}, '
        'scouting:{multicast:{enabled:false}, gossip:{enabled:false}}}'
    )
    with zenoh.open(config) as session, rclpy.init():
        node = JointRelay(sys.argv[1], session)
        try:
            rclpy.spin(node)
        except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
            pass
        finally:
            node.destroy_node()


if __name__ == "__main__":
    main()
