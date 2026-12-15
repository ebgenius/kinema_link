# Blender to RViz over Zenoh

This Compose stack starts its own RViz viewer. To attach to an existing Kinema Catalog RViz or Gazebo window, use the [catalog bridge](../../doc/README.md).

The benchmark runs ROS 2 Lyrical from
`osrf/ros:lyrical-desktop-full`. Blender publishes a plain Zenoh key containing
ROS JointState CDR. A Python relay decodes it with ROS 2 and publishes
`/joint_states` through `rmw_zenoh_cpp`. The ROS robot state publisher and RViz
also use `rmw_zenoh_cpp`. There is no DDS bridge in this stack. The relay handles
the boundary between plain Zenoh and ROS 2's native Zenoh discovery and wire
protocol.

The default robot is the UR5e. The container uses Kinema Catalog's entrypoint
to read `catalog.json` and resolve the xacro and meshes. The benchmark loads the
flattened URDF directly. For the catalog's GLB orientation corrections on Lyrical,
use its desktop viewer. The Blender script passes the same catalog entry and xacro arguments
to Kinema's import operator. The relay checks every incoming joint name against
the actuated joints in the container's generated URDF. No joint-state GUI
publishes a competing pose.

## Run on Windows

From the Link worktree, set the path to your existing catalog checkout. Its UR5e
submodule must be present.

```powershell
$env:KINEMA_CATALOG = "$HOME/workspaces/kinema_catalog"
$compose = "tools/zenoh-benchmark/compose.yaml"
docker compose -f $compose up -d --build --wait
docker compose -f $compose logs --tail 20 viewer
```

Open [RViz in your browser](http://127.0.0.1:16080/vnc.html?autoconnect=1&resize=scale).
The browser displays the actual RViz window running in the container.

[Install and enable Kinema and Kinema Link](../../doc/installation.md) in Blender 5.2 or newer. Set `$Blender` to your Blender executable.
Start a fresh Blender session with the benchmark driver.

```powershell
& $Blender --online-mode --python tools/zenoh-benchmark/blender.py -- --catalog "$env:KINEMA_CATALOG"
```

The driver imports the catalog rig, then uses `api.set_joint_values()` to sweep
its first four joints at a requested 30 Hz. Link reads names and positions
through `api.joints()` and `api.joint_values()`. Compare the robot in Blender
and RViz as it moves. Disconnect the Link session or close the benchmark Blender
window to stop. Use `--seconds 20` for a timed run or `--hz 60` for a different
requested rate.

To use an existing Kinema scene, import the same catalog entry, select its rig
and add a Link **JointState → Publish** channel. Set the key to
`kinema_link/benchmark/joint_states` and the endpoint to `tcp/127.0.0.1:17447`.
Connect, then move the robot or play its animation.

## Measure the stream

Run these in another shell while Blender is moving. The relay logs the accepted
rate and a sample joint value. The probe checks for changing joint positions
and their corresponding changing TF frames by matching source timestamps.

```powershell
docker compose -f $compose logs -f viewer
docker compose -f $compose exec -T viewer bash /ros_entrypoint.sh python3 /benchmark/probe.py
docker compose -f $compose exec -T viewer bash /ros_entrypoint.sh ros2 topic echo /joint_states --once
```

The probe measures the ROS message path. The browser lets you verify visible
motion. For a different catalog robot, set `KINEMA_ROBOT` before starting
Compose and pass the same ID with `--robot` to the Blender driver. The router and
viewer ports default to `17447` and `16080` on host loopback. They can be changed
with `ZENOH_PORT` and `RVIZ_PORT`. Pass `--endpoint` to Blender if changing the
router port.

```powershell
docker compose -f $compose down
```
