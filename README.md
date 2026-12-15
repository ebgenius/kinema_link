# Kinema Link

Kinema Link streams Blender joints, object poses, scalar signals, and scene time over Zenoh. It uses ROS 2 message layouts over plain Zenoh keys. Install the extension in Blender 5.2 or newer and open **3D View → Sidebar → Kinema Link**. Rig channels require an enabled Kinema extension with public API version 1.

## Mirror a robot between Blender instances

1. Run a Zenoh router on the local machine, for example `zenohd --listen tcp/127.0.0.1:7447 --no-multicast-scouting`.
2. Open the same Kinema rig in two instances and enable **Allow Online Access** in each. Select the armature, click **+**, and select **JointState**. The preset uses the key `joint_states`.
3. Set the receiving channel to **Subscribe**. Connect the receiver, then the publisher. Move a joint or play an animation on the publishing side.

The default endpoint is `tcp/127.0.0.1:7447`. Link makes an outbound client connection and disables multicast and gossip discovery. It starts with networking idle when the extension is enabled or a blend file is opened. File load, undo, and redo close an active connection. Use a separate key per channel within a scene.

## Channels

| Preset | ROS 2 type | Blender binding |
| --- | --- | --- |
| Rig Joints | `sensor_msgs/msg/JointState` | Actuated joints via the Kinema public API, keyed by URDF joint name. Revolute values use radians and prismatic values use metres. Kinema's mimic drivers follow their source joints. |
| Object Poses | `tf2_msgs/msg/TFMessage` | Publish selected objects together in world space, or relative to a parent object. Subscribe by parent and child frame name. The target receives custom properties `kinema_link_translation` (metres, XYZ) and `kinema_link_rotation` (quaternion XYZW). Connect drivers or constraints to these values in the receiving scene. |
| Numeric Signal | `std_msgs/msg/Float64` | Publish a scalar RNA path such as `location[0]`, `data.lens` or `["pressure"]`. Subscribe to an object custom property. |
| Boolean Signal | `std_msgs/msg/Bool` | Publish a scalar as a Boolean or subscribe to an object Boolean custom property. |
| Scene Clock | `rosgraph_msgs/msg/Clock` | Frame start is time zero. An incoming clock sets the scene frame and subframe. Use one clock direction per scene. |
| Rig Trajectory | `trajectory_msgs/msg/JointTrajectory` | **Send Timeline Trajectory** samples the evaluated Kinema joints across the scene frame range. The first point has time zero. The final frame is included. |

Publishing uses frame-change and dependency graph updates with a rate cap. When a clock channel is configured, joint and pose headers use scene time. Otherwise they carry Unix time. Subscriptions retain the latest sample per channel. The main-thread timer polls once per displayed animation frame during Blender playback. Joint subscriptions use the public Kinema setter, which evaluates the rig and synchronizes its IK goal. The timer caps its rate at the scene FPS and the configured **Max Poll Rate**. Zenoh uses native worker threads inside its bundled wheel. The extension starts no Python threads and registers no Python network callbacks.

## Record

Connect a subscriber and press **Record**. Link writes the incoming joint channels or custom properties to native Blender keyframes. With an external clock, JointState and TF subscriptions use nonzero header stamps to place keys at the source frame. Leave **Record Source Time** enabled for scene-time headers. Turn it off for wall-clock headers. Zero stamps and signals without headers use the current followed frame. Without an external clock, recording starts at the current frame and advances by elapsed time at the scene FPS. Press **Stop Recording**, disconnect, and save the blend. Move to the recorded frames to play or render them. Use editable targets and a recording range where you want the new keys.

## ROS 2 DDS bridge

Run [zenoh-bridge-ros2dds](https://github.com/eclipse-zenoh/zenoh-plugin-ros2dds) in a ROS 2 DDS environment, with the same ROS domain as the consumer:

```sh
zenoh-bridge-ros2dds router -l tcp/127.0.0.1:7447 --no-multicast-scouting
ros2 topic echo /joint_states sensor_msgs/msg/JointState
```

Start the bridge and typed ROS subscriber before playing the Blender animation. The subscriber gives the bridge the topic type when the Zenoh publisher is the only source. The Blender key is `joint_states` without a leading slash. Use the bridge namespace as a key prefix if configured. CDR1 is the interoperable payload format for this route. The [visual benchmark](tools/zenoh-benchmark/README.md) runs ROS 2 on native Zenoh and uses a small ROS relay to accept plain Zenoh messages from Link.

## Drive a running Kinema Catalog viewer

Use [Kinema Catalog](https://github.com/ebgenius/kinema_catalog) to open the robot
as usual. If RViz or Gazebo is already running, skip this step. For example, from
the catalog checkout in Linux or WSL, run **one** of these commands.

```sh
./kinema_catalog.sh irb1200 -v rviz
./kinema_catalog.sh irb1200 -v gz
```

Wait for the robot to appear. From the **Kinema Link checkout** on a host with
access to the same Docker daemon, attach the bridge. These commands also work
in PowerShell with Docker Desktop.

```sh
uv run python tools/catalog_bridge.py --list
uv run python tools/catalog_bridge.py --robot irb1200 --container NAME
```

Replace `NAME` with the container name or ID from `--list`. Use the same name
for the probe below. With a single viewer, `uv run python tools/catalog_bridge.py`
is enough. The bridge prints the selected container, catalog ID, viewer and joint
names. Use one viewer per ROS domain. Containers on the same network can share
ROS topics, so the bridge stops if it detects competing descriptions or joint publishers.

1. In Blender, enable **Allow Online Access** and select the Kinema rig imported
   from the same catalog entry. Models can share joint names, so check the ID.
2. Add a **JointState → Publish** channel. Use the default key `joint_states`
   and endpoint `tcp/127.0.0.1:7447`. The bridge listens locally. If that port is
   busy, use `--port 7448` and update Blender's endpoint. Use `--key` for a custom key.
3. Connect and move a joint or play the timeline. The first matching pose pauses
   the catalog's slider GUI. Gazebo needs the catalog's joint controllers
   (Jazzy or newer). Press **Play** for models that start paused.
4. Disconnect the last Zenoh client or press **Ctrl+C** in the bridge terminal.
   The sliders resume at their previous values and the viewer stays open.

The host decodes Link's Zenoh JointState and sends positions through `docker exec`
to a temporary ROS publisher inside the running viewer. The publisher checks the
actuated joint set against the viewer's `/tmp/kinema/robot.urdf`, expands mimic
joints, and stamps `/joint_states` with the same system clock as the catalog's
robot state publisher. This preserves the catalog's RViz GLB corrections, Gazebo
model and controller relay, and existing ROS middleware.
No image rebuild, exported URDF, extra Docker port or separate router is required.

### Repeatable Blender sweep

With the bridge attached, launch a fresh Blender with both extensions enabled.
Use the same catalog path and ID as the viewer. This PowerShell example uses
`$Blender` for the executable path.

```powershell
& $Blender --online-mode --python tools/zenoh-benchmark/blender.py -- --catalog "$HOME/workspaces/kinema_catalog" --robot irb1200 --endpoint tcp/127.0.0.1:7447 --key joint_states
```

In another terminal, run the probe against the same container during the sweep.

```sh
uv run python tools/catalog_bridge.py --probe --robot irb1200 --container NAME
```

The probe checks for changing joint states and matching moving TF frames. Check
Gazebo itself for simulated motion. The probe can pass while physics is paused.

The separate [browser benchmark](tools/zenoh-benchmark/README.md) runs its own
RViz viewer on native ROS Zenoh for testing without a desktop display.


## Build and test

The development tools originate from the [Blender extension template](https://github.com/ebgenius/blender-extension-template). Set `BLENDER` to the Blender executable if it is outside the standard search paths. Use `BLENDER_USER_EXTENSIONS` to isolate the development link from a personal Blender installation.

```sh
uv sync
uv run python tools/fetch_wheels.py
uv run python tools/dev.py validate
uv run python tools/dev.py build
uv run python tools/dev.py link
uv run python tools/dev.py test
```

Install the appropriate zip in `dist/` with **Install from Disk**. The build creates Windows x64, Linux x64, and macOS ARM64 packages. Each includes the pinned `eclipse-zenoh` wheel. Blender supplies NumPy. `pycdr2` is used by the tests to check serialization and is a development dependency. Run `uv run pytest tests/unit` for codec tests without Blender. Set `KINEMA_TEST_MODULE` to the installed Kinema module name, such as `bl_ext.blender_org.kinema`, to exercise public-API publish, receive and recording in the Blender suite. For a development checkout, use `KINEMA_TEST_SRC` and optionally `KINEMA_TEST_SITE` for its dependency directory.
