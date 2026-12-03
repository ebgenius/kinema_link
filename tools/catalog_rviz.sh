#!/usr/bin/env bash
# Run via the catalog container's entrypoint so meshes resolve through its ROS package index.
set -euo pipefail

if [ "$#" -ne 3 ]; then
    echo "Usage: catalog_rviz.sh <flattened.urdf> <root-frame> <zenoh-bridge-ros2dds>" >&2
    exit 2
fi
urdf=$1
root_frame=$2
bridge=$3
if [ ! -s "$urdf" ] || [ ! -x "$bridge" ] || [[ ! "$root_frame" =~ ^[[:alnum:]_/-]+$ ]]; then
    echo "Expected a flattened URDF, a root frame, and an executable bridge" >&2
    exit 2
fi

temp=$(mktemp -d)
pids=()
cleanup() {
    if [ "${#pids[@]}" -gt 0 ]; then
        kill "${pids[@]}" 2>/dev/null || true
        wait "${pids[@]}" 2>/dev/null || true
    fi
    rm -f "$temp/robot.yaml" "$temp/robot.rviz"
    rmdir "$temp"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

{
    printf '/**:\n  ros__parameters:\n    robot_description: |\n'
    sed 's/^/      /' "$urdf"
} > "$temp/robot.yaml"
sed "s|__FIXED_FRAME__|$root_frame|g" /catalog/docker/rviz/robot.rviz > "$temp/robot.rviz"

# Publish the container port on the host's loopback interface with Docker -p.
export ROS_AUTOMATIC_DISCOVERY_RANGE=${ROS_AUTOMATIC_DISCOVERY_RANGE:-SUBNET}
"$bridge" router -l tcp/0.0.0.0:7447 --no-multicast-scouting &
pids+=("$!")
ros2 run robot_state_publisher robot_state_publisher --ros-args --params-file "$temp/robot.yaml" &
pids+=("$!")
rviz2 -d "$temp/robot.rviz" &
pids+=("$!")
wait -n "${pids[@]}"
