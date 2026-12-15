#!/usr/bin/env bash
set -euo pipefail

KINEMA_VIEWER=none KINEMA_EXPORT=0 bash /catalog/docker/entrypoint.sh
urdf=/tmp/kinema/robot.urdf
root=$(python3 - "$urdf" <<'PY'
import sys
import xml.etree.ElementTree as ET

robot = ET.parse(sys.argv[1]).getroot()
links = {link.attrib["name"] for link in robot.findall("link")}
children = {child.attrib["link"] for child in robot.findall("joint/child")}
(root,) = links - children
print(root)
PY
)
{
    printf '/**:\n  ros__parameters:\n    robot_description: |\n'
    sed 's/^/      /' "$urdf"
} > /tmp/robot.yaml
sed "s|__FIXED_FRAME__|$root|g" /catalog/docker/rviz/robot.rviz > /tmp/robot.rviz

pids=()
cleanup() {
    if [ "${#pids[@]}" -gt 0 ]; then
        kill "${pids[@]}" 2>/dev/null || true
        wait "${pids[@]}" 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

Xvfb "$DISPLAY" -screen 0 1600x1000x24 -nolisten tcp -fbdir /tmp &
pids+=("$!")
for _ in {1..50}; do
    [ -S "/tmp/.X11-unix/X${DISPLAY#:}" ] && break
    sleep 0.1
done
openbox &
pids+=("$!")
x11vnc -display "$DISPLAY" -rfbport 5900 -localhost -forever -shared -nopw -quiet &
pids+=("$!")
websockify --web /usr/share/novnc 6080 127.0.0.1:5900 &
pids+=("$!")
"/opt/ros/$ROS_DISTRO/lib/robot_state_publisher/robot_state_publisher" --ros-args --params-file /tmp/robot.yaml &
pids+=("$!")
/opt/link/bin/python /benchmark/relay.py "$urdf" &
pids+=("$!")
rviz2 -d /tmp/robot.rviz &
pids+=("$!")
wait -n "${pids[@]}"
