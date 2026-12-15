"""Check that the ROS graph receives changing joint positions and matching TF stamps."""

import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage


def stamp(header):
    return header.stamp.sec, header.stamp.nanosec


def main():
    rclpy.init()
    try:
        node = Node("kinema_link_benchmark_probe")
        states = {}
        transforms = {}

        def joint_state(message):
            states[stamp(message.header)] = dict(zip(message.name, message.position, strict=True))

        def tf(message):
            for transform in message.transforms:
                rotation = transform.transform.rotation
                translation = transform.transform.translation
                key = stamp(transform.header)
                transforms.setdefault(key, {})[transform.child_frame_id] = (
                    translation.x, translation.y, translation.z,
                    rotation.x, rotation.y, rotation.z, rotation.w,
                )

        node.create_subscription(JointState, "joint_states", joint_state, 10)
        node.create_subscription(TFMessage, "tf", tf, 10)
        started = time.monotonic()
        observed = 0
        try:
            while time.monotonic() - started < 8:
                rclpy.spin_once(node, timeout_sec=0.1)
                matched = sorted(states.keys() & transforms.keys())
                observed = len(matched)
                if observed < 2:
                    continue
                first, last = matched[0], matched[-1]
                before, after = states[first], states[last]
                changed = [
                    name for name in before.keys() & after.keys()
                    if abs(before[name] - after[name]) > 0.02
                ]
                moved = [
                    frame for frame in transforms[first].keys() & transforms[last].keys()
                    if transforms[first][frame] != transforms[last][frame]
                ]
                if changed and moved:
                    print(
                        f"PASS: {len(before)} joints, {observed} matched JointState/TF stamps, "
                        f"{len(changed)} moving joints, {len(moved)} moving TF frames."
                    )
                    return
            raise SystemExit(
                f"FAIL: {len(states)} joint states, {len(transforms)} TF stamps, "
                f"{observed} matching stamps. Start the Blender motion and retry."
            )
        finally:
            node.destroy_node()
    finally:
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
