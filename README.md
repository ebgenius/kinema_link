# Kinema Link

Kinema Link streams Blender rig joints, object poses, signals and scene time over Zenoh using ROS 2 message layouts. With [Kinema](https://github.com/ebgenius/kinema) and [Kinema Catalog](https://github.com/ebgenius/kinema_catalog), you can pose a robot in Blender and watch it move in an existing RViz or Gazebo viewer.

**[Install the extensions](doc/installation.md)** · **[Drive a catalog robot](doc/README.md)** · **[Verify motion and troubleshoot](doc/verification.md)**

Use Blender 5.2 or newer. Rig channels require Kinema public API major version 1. The Kinema v0.6.0 release tag predates that API. The [installation guide](doc/installation.md#get-compatible-builds) covers building from the official source.

## Drive a running Kinema Catalog viewer

If the same robot is open in Blender and a single catalog viewer, run this command from the `kinema_link` checkout.

```sh
uv run python tools/catalog_bridge.py
```

Wait for the bridge to print the robot ID and expected joints. In Blender, enable **Allow Online Access**, select the Kinema armature and press **N** in the 3D Viewport. Open **Kinema Link → + → JointState**. Keep **Publish**, `joint_states` and `tcp/127.0.0.1:7447`. Click **Connect** and move a slider under **Kinema → Joints (FK)**.

The bridge handles the local Zenoh connection for this workflow. Use the [IRB 1200 walkthrough](doc/README.md) to start a viewer, import the matching model or choose among containers. For a separate RViz session in a browser, see the [Docker Compose benchmark](tools/zenoh-benchmark/README.md).

## Mirror a robot between Blender instances

1. Stop the catalog bridge if it is using port 7447. Run a Zenoh router on the local machine, for example `zenohd --listen tcp/127.0.0.1:7447 --no-multicast-scouting`.
2. Open the same Kinema rig in two instances and enable **Allow Online Access** in each. Select the armature, click **+**, and select **JointState**. The preset uses the key `joint_states`.
3. Set the receiving channel to **Subscribe**. Connect the receiver, then the publisher. Move a joint or play an animation on the publishing side.

The default endpoint is `tcp/127.0.0.1:7447`. Link makes an outbound client connection and disables multicast and gossip discovery. It starts with networking idle when the extension is enabled or a blend file is opened. File load, undo, and redo close an active connection. Use a separate key per channel within a scene.

## Channels

| Channel | Default Zenoh key | ROS 2 type | Blender binding |
| --- | --- | --- | --- |
| Rig Joints | `joint_states` | `sensor_msgs/msg/JointState` | Actuated joints via the Kinema public API, keyed by URDF joint name. Revolute values use radians and prismatic values use metres. Kinema's mimic drivers follow their source joints. |
| Object Poses | `tf` | `tf2_msgs/msg/TFMessage` | Publish selected objects together in world space, or relative to a parent object. Subscribe by parent and child frame name. The target receives custom properties `kinema_link_translation` (metres, XYZ) and `kinema_link_rotation` (quaternion XYZW). Connect drivers or constraints to these values in the receiving scene. |
| Numeric Signal | `signals/value` | `std_msgs/msg/Float64` | Publish a scalar RNA path such as `location[0]`, `data.lens` or `["pressure"]`. Subscribe to an object custom property. |
| Boolean Signal | `signals/bool` | `std_msgs/msg/Bool` | Publish a scalar as a Boolean or subscribe to an object Boolean custom property. |
| Scene Clock | `clock` | `rosgraph_msgs/msg/Clock` | Frame start is time zero. An incoming clock sets the scene frame and subframe. Use one clock direction per scene. |
| Rig Trajectory | `joint_trajectory` | `trajectory_msgs/msg/JointTrajectory` | **Send Timeline Trajectory** samples the evaluated Kinema joints across the scene frame range. The first point has time zero. The final frame is included. |

Publishing uses frame-change and dependency graph updates with a rate cap. When a clock channel is configured, joint and pose headers use scene time. Otherwise they carry Unix time. Subscriptions retain the latest sample per channel. The main-thread timer polls once per displayed animation frame during Blender playback. Joint subscriptions use the public Kinema setter, which evaluates the rig and synchronizes its IK goal. The timer caps its rate at the scene FPS and the configured **Max Poll Rate**. Zenoh uses native worker threads inside its bundled wheel. The extension starts no Python threads and registers no Python network callbacks.

## Record

Connect a subscriber and press **Record**. Link writes the incoming joint channels or custom properties to native Blender keyframes. With an external clock, JointState and TF subscriptions use nonzero header stamps to place keys at the source frame. Leave **Record Source Time** enabled for scene-time headers. Turn it off for wall-clock headers. Zero stamps and signals without headers use the current followed frame. Without an external clock, recording starts at the current frame and advances by elapsed time at the scene FPS. Press **Stop Recording**, disconnect, and save the blend. Move to the recorded frames to play or render them. Use editable targets and a recording range where you want the new keys.

## ROS 2 DDS bridge

For an external ROS 2 DDS graph, run [zenoh-bridge-ros2dds](https://github.com/eclipse-zenoh/zenoh-plugin-ros2dds) in the same ROS domain as the consumer.

```sh
zenoh-bridge-ros2dds router -l tcp/127.0.0.1:7447 --no-multicast-scouting
ros2 topic echo /joint_states sensor_msgs/msg/JointState
```

Start the bridge and typed ROS subscriber before playing the Blender animation. The subscriber gives the bridge the topic type when the Zenoh publisher is the only source. The Blender key is `joint_states` without a leading slash. Use the bridge namespace as a key prefix if configured. CDR1 is the interoperable payload format for this route. For a running catalog viewer, use the [catalog bridge](doc/README.md) instead.

## Build and test

The development tools originate from the [Blender extension template](https://github.com/ebgenius/blender-extension-template). Set `BLENDER` to the Blender executable if it is outside the standard search paths. Use `BLENDER_USER_EXTENSIONS` to isolate the development link from a personal Blender installation. For a ZIP installation, follow the [installation guide](doc/installation.md).

```sh
uv sync
uv run python tools/fetch_wheels.py
uv run python tools/dev.py validate
uv run python tools/dev.py build
uv run python tools/dev.py link
uv run python tools/dev.py test
```

Install the appropriate zip in `dist/` with **Install from Disk**. The build creates Windows x64, Linux x64, and macOS ARM64 packages. Each includes the pinned `eclipse-zenoh` wheel. Blender supplies NumPy. `pycdr2` is used by the tests to check serialization and is a development dependency. Run `uv run pytest tests/unit` for codec tests without Blender. Set `KINEMA_TEST_MODULE` to the installed Kinema module name, such as `bl_ext.blender_org.kinema`, to exercise public-API publish, receive and recording in the Blender suite. For a development checkout, use `KINEMA_TEST_SRC` and optionally `KINEMA_TEST_SITE` for its dependency directory.
